/**
 * DeskApp — the top-level shell: tab strip + page stack + patch dispatcher.
 *
 * Python (or any backend) drives the UI by evaluating one JS statement:
 *
 *     window.__desk.applyPatch({type: 'rows', market: 'FUT', rows: [...]})
 *
 * and receives commands through the transport (`desk_~_{cmd,payload}`).
 */
import type {
    ChartPage as ChartPageImpl,
    ChartPageOptions as ChartPageOptionsImpl,
} from './chart-page';
import {
    chartConstructor, ensureChartPage,
} from './chart-loader';
import { setDrawingMenuLanguage } from '../context-menu/language';
import { editorOptionsFromSettings } from './editor-options';
import {
    getAppLanguage, normalizeAppLanguage, setAppLanguage,
} from './app-language';
import {
    installDomI18n, refreshDomLanguage, registerI18nBundle, translateUiText,
} from './ui-i18n';
import { appT } from './i18n/app-dict';
import { ensureAppEnDict } from './app-en-loader';
import { ensureAuxEnDict } from './aux-en-loader';
import { klinePatchCells } from './kline-cells';
import type { HomeLayoutRow, HomeMarkets, HomePage } from './home-page';
import type {
    LocalChartPage as LocalChartPageImpl,
    ChartPageOptions as LocalChartPageOptions,
} from './local-chart-page';
import {
    ensureLocalChartPage, localChartConstructor,
} from './local-chart-loader';
import type {
    StrategyLabPage, StrategyLabOptions,
} from './strategy-lab-page';
import type { TvPage, TvPageOptions } from './tv-page';
import type { CommandItem, CommandPalette } from './command-palette';
import type {
    ModuleActionSpec, ModulePanelPage, ModulePanelSpec,
} from './module-panel';
import {
    loadModulePanelBundle, type ModulePanelBundle,
} from './module-panel-loader';
import { loadDeskExtrasBundle } from './desk-extras-loader';
import { loadOnboardingBundle } from './onboarding-loader';
import { loadSymbolPreviewBundle } from './symbol-preview-loader';
import type {
    AlertLogPage, DataPage, DataPageOptions, OpsPage,
    PageOptions as SuitePageOptions,
    ResearchPage, SchedulePage, WorkbenchPage,
} from './suite-pages';
import type { LabPage } from './lab-page';
import { loadLabBundle } from './lab-loader';
import { ensurePhase7EnDict } from './phase7-en-loader';
import { ensurePhase8EnDict } from './phase8-en-loader';
import { ensurePhase9EnDict } from './phase9-en-loader';
import {
    backendText, backendTitle, backendTranslateText,
    type BackendMessagePatch,
} from './i18n/backend-i18n';
import {
    cachedPageBundle, loadPageBundle, prefetchPageAssets, prefetchPageBundle,
} from './lazy-page';
import { deskLogo } from './logo';
import {
    ICON_COMMAND, ICON_DOWNLOAD, ICON_GEAR, ICON_GLOBE, ICON_LOG, ICON_SEARCH,
    ICON_THEME, ICON_WECHAT,
} from './icons';
type StrategyManagerInstance = import('./chart-extras-api').StrategyManager;
type OnboardingCardInstance = import('./onboarding').OnboardingCard;
type SymbolPreviewInstance = import('./symbol-preview').SymbolPreview;
import type { PreviewData } from './symbol-preview';
import { playAlertBeep, setAlertSoundEnabled } from './alert-feedback';
import { notifyDndActive, setMarketHolidayData } from './notify-dnd';
import type { StrategyRow } from './layout-dialogs';
import {
    ensureDeskDialogStyle, type LoginDialog, type LoginKind,
} from './login-dialog';
import type { LogItem, LogPage } from './log-page';
import {
    addToGroup, applyState as applyWatchState,
    favorites as watchFavorites, groupSymbols, isFavorite,
    localFavorites as watchLocalFavorites,
    removeFromGroup,
    watchItemOf,
    setPersistHook, snapshot as watchSnapshot,
    toggleFavorite as toggleWatchFavorite, writableGroups,
} from './watch-store';

import { uiConfirm } from './ui-dialogs';
import { closeMenu, showMenu, showMenuBelow, type MenuItem } from './menu';
import type {
    QuotePage as QuotePageInstance,
} from './quote-page';
import {
    ensureQuotePageEnDict, loadQuotePageBundle, type QuotePageBundle,
} from './quote-page-loader';
import { ensureChartEnDict } from './chart-en-loader';
import { ensureSettingsEnDict } from './settings-en-loader';
import { notifyRestoreFailure } from './restore-failure';
import { runToastAction } from './toast-action';
import { copyText } from './clipboard';
// 「设置」页（复刻 miniqt 设置界面 ✓）
import type {
    SettingsPage, SettingsPageOptions, SettingsValues,
} from './settings-page';
import { PiPage } from './pi-page';
import type { InfoPage, InfoPageOptions } from './info-page';
import type {
    ScreenerPage, ScreenerPageOptions,
} from './screener-page';
import type { SymbolInfoPage } from './symbol-info';
import { PiFloat, loadOverlaysBundle } from './overlays-loader';
import type { PiTaskNotice } from './pi-notice';
import type { ChartAiRequest } from './chart-ai';
import type {
    AlertCenterPage, ReplayLabPage, WorkspacePage,
} from './workspace-pages';
import { detectTransport, MockTransport, type DeskBootstrap, type DeskTransport } from './transport';
import {
    clientPerfSnapshot, initClientPerf, recordClientFailure, recordClientPhase,
} from './client-perf';
import { installPopupDismiss } from './popup-close';
import { getToolboxOn, TOOLBOX_KEY_LOCAL, TOOLBOX_KEY_REALTIME } from './tool-state';
import {
    DEFAULT_THEME, THEME_IDS, isSystemDark, isThemeId, normalizeThemeSetting,
    resolveTheme, setThemeOverrideState, surfacePolarity, themeCssVars,
    themeMode, type DeskTheme,
    type ThemeSetting,
} from './theme';

// ★ 外壳英文词典（APP_EN）已拆到懒加载包 `desk-app-en.js`（仅英文界面加载 ✓）

export interface DeskAppOptions extends Omit<DeskBootstrap, 'transport'> {
    /** already-built transport (wins over auto-detection) */
    transport?: DeskTransport;
}

/** P1-4 续：ChartPage 懒加载后的实例类型别名 / 构造门面 ✓ */
type ChartPage = ChartPageImpl;
const ChartPage = function ChartPageFacade(
        options: ChartPageOptionsImpl): ChartPage {
    const ctor = chartConstructor();
    if (!ctor) throw new Error('实时图表组件尚未加载');
    return new ctor(options);
} as unknown as {
    new (options: ChartPageOptionsImpl): ChartPage;
    prototype: ChartPage;
};
try {
    Object.defineProperty(ChartPage, Symbol.hasInstance, {
        value: (value: unknown): boolean => !!(value
            && (value as { __chartPage?: boolean }).__chartPage === true),
    });
} catch { /* ignore */ }

/** P1-4：LocalChartPage 懒加载后的实例类型别名 ✓ */
type LocalChartPage = LocalChartPageImpl;
/** `page instanceof LocalChartPage`：懒包里的实例靠标记字段判定 ✓ */
const LocalChartPage = {
    [Symbol.hasInstance](value: unknown): boolean {
        return !!(value && (value as { __localChartPage?: boolean })
            .__localChartPage === true);
    },
} as unknown as {
    new (options: LocalChartPageOptions): LocalChartPage;
    prototype: LocalChartPage;
};

/** 第 7 项：按需加载的大页面包（IIFE 全局对象） */
interface SuiteBundle {
    WorkbenchPage: new (options: SuitePageOptions) => WorkbenchPage;
    ResearchPage: new (options: SuitePageOptions) => ResearchPage;
    DataPage: new (options: DataPageOptions) => DataPage;
    OpsPage: new (options: SuitePageOptions) => OpsPage;
    SchedulePage: new (options: SuitePageOptions) => SchedulePage;
    AlertLogPage: new (
        options: SuitePageOptions & {onOpen?: (symbol: string) => void}
    ) => AlertLogPage;
}
interface InfoBundle { InfoPage: new (options: InfoPageOptions) => InfoPage; }
interface ScreenerBundle {
    ScreenerPage: new (options: ScreenerPageOptions) => ScreenerPage;
}
interface StrategyBundle {
    StrategyLabPage: new (options: StrategyLabOptions) => StrategyLabPage;
}
interface SettingsBundle {
    SettingsPage: new (options: SettingsPageOptions) => SettingsPage;
}
interface TvBundle {
    TvPage: new (options: TvPageOptions) => TvPage;
}

/** 低频浮层包：登录框 / AI 悬浮窗 ✓ */
interface OverlaysBundle {
    LoginDialog: typeof import('./login-dialog').LoginDialog;
    PiFloat: typeof import('./pi-float').PiFloat;
}

/** 辅助页面包：首页 / 日志 / 工作台 / 命令面板 ✓ */
interface AuxBundle {
    HomePage: typeof import('./home-page').HomePage;
    LogPage: typeof import('./log-page').LogPage;
    AlertCenterPage: typeof import('./workspace-pages').AlertCenterPage;
    ReplayLabPage: typeof import('./workspace-pages').ReplayLabPage;
    WorkspacePage: typeof import('./workspace-pages').WorkspacePage;
    CommandPalette: typeof import('./command-palette').CommandPalette;
}

/** 标的资讯页（SymbolInfoPage）独立低频包 ✓ */
interface AuxSymbolBundle {
    SymbolInfoPage: typeof import('./symbol-info').SymbolInfoPage;
}

interface TabItem {
    id: string;
    label: string;
    /** 原始标签（`本地图表1`；策略名接在后面 ` · test` ✓） */
    baseLabel?: string;
    kind: 'home' | 'quote' | 'chart' | 'local' | 'strategy'
        | 'tv' | 'settings' | 'ai' | 'pi'
        | 'log' | 'web' | 'workspace' | 'replay-lab' | 'alerts'
        | 'workbench' | 'research' | 'datahub' | 'ops' | 'info'
        | 'lab' | 'symbol-info' | 'screener' | 'module';
    symbol?: string;
}

/** 页面里「编辑器面板」的最小接口（图表页 / PI 独立界面共用 ✓） */
interface EditorPanelLike {
    /** 后端 LSP 就绪 / 重连 → 给已打开但没连上的编辑器补连 ✓ */
    refreshLsp?: (force?: boolean) => void;
    piOnPatch?: (patch: unknown) => void;
    piPingResult?: (patch: unknown) => void;
    setFontSize?: (px: number) => void;
    setFormatOnSave?: (on: boolean) => void;
    setKeymapPreset?: (preset: string) => void;
    setEditorOptions?: (options: Record<string, unknown>) => void;
    applyEditorSettings?: (values: Record<string, unknown>) => void;
    openInExternal?: () => void;
    quickFix?: () => void;
    setEditsApplied?: (patch: Record<string, unknown>) => void;
    setExternalResult?: (patch: Record<string, unknown>) => void;
    setFile?: (file: never) => void;
    piCapable?: () => boolean;
    markSaved?: (path: string, text?: string, mtime?: number) => void;
    /** ★ 「另存」后把临时页签换成真实路径 ✓ */
    adoptPath?: (from: string, to: string, text?: string) => void;
    /** ★ 「另存为」对话框的目录列表 ✓ */
    setSaveList?: (payload: unknown) => void;
    setFormatted?: (path: string, text: string, tool: string) => void;
    setCheck?: (path: string, result: never) => void;
    setExplorer?: (data: never) => void;
    setPersonalKind?: (kind: never) => void;
    setFormattedRange?: (path: string, text: string) => void;
    setCheckpoints?: (patch: Record<string, unknown>) => void;
    applyCheckpointDiff?: (patch: Record<string, unknown>) => void;
    applyCheckpointRestored?: (patch: Record<string, unknown>) => void;
    /** D4：草稿恢复 / 外部冲突 / 开发者工具 ✓ */
    setDrafts?: (patch: Record<string, unknown>) => void;
    applyConflict?: (patch: Record<string, unknown>) => void;
    setDevTool?: (patch: Record<string, unknown>) => void;
    setDebugState?: (state: never) => void;
    setTerminalOutput?: (text: string) => void;
    /** ★ 真终端（xterm.js）：base64 的原始字节 ✓ */
    setTerminalData?: (b64: string) => void;
    /** ★ 真 PTY / 兼容模式（决定用 xterm 还是老的行输入 UI ✓） */
    setTerminalMode?: (patch: never) => void;
    /** ★ 系统剪贴板 → 终端粘贴 ✓ */
    setTerminalPaste?: (text: string) => void;
    /** 后端从 shell 提示符读出来的**真实** cwd ✓ */
    setTerminalCwd?: (cwd: string) => void;
    setReplResult?: (output: string, error?: string) => void;
    remove?: (path: string) => void;
}

const HOME_TAB_ID = '__home';
const QUOTE_TAB_ID = '__quote';
/** 「设置」页签（顶栏可关闭 ✓） */
const SETTINGS_TAB_ID = '__settings';
/** 「运行日志」页签（从「＋ 新建 ▾」打开 ✓） */
const LOG_TAB_ID = '__log';
const WORKSPACE_TAB_ID = '__workspace';
/** PI 独立界面（对话 + 编辑代码；不需要图表 ✓） */
const PI_TAB_ID = 'pi:app';
/** 资讯中心（快讯 / 要闻 / 财经日历 ✓） */
const INFO_TAB_ID = 'info:app';
/** 筛选器（报价字段条件筛选 ✓） */
const SCREENER_TAB_ID = 'screener:app';
/** 标的资讯 / 资料页（多合约导航 ✓） */
const SYMBOL_INFO_TAB_ID = 'symbol-info:app';
const REPLAY_LAB_TAB_ID = '__replay_lab';
const ALERT_CENTER_TAB_ID = '__alerts';
/** 「指标和策略」页签 id ✓ */
const TV_TAB_ID = '__tv';
/** 「指标和策略」页选的**默认本地数据**（localStorage key ✓） */
const TV_DATASET_KEY = 'desk.tvPage.dataset';
const WORKBENCH_TAB_ID = '__workbench';
const RESEARCH_TAB_ID = '__research';
/** 策略实验室（minibt.lab：因子 / 过拟合 / 流水线 / 台账 ✓） */
const LAB_TAB_ID = '__lab';
const DATAHUB_TAB_ID = '__datahub';
const OPS_TAB_ID = '__ops';
const SCHEDULE_TAB_ID = '__schedule';
const ALERT_LOG_TAB_ID = '__alertlog';
/** 日志环形缓冲（页面打开前的日志也保留，最多 800 条 ✓） */
const LOG_BUFFER = 800;

/** toast 上的按钮（导出的「打开文件 / 打开文件夹」✓） */
export interface ToastAction {
    label: string;
    cmd: string;
    payload?: Record<string, unknown>;
    /** 前端本地回调（不发给后端；如「重试恢复」✓） */
    onClick?: () => void;
}

export interface ExportItem {
    path: string;
    name?: string;
    rows?: number;
    at?: string;
    format?: string;
}
/** 同时打开的看盘 tab 上限（多了就提示，避免一堆图吃内存 ✓） */
export const MAX_CHART_TABS = 12;
/** 「指标计算」进度条：延迟多久才显示（短任务不弹，避免右下角一直闪 ✓） */
export const INDICATOR_JOB_SHOW_DELAY = 1200;
/** 实时图表的「完整指标库」计算：默认**完全不显示**；卡住超过这么久才弹 ✓ */
export const INDICATOR_JOB_QUIET_LONG = 4000;
/** 主题记忆（localStorage，浏览器壳刷新也保持 ✓） */
const THEME_KEY = 'minibt.desk.theme';

function escapeHtml(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch] as string));
}

/** 绿色版下载地址：点击顶栏下载按钮 → 系统浏览器下载（GitHub Release）✓ */
export const DESKTOP_DOWNLOAD_URL =
    'https://github.com/MiniBtMaster/minibt/releases/download/'
    + 'minibt-desk-v1.4.0/MiniBtDeskFull-1.4.0.7z';

export class DeskApp {
    public readonly root: HTMLDivElement;
    public readonly transport: DeskTransport;

    private readonly tabStrip: HTMLDivElement;
    private readonly stack: HTMLDivElement;
    private readonly status: HTMLSpanElement;
    private settingsButton: HTMLButtonElement | null = null;
    private addButton: HTMLButtonElement | null = null;
    private homeStrip!: HTMLDivElement;
    private home: HomePage | null = null;

    /**
     * 上次记住的登录信息（每打开登录框都**同步**预填 ✓）
     *
     * 用户 2026-11-05：第二次打开登录框数据就没了 ✗
     * → 除了后端文件，前端也留一份：`openLogin()` 直接用它填，
     *   不必等后端 `login_info` 回来（慢一拍就显示空白）。
     */
    private loginCache: Record<string, Record<string, any>> = {};
    private markets: HomeMarkets = {
        futures: false, stocks: false, crypto: false, ctp: false,
        offline: true, no_service: true,
    };
    /** 首页是否可见（不可见时后端不刷新 home） */
    private homeActive = false;
    /** 是否已经根据 boot 的连接状态决定初始页 */
    private initialRouted = false;
    /** 上次会话（图表 tab）是否已经恢复（只恢复一次 ✓） */
    private sessionRestored = false;
    /** 报价页是否已经请求过（按需创建 / 拉数 ✓） */
    private quoteRequested = false;
    private quoteOpenPromise: Promise<void> | null = null;
    private pendingQuoteActions: Array<(page: QuotePageInstance) => void> = [];
    private readonly bootStartedAt = Date.now();
    private quoteFirstOpenAt = 0;
    /** 报价页没打开时先攒着补丁，打开后回放 ✓ */
    private quoteQueue: Array<Record<string, any>> = [];
    /** 离线启动：本地图表拿到 local_data 后自动加载第一个 CSV ✓ */
    private pendingLocalAutoLoad = false;
    /** 策略回测 / 参数优化 Tab（独立于本地图表 ✓） */
    private readonly strategyPages = new Map<string, StrategyLabPage>();
    private readonly strategySources = new Map<string, string>();
    private strategySeq = 0;
    /** 上次同步给后端的本地图表页（避免每拍重复发 `local_cells`） */
    private localCellsSyncedId = '';
    /**
     * ★ **本地数据集名字集合**（后端 `local_data` 补丁带的全量清单）
     *
     * 用途：任何地方想"打开某个名字"时，只要它在本地数据集里 → 一律走
     * **本地图表**（`openLocalChart`），不再误开实时图表 ✗
     * （用户 2026-11-22：最近打开 / 自选表双击 `pp2609_60` 都跑去实时图表）
     */
    private localDataNames = new Set<string>();
    /** 「实时图表」正在等后端默认合约（未连接 → 空白图表 ✓） */
    private pendingRealtime = false;
    /** 「＋ → 实时图表」总是新开一页（同合约也开新的 ✓） */
    private pendingRealtimeNew = false;

    private readonly tabs = new Map<string, TabItem>();
    private readonly pages = new Map<string,
        HomePage | QuotePageInstance | ChartPage | LocalChartPage
        | StrategyLabPage | SettingsPage | LogPage>();
    /** 「指标和策略」页：策略写死的合约（页签 id → 合约）✓ */
    private readonly tvPinned = new Map<string, string[]>();
    /** 设置页（一个实例，关掉就销毁 ✓） */
    private settingsPage: SettingsPage | null = null;
    /** G1：首次进入 3 步任务卡（localStorage + settings.onboarding 双层） */
    private onboarding: OnboardingCardInstance | null = null;
    private onboardingLoading = false;
    private pendingOnboardingUser: unknown = undefined;
    private pendingOnboardingBackend: unknown = undefined;
    private onboardingSampleData = 'sample_btc_daily';
    private onboardingSamplePath = '';
    private onboardingGithubUrl = 'https://github.com/MiniBtMaster/minibt';
    /** AI 悬浮对话窗（v1.3.7-40 ✓） */
    private piFloat: PiFloat | null = null;
    /** PI 任务完成提醒卡片（右上角；任何页面都能看到 ✓） */
    private piNoticeEl: HTMLDivElement | null = null;
    private piNoticeTimer = 0;
    /** 同一次结束不重复弹（done + stopped 挨着来 ✓） */
    private piNoticeKey = '';
    private piNoticeAt = 0;
    /** 后端推来的偏好设置（设置页读它 ✓） */
    private settingsValues: SettingsValues = {};
    /**
     * 上一次 `settings` 补丁里**真的变了**的那些键（只有它们往下传给图表页 ✓）
     * 用户 2026-12-26：切页时后端会重发整份 settings → 4 个图表页各重画一次
     * 1 万根 K 线（吃 887ms × 4 = 界面卡顿 3.5s ✗）→ 没变就不许重画。
     */
    private _settingsChanged: Record<string, unknown> | null = null;
    /** 窗口 / 文档标题的「原文」（如 MiniBT Desk 或用户 --title；翻译模式下经翻译后写 document.title）✓ */
    private documentBaseTitle = '';
    /** 行情名称缓存（水印「名称」/ 商品搜索显示用 ✓） */
    private readonly symbolNames = new Map<string, string>();

    /** UI 卡顿心跳（`requestAnimationFrame` 句柄）✓ */
    private stallTimer = 0;
    /** 上次上报表端到端指标（client_perf）的时间（performance.now）✓ */
    private _clientPerfAt = 0;
    /** 已经挂过「可见性变化 → 重置卡顿基线」的监听 ✓ */
    private _stallVisibilityHooked = false;

    /**
     * 买卖盘总开关（落盘 `settings.ticket_visible_on` ✓）
     *
     * 用户 2026-11-04：**去掉每格行尾的 👁**，布局里所有格的买卖盘统一由
     * 工具栏「买卖盘」按钮控制（"不用搞那么复杂"）。
     */
    private ticketsOn = false;

    /** 统一账户目录（`account_kind` 补丁；首页 / 交易页共用 ✓） */
    private accountKind: Record<string, unknown> | null = null;

    /** 最近一次首页账户卡数据（`home_account` 补丁，合并用 ✓） */
    private homeAccount: Record<string, unknown> | null = null;

    /** 把账户目录转成首页账户卡能吃的形状（保留原来的 values / label） */
    private _accountKindAsHome(): Record<string, unknown> {
        const catalog = (this.accountKind || {}) as {
            items?: Array<{ key?: string; label?: string; available?: boolean;
                            kind?: string }>;
            active?: string;
        };
        const items = catalog.items || [];
        const active = String(catalog.active || 'kq');
        const current = items.find((item) => item.key === active) || {};
        const previous = (this.homeAccount || {}) as {
            choices?: Array<Record<string, unknown>>; key?: string;
        };
        // ★ 目录为空（还没登录 / 后端没推）时**保留上一次的选项**，
        //   否则首页「切账户」下拉框会变空（用户 2026-11-05 ✗）
        const choices = items.length
            ? items.map((item) => ({
                key: item.key, kind: item.kind, label: item.label,
                available: item.available,
            }))
            : (previous.choices || []);
        return {
            ...(this.homeAccount || {}),
            key: items.length ? active : String(previous.key || active),
            kind: current.kind || (this.homeAccount as never as {
                kind?: string })?.kind || 'futures',
            label: current.label || (this.homeAccount as never as {
                label?: string })?.label || '快期模拟',
            choices,
        };
    }
    /** 本地 LSP（jedi）地址；`null` = 还没起来 / 不可用 ✓ */
    private lspInfo: {
        url: string; root: string;
        /** 编辑器解析到的 `minibt` 目录（空 = 找不到，悬停不会有注释 ✓） */
        minibtPath?: string;
        /** 编辑器用的 sys.path 条数（诊断用 ✓） */
        sysPathCount?: number;
    } | null = null;
    private lspStatus = '';
    private lspError = '';
    /** 编辑器「帮助」对话框（同一时刻只留一个 ✓） */
    private helpDialog: HTMLDivElement | null = null;
    /** 「指标和策略」页（仿 TradingView，只针对 tv: 指标 ✓） */
    private tvPage: TvPage | null = null;
    /** 后端最近一次 `local_data`（tvPage 晚创建时补喂 → 第一次点开就有列表 ✓） */
    private localDataCache: {
        items: Array<Record<string, unknown>>;
        folders: string[];
        tdx: Record<string, unknown>;
    } | null = null;
    /** 「一个文件里有多个策略」→ 选哪个加到图表 ✓ */
    private choiceDialog: HTMLDivElement | null = null;
    private alertDialog: HTMLDivElement | null = null;
    private strategyManager: StrategyManagerInstance | null = null;
    private version = '';
    private readonly buttons = new Map<string, HTMLButtonElement>();
    /** 页签上的文字节点（改策略后缀用 ✓） */
    private readonly tabLabels = new Map<string, HTMLElement>();

    private activeId = HOME_TAB_ID;
    /** 窗口是否隐藏 / 最小化（后台时让后端降频刷新 ✓） */
    private windowHidden = false;
    private _visibilityBound = false;
    /** 报价页当前可见行情 keys（随 ui_state / visible 同步到 WS 订阅 scope ✓） */
    private _visibleKeys: string[] = [];
    /** 后端下发的状态栏文本（`{type:'status'}`），优先于 transport 名 ✓ */
    private serverStatus = '';
    /** 后端 status 补丁原文（结构化消息），切换语言时重算显示文本 ✓ */
    private serverStatusPatch: BackendMessagePatch | null = null;
    /** ★ 收藏的指标 / 策略（后端 `favorites` 补丁 → 工具栏下拉 ✓） */
    private favorites: Array<Record<string, unknown>> = [];
    /** 最近一次自选 / 首页行情行：分发给图表右侧「自选」面板 ✓ */
    private watchRows: Array<Record<string, unknown>> = [];
    /** D6：声明式模块 SDK（个人包 manifest.ui）`✓ */
    private modulePanels: Array<Record<string, any>> = [];
    private moduleCommands: Array<Record<string, any>> = [];
    private moduleAll: Array<Record<string, any>> = [];
    private readonly modulePanelPages = new Map<string, ModulePanelPage>();
    private readonly modulePendingResults = new Set<string>();
    private moduleOverlay: HTMLElement | null = null;
    private moduleManagerOverlay: HTMLElement | null = null;
    private moduleManagerBody: HTMLElement | null = null;
    private indicatorJobsBar: HTMLElement | null = null;
    /** 「指标计算」条的延迟显示计时器（短任务一律不弹 ✓） */
    private indicatorJobsTimer: number | undefined;
    /** 等计时器到点时要画的内容 */
    private indicatorJobsPending:
        { active: Array<Record<string, any>>; recentError: any } | null
        = null;
    /** 隐藏页的 K 线 / 指标补丁延后到切回该页时再渲染（避免后台重绘）✓ */
    private readonly deferredChartPatches = new Map<string, {
        kline: Map<number, Record<string, any>>;
        indicator: Array<Record<string, any>>;
    }>();
    private strategyFavorites: Array<Record<string, unknown>> = [];
    private theme: DeskTheme;
    /** 用户设置里选的主题（可能是 `system`）✓ */
    private themeSetting: ThemeSetting;
    /** pi（命令行）的版本（`pi --version`，来自 `pi_status` 补丁 ✓） */
    private _piVersion = '';
    private readonly logo: HTMLDivElement;
    private quotePage: QuotePageInstance | null = null;
    private alertLogCache: Array<Record<string, unknown>> = [];
    /** A1：最近活跃的实时图表页（外部打开合约路由用）✓ */
    private _lastChartTabId = '';
    private preview: SymbolPreviewInstance | null = null;
    private previewLoading = false;
    private pendingPreviewShow: { data: PreviewData;
        x: number; y: number } | null = null;
    /** 「指标」菜单最近一次的数据（后台刷新时缓存，点按钮时直接用 ✓） */
    private indicatorMenuItems: Array<Record<string, unknown>> = [];

    /** 「指标」菜单数据（供外部 SDK / 测试读 ✓，只读） */
    get indicatorItems(): Array<Record<string, unknown>> {
        return this.indicatorMenuItems;
    }

    /** 最近导出的文件（后端 `exports` 补丁 ✓） */
    private exportHistory: ExportItem[] = [];
    /** 个人指标（编辑器保存后推过来；下次打开菜单时合并 ✓） */
    private personalIndicators: Array<Record<string, unknown>> = [];
    /** 登录框（期货 / 股票；离线也能打开 ✓） */
    private login: LoginDialog | null = null;
    /** 独立「运行日志」页（`＋ 新建 ▾ → 运行日志` ✓） */
    private logPage: LogPage | null = null;
    private workspacePage: WorkspacePage | null = null;
    private replayLabPage: ReplayLabPage | null = null;
    private alertCenter: AlertCenterPage | null = null;
    private workbenchPage: WorkbenchPage | null = null;
    private researchPage: ResearchPage | null = null;
    private labPage: LabPage | null = null;
    /** 策略实验室懒加载中（避免重复下载 ✓） */
    private labLoading = false;
    /** 资讯中心（快讯 / 要闻 / 日历 ✓） */
    private infoPage: InfoPage | null = null;
    /** 筛选器（报价字段条件筛选 ✓） */
    private screenerPage: ScreenerPage | null = null;
    /** 上次请求日历的时间（避免反复请求 ✓） */
    private _calendarAskedAt = 0;
    /** 标的资讯页（合约 / 个股资料 + 多标的切换 ✓） */
    private symbolInfoPage: SymbolInfoPage | null = null;
    private datahubPage: DataPage | null = null;
    private opsPage: OpsPage | null = null;
    private schedulePage: SchedulePage | null = null;
    private alertLogPage: AlertLogPage | null = null;
    /** 懒加载中的页签（防重复插 <script> / 重复建页）✓ */
    private readonly _lazyPageLoading = new Set<string>();
    private readonly _pendingStrategyLabs = new Map<string, string>();
    private palette: CommandPalette | null = null;
    /** 所有日志的环形缓冲（后开的日志页也能看到之前的 ✓） */
    private logBuffer: LogItem[] = [];
    constructor(options: DeskAppOptions = {}) {
        this.themeSetting = normalizeThemeSetting(options.theme);
        this.theme = resolveTheme(this.themeSetting, isSystemDark());
        this.transport = options.transport || detectTransport(options as DeskBootstrap);

        this.root = document.createElement('div');
        this.root.className = 'desk-root';

        // ---- tab strip -----------------------------------------------------
        const topbar = document.createElement('div');
        topbar.className = 'desk-topbar';
        this._blockNativeMenus();          // 顶栏 / 工具栏 / 报价 / 导航条禁原生右键 ✓
        // 顶栏 LOGO（深色 / 浅色两套 SVG，切主题时换 ✓）
        this.logo = document.createElement('div');
        this.logo.className = 'desk-logo';
        this.logo.title = 'MiniBT Desk';
        this.logo.innerHTML = deskLogo(this._themeArg());
        this.logo.addEventListener('click', () => this._goHome());
        // ★ 顶栏顺序：logo → 首页（若打开）→ 「＋」菜单 → 可关闭页面页签 ✓
        const homeStrip = document.createElement('div');
        homeStrip.className = 'desk-home-tabstrip';
        this.homeStrip = homeStrip;
        this.tabStrip = document.createElement('div');
        this.tabStrip.className = 'desk-tabstrip';
        // ★ 页签多了要能滚：鼠标滚轮 → 横向滚动（Shift / 横向滚轮也支持 ✓）
        this.tabStrip.addEventListener('wheel', (event) => {
            const bar = this.tabStrip;
            const scrollable = bar.scrollWidth - bar.clientWidth > 1;
            if (!scrollable) return;
            const delta = Math.abs(event.deltaY) > Math.abs(event.deltaX)
                ? event.deltaY : event.deltaX;
            if (!delta) return;
            event.preventDefault();
            bar.scrollLeft += delta;
        }, { passive: false });
        const add = document.createElement('button');
        add.className = 'desk-tab-add desk-tab-new';
        // ★ 只留图标（用户要求：去掉「新建」二字 ✓）
        add.innerHTML = '<span class="desk-tab-new-plus">+</span>'
            + '<span class="desk-tab-new-chev">▾</span>';
        add.title = ('新建页面（行情报价 / 本地图表 / 交易工作台 / '
                     + '策略研究 / 数据平台 / 平台运维）');
        add.addEventListener('click', () => this._showNewMenu(add));
        this.addButton = add;
        // ★ 全局搜索及其后的按钮统一右对齐（以前紧挨着顶栏「＋」✗）✓
        const topSpacer = document.createElement('div');
        topSpacer.className = 'desk-topbar-spacer';
        this.status = document.createElement('span');
        this.status.className = 'desk-muted desk-status';
        const themeButton = document.createElement('button');
        themeButton.className = 'desk-tab-add';
        themeButton.title = '切换应用主题（石墨 / 经典深色 / 浅色 / Nord / Solarized）';
        // ★ 用 SVG 图标（emoji 字形在 26px 方框里会偏右 / 不跟主题色 ✗）
        themeButton.innerHTML = ICON_THEME;
        themeButton.addEventListener('click', () => {
            this.toggleTheme();
        });
        // ---- 右侧：minibt 官网 / 设置（对应 miniqt 左侧导航最底下两项 ✓）
        const site = document.createElement('button');
        site.className = 'desk-tab-add desk-topbar-btn';
        site.title = '打开 minibt 官网（顶栏新 tab；可关闭 ✓）';
        site.innerHTML = ICON_GLOBE;
        site.addEventListener('click', () => this.openWebPage(
            'https://www.minibt.cn'));
        const gear = document.createElement('button');
        gear.className = 'desk-tab-add desk-topbar-btn';
        gear.title = '设置（本地文件 / 个性化 / 关于 / 图表配置 / 图表颜色）';
        gear.innerHTML = ICON_GEAR;
        gear.addEventListener('pointerenter', () => {
            prefetchPageAssets('desk-settings.js');
        });
        gear.addEventListener('click', () => this.openSettings());
        this.settingsButton = gear;
        // ★ 顶栏右侧「微信」按钮：鼠标悬停弹出交流群二维码 ✓
        const wechat = document.createElement('button');
        wechat.className = 'desk-tab-add desk-topbar-btn desk-wechat-btn';
        wechat.title = '微信交流群（鼠标悬停显示二维码）';
        // ★ 用户 2026-11-22：顶栏「微信」两个字改成**微信图标按钮** ✓
        wechat.innerHTML = ICON_WECHAT;
        const wechatPop = document.createElement('div');
        wechatPop.className = 'desk-wechat-pop';
        wechatPop.innerHTML = '<img alt="微信交流群二维码" '
            + 'src="https://minibt-img.oss-cn-shenzhen.aliyuncs.com/minibt-group.png">';
        document.body.appendChild(wechatPop);
        let wechatCloseTimer = 0;
        const showWechat = () => {
            window.clearTimeout(wechatCloseTimer);
            wechatPop.style.display = 'block';
        };
        const hideWechat = () => {
            wechatCloseTimer = window.setTimeout(() => {
                wechatPop.style.display = 'none';
            }, 150);
        };
        wechat.addEventListener('mouseenter', showWechat);
        wechat.addEventListener('mouseleave', hideWechat);
        wechatPop.addEventListener('mouseenter', showWechat);
        wechatPop.addEventListener('mouseleave', hideWechat);
        // ★ 顶栏「下载」按钮：打开系统浏览器下载绿色版（大文件交给浏览器下载管理器 ✓）
        const download = document.createElement('button');
        download.className = 'desk-tab-add desk-topbar-btn desk-download-btn';
        download.title = '下载 MiniBT Desk 绿色版 v1.4.0（约 257 MB，使用系统浏览器下载）';
        download.setAttribute('aria-label', '下载 MiniBT Desk 绿色版');
        download.innerHTML = ICON_DOWNLOAD;
        download.addEventListener('click', () => {
            this.send('open_url', { url: DESKTOP_DOWNLOAD_URL });
        });
        // ★ 顶栏全局搜索 / 运行日志（文档 13.3 / 13.13 的入口 ✓）
        const search = document.createElement('button');
        search.className = 'desk-tab-add desk-topbar-btn';
        search.title = '全局搜索（打开报价页并聚焦搜索框）';
        search.innerHTML = ICON_SEARCH;
        search.addEventListener('click', () => {
            this.withQuotePage((page) => page.focusSearch());
        });
        const logButton = document.createElement('button');
        logButton.className = 'desk-tab-add desk-topbar-btn';
        logButton.title = '打开运行日志';
        logButton.innerHTML = ICON_LOG;
        logButton.addEventListener('click', () => this.openLog());
        const paletteButton = document.createElement('button');
        paletteButton.className = 'desk-tab-add desk-topbar-btn';
        paletteButton.title = '全局命令面板（Ctrl/⌘ + P）';
        paletteButton.innerHTML = ICON_COMMAND;
        paletteButton.addEventListener('click', () => this.openPalette());
        // ★ 用户 2026-12-27：顶栏搜索按钮旁的行情提醒文本（如
        //   「GLOBAL_FX.SHFE.17行 (本地缓存) WS」）不再显示 ✓
        topbar.append(this.logo, homeStrip, add, this.tabStrip, topSpacer,
                      search, paletteButton, logButton, site, gear,
                      wechat, download, themeButton);

        this.stack = document.createElement('div');
        this.stack.className = 'desk-stack';

        this.root.append(topbar, this.stack);
        // ★ 收藏 / 自选分组改动 → 落盘（重启还在 ✓）
        setPersistHook((state) => this.send('watch_set', state));
        this.send('watch_get', {});
        // ★ 初始主题的优先级（用户 2026-12-09：启动动画主题要跟初始界面一致）：
        //   ① `localStorage`（上次用过的）
        //   ② **启动动画已经判定出来的主题**（`desk.html` 的内联脚本会先读
        //      `window.__deskConfig.theme`（Qt 壳现在**首帧就有**）→ 再读
        //      localStorage → 都没有才深色）——以前这里直接 `this.theme`
        //      （Qt 壳的 config 还没到 → 'dark'）→ 把浅色盖成深色 ✗
        //   ③ 构造参数里的主题
        //   真正的权威值随后端 `boot` 补丁（`settings.app_theme`）再对齐 ✓
        const saved = this._readTheme();
        const splashTheme = this._splashTheme();
        this.applyTheme(saved || splashTheme || this.theme);
        // ★「跟随系统」：系统深/浅色变化时自动重解析主题 ✓
        try {
            const media = window.matchMedia?.('(prefers-color-scheme: dark)');
            media?.addEventListener?.('change', () => {
                if (this.themeSetting === 'system') this.applyTheme('system');
            });
        } catch { /* 老内核 / 测试 stub */ }

        this._installShortcuts();
        this._installLinkGuard();
        this._installWebNav();
        // ★ 英文 UI：安装 DOM 翻译层（懒加载页面 / 动态弹窗也会生效 ✓）
        installDomI18n();
        // ★ 最大化 / 还原窗口时显式让各页重新量尺寸（PI 页面在流式输出时
        //   单纯靠 CSS 布局偶尔不会立即重排，右侧 / 下方会留白 ✓）
        this._bindWorkspacePersistence();
        try {
            window.addEventListener('resize', () => {
                const run = () => this._resizeAllPages();
                const raf = (globalThis as unknown as {
                    requestAnimationFrame?: (cb: () => void) => number;
                }).requestAnimationFrame;
                if (typeof raf === 'function') raf(() => raf(run));
                else run();
                window.setTimeout(run, 120);
            });
        } catch { /* 测试 / 老内核 */ }
    }

    // ------------------------------------------------------------- lifecycle
    /**
     * 关掉 `desk.html` 里的启动动画（`#desk-splash` ✓）
     *
     * 启动顺序：窗口先画出遮罩 → desk.js 解析 / 建页面 / 等后端 `boot` 补丁
     * → 这里收尾（下一帧再关，保证首页已经画出来，不会闪一下白屏 ✓）。
     * 遮罩自己的脚本还有 8 秒 / 30 秒兜底：desk.js 出错或后端起不来也不会
     * 把窗口永久挡死 ✗
     */
    private _dismissSplash(): void {
        const finish = (globalThis as unknown as {
            __deskSplashDone?: (reason?: string) => void }).__deskSplashDone;
        if (typeof finish !== 'function') return;
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        const run = () => {
            try {
                finish('ready');
            } catch {
                /* 遮罩已经移除 → 忽略 */
            }
        };
        if (typeof raf === 'function') raf(() => raf(run));
        else run();
    }

    mount(parent: HTMLElement): void {
        parent.appendChild(this.root);
        this._ensureOnboarding();
        try { installDomI18n(); } catch { /* ignore */ }
        if (!this._visibilityBound) {
            this._visibilityBound = true;
            try {
                this.windowHidden = !!document.hidden;
            } catch { /* ignore */ }
            document.addEventListener('visibilitychange', () => {
                const hidden = !!document.hidden;
                if (hidden === this.windowHidden) return;
                this.windowHidden = hidden;
                // 隐藏 → 后端暂停高频刷新；恢复 → 后端清指纹并全量重推 ✓
                this._sendUiState();
            });
        }
        this.activate(HOME_TAB_ID);
        this._setStatus();
    }

    /** Tell the backend we are ready (it answers with a `boot` patch). */
    /**
     * 界面卡顿自测：`requestAnimationFrame` 的间隔一旦变大，说明 **JS 主线程
     * 被卡住**（补丁太多 / 同步渲染 / WebSocket 堵塞）。超过 1.5s 就上报一次，
     * 后端写进运行日志 —— 用户报"界面卡死几分钟"时这是唯一能定位的线索 ✓
     */
    private _watchStall(): void {
        if (this.stallTimer) return;
        let last = performance.now();
        let reported = 0;
        // ★ 窗口被遮挡 / 标签页隐藏时 `requestAnimationFrame` 本来就**不跑** →
        //   切回来会记到一个几秒的「假卡顿」（用户 2026-12-26 反馈：日志里的卡顿
        //   和实际操作对不上）→ 可见性一变就把基线重置 ✓
        try {
            if (!this._stallVisibilityHooked) {
                this._stallVisibilityHooked = true;
                document.addEventListener('visibilitychange', () => {
                    last = performance.now();
                });
            }
        } catch { /* ignore */ }
        const tick = () => {
            const now = performance.now();
            const span = now - last;
            last = now;
            if (span > 1500 && now - reported > 30000) {
                reported = now;
                this.send('ui_stall', {
                    ms: Math.round(span),
                    page: this.activeId,
                    // ★ 这段时间里最贵的补丁类型 → 日志能直接说出「谁占了主线程」✓
                    patches: this._stallPatchTypes(),
                });
            }
            if (!this._clientPerfAt) this._clientPerfAt = now;
            if (now - this._clientPerfAt >= 5000) {
                this._clientPerfAt = now;
                try {
                    this.send('client_perf', clientPerfSnapshot(true));
                } catch { /* ignore */ }
            }
            this.stallTimer = window.requestAnimationFrame(tick);
        };
        this.stallTimer = window.requestAnimationFrame(tick);
    }

    /** 卡顿窗口里最贵的几种补丁（`indicator max 3200ms ×2` 这种）✓ */
    private _stallPatchTypes(): string {
        try {
            const snap = clientPerfSnapshot(false) as unknown as {
                patch?: { by_type?: Array<Record<string, unknown>> };
            };
            const rows = (snap.patch?.by_type || []).slice(0, 3);
            return rows.map((row) => `${String(row.type || '?')} `
                + `${Math.round(Number(row.max_ms || 0))}ms`
                + `×${Number(row.count || 0)}`).join(' / ');
        } catch { /* ignore */ }
        return '';
    }

    boot(): void {
        try { initClientPerf(); } catch { /* ignore */ }
        this._watchStall();
        this.send('ready', {
            transport: this.transport.kind,
            width: window.innerWidth,
            height: window.innerHeight,
        });
    }

    send(cmd: string, payload?: unknown): void {
        // ★ AI 相关命令自动带上当前配置（后端没存成功也能用 ✓）
        if (cmd.startsWith('ai_')) {
            const base = (payload && typeof payload === 'object')
                ? payload as Record<string, unknown> : {};
            if (!base.config) {
                payload = { ...base, config: this._aiOverride() };
            }
        }
        // ★ 纯前端动作（后端没有这个命令）→ 就地处理，别发出去 ✓
        // ★ 资讯 → 图表联动（纯前端动作：不发后端 ✓）
        if (cmd === 'news_focus') {
            const data = (payload || {}) as {
                symbol?: string; time?: number; label?: string;
            };
            const symbol = String(data.symbol || '');
            const seconds = Number(data.time) || 0;
            const label = String(data.label || '');
            if (!symbol) {
                // 综合 / 宏观类资讯：找不到标的 → 明确提示（以前静默失败 ✗）
                this.toast('warning',
                    '这条资讯没有对应标的（综合 / 宏观类），没法打开图表');
                return;
            }
            if (!chartConstructor()) {
                this._whenChartReady(
                    () => this.send('news_focus', payload));
                return;
            }
            // ★ 必须**真的打开那一页**再跳时间（以前只对当前页 focusTime，
            //   当前页不是这个标的时看起来「什么都没发生」✗ 用户 2026-11-08）
            const id = this.openChart(symbol);
            const page = this.pages.get(id) as unknown as {
                focusTime?: (seconds: number, label?: string) => void;
            } | null;
            const jump = (tries: number) => {
                if (page && typeof page.focusTime === 'function'
                        && seconds > 0) {
                    page.focusTime(seconds, label);
                    return;
                }
                if (tries > 0) {
                    window.setTimeout(() => jump(tries - 1), 260);
                }
            };
            // 图表 K 线还没到 → 等一拍再跳（最多约 1.5 秒 ✓）
            jump(6);
            return;
        }
        if (cmd === 'open_symbol_info') {
            const data = (payload || {}) as { symbols?: string[];
                                             active?: string };
            this.openSymbolInfo(data.symbols || [], data.active || '');
            return;
        }
        // ★ 导出诊断包前先把当前客户端性能快照（含最近 5s 指标）送给后端 ✓
        if (cmd === 'diagnostics_export') {
            try {
                this.transport.send({
                    cmd: 'client_perf', payload: clientPerfSnapshot(false),
                });
            } catch { /* ignore */ }
        }
        this.transport.send({ cmd, payload });
    }

    /**
     * 延后发命令（开图时不和 K 线抢主线程 ✓）
     *
     * `[cmd, payload, delayMs]` —— 每条一个 `setTimeout`，默认错开 120ms；
     * 页面已经关掉就跳过（避免给已销毁的图表发补丁 ✗）。
     */
    private _deferCommands(rows: Array<[string, unknown, number]>): void {
        rows.forEach(([cmd, payload, delay], index) => {
            window.setTimeout(() => {
                this.send(cmd, payload);
            }, Math.max(0, Number(delay) || index * 120));
        });
    }

    /** 命令面板用：从当前图表取标的清单 ✓ */
    private _openSymbolInfoFromChart(): void {
        // ★ 用户 2026-11-25：本地图表用不到资讯 / 财务 → 只认实时图表 ✓
        const page = this._activeChartPage();
        if (!page) return;
        const symbols = ((page as unknown as { cellSymbols?: string[] })
            ?.cellSymbols || []).filter(Boolean);
        const active = (page as unknown as {
            symbolForCell?: (index: number) => string;
        })?.symbolForCell?.(0) || '';
        this.openSymbolInfo(symbols, active);
    }

    // ------------------------------------------------------------- home / lazy quote
    /** 首屏稳定 → 空闲预取后续可能用到的 chunk（只下载不执行 ✓） */
    private _schedulePrefetch(): void {
        const run = () => {
            prefetchPageBundle('desk-aux.js');
            prefetchPageBundle('desk-overlays.js');
            prefetchPageBundle('lightweight-charts.js');
            prefetchPageBundle('desk-chart-core.js');
        };
        const idle = (window as unknown as {
            requestIdleCallback?: (
                cb: () => void, opts?: { timeout?: number }) => number;
        }).requestIdleCallback;
        if (typeof idle === 'function') {
            idle(() => { window.setTimeout(run, 1200); }, { timeout: 4000 });
        } else {
            window.setTimeout(run, 2500);
        }
    }

    /** 懒加载低频浮层包（`desk-overlays.js`）：已加载后同步回调 ✓ */
    private _withOverlays(run: (bundle: OverlaysBundle) => void): void {
        const cached = cachedPageBundle<OverlaysBundle>('DeskOverlaysBundle');
        if (cached) {
            run(cached);
            return;
        }
        loadOverlaysBundle().then(run).catch((error) => {
            this.toast('error', `浮层资源加载失败：${String(error)}`);
        });
    }

    /** 懒加载辅助页面包（`desk-aux.js`）：已加载后同步回调 ✓ */
    private _withAux(run: (bundle: AuxBundle) => void): void {
        const cached = cachedPageBundle<AuxBundle>('DeskAuxBundle');
        if (cached) {
            run(cached);
            return;
        }
        ensureAuxEnDict()
            .then(() => ensurePhase8EnDict().catch(() => null))
            .then(() => loadPageBundle<AuxBundle>(
                'desk-aux', 'desk-aux.js', 'DeskAuxBundle'))
            .then(run)
            .catch((error) => {
                this.toast('error', `页面资源加载失败：${String(error)}`);
            });
    }

    /** 标的资讯页独立懒加载包（`desk-aux-symbol.js`）✓ */
    private _withAuxSymbol(run: (bundle: AuxSymbolBundle) => void): void {
        const cached = cachedPageBundle<AuxSymbolBundle>(
            'DeskAuxSymbolBundle');
        if (cached) {
            run(cached);
            return;
        }
        ensurePhase8EnDict().catch(() => null)
            .then(() => loadPageBundle<AuxSymbolBundle>(
                'aux-symbol', 'desk-aux-symbol.js', 'DeskAuxSymbolBundle'))
            .then(run)
            .catch((error) => {
                this.toast('error', `页面资源加载失败：${String(error)}`);
            });
    }

    private _createHomePage(bundle: AuxBundle): void {
        const HomePage = bundle.HomePage;
        const page = new HomePage({
            theme: this._themeArg(),
            markets: this.markets,
            onCommand: (cmd, payload) => this.send(cmd, payload),
            onOpenQuote: () => this.openQuote(),
            onOpenLocal: (name) => this.openLocalChart(name || ''),
            onOpenChart: (symbol, name) => this.openSymbolRouted(symbol, name || ''),
            isLocalName: (name) => this.localDataNames.has(name),
            // 左键选中自选行 → 下面画 K 线（替代原来的折线 ✓）
            // ★ `local: true` = 本地数据集 → 后端只读本地静态 CSV，
            //   永不订阅在线行情 ✓（用户 2026-12-23）
            onPreviewBars: (symbol, cycle, local) => this.send('home_preview', {
                symbol, cycle, local: !!local,
            }),
            // 点「主力行情」某交易所 → 后端取该所主力合约 ✓
            onMainRows: (exchange) => this.send('home_main', { exchange }),
            onNew: () => {
                if (this.addButton) this._showNewMenu(this.addButton);
            },
            // 左下角「数据源」两行：点一下就打开对应登录框 ✓
            onLogin: (kind) => this.openLogin(kind as LoginKind),
            onToast: (level, text) => this.toast(level, text),
            defaultGroup: String(
                this.settingsValues.watch_default_group || 'recent'),
            onOpenWorkspace: () => this.openWorkspace(),
            onOpenReplayLab: () => this.openReplayLab(),
            onOpenAlerts: () => this.openAlertCenter(),
            // ★ PI 独立界面（对话 + 编辑代码；首页「预警中心」下面 ✓）
            onOpenPi: () => this.openPiWorkspace(),
            onOpenTv: () => this.openTvPage(),
            // ★ 首页事件日历右上角「资讯中心」：打开 / 切到资讯中心页 ✓
            onOpenInfo: () => this.openInfo(),
            // ★ 首页「布局」面板双击 → 打开对应的本地 / 实时图表布局 ✓
            onOpenLayout: (local, row) => this.openSavedLayout(local, row),
        });
        // ★ 首页入口悬停预取：不点下去也能提前下载页面 chunk / 样式 ✓
        try {
            page.element.addEventListener('pointerover', (event) => {
                const target = event.target as HTMLElement | null;
                const nav = target?.closest<HTMLElement>('[data-nav]')
                    ?.dataset.nav || '';
                if (nav === 'tv') {
                    prefetchPageAssets('desk-tv.js');
                } else if (nav === 'pi') {
                    prefetchPageAssets('desk-pi.js');
                } else if (nav === 'workspace' || nav === 'replay'
                        || nav === 'alerts') {
                    prefetchPageBundle('desk-aux.js');
                }
                if (target?.closest('[data-open-info]')) {
                    prefetchPageAssets('desk-info.js');
                }
            });
        } catch { /* ignore */ }
        page.hide();
        this.home = page;
        this.pages.set(HOME_TAB_ID, page);
        this.stack.appendChild(page.element);
    }

    /**
     * 实时图表（看盘窗口）→ **空白图表** + 自动弹「商品搜索」（P208 ✓）
     *
     * 没有合约的看盘页：图表区提示"按空格搜索合约 / 点商品搜索"，
     * 选到合约后自动 `switch_symbol` 到该合约 ✓
     */
    openBlankChart(forceNew = true): string {
        // 天勤已连接 → 后端给「主力 + 上期所第一个合约」；
        // 未连接 / 没有合约 → 仍然打开空白图表 + 商品搜索。
        //
        // ★ 用户实测 2026-11-18：已经开着一个实时图表时，再点「＋ → 实时图表」
        //   什么都不发生 —— 因为 `openChart()` 按 `chart:<合约>` 去重、直接
        //   `activate()` 了旧页。现在**每次都新开一页**（`~2 / ~3 …`）✓
        if (this.pendingRealtime) return '';
        this.pendingRealtime = true;
        this.pendingRealtimeNew = forceNew;
        this.send('default_realtime', {});
        window.setTimeout(() => {
            if (!this.pendingRealtime) return;
            this.pendingRealtime = false;
            this._openBlankChartFallback(this.pendingRealtimeNew);
        }, 2500);
        return '';
    }

    private _openBlankChartFallback(forceNew = true): void {
        if (!chartConstructor()) {
            this._whenChartReady(
                () => this._openBlankChartFallback(forceNew));
            return;
        }
        const placeholder = `blank:${Date.now()}`;
        const id = this.openChart(placeholder, {
            name: '实时图表', blank: true, label: '实时图表', forceNew,
        });
        const page = this.pages.get(id) as unknown as {
            openSymbolSearch?: () => void;
            setBlankHint?: (text: string) => void;
        } | null;
        window.setTimeout(() => {
            page?.setBlankHint?.('按 空格 搜索合约，或点「商品搜索」');
            page?.openSymbolSearch?.();
        }, 350);
    }

    /** 启动时恢复上次打开的图表（后端 `session` 补丁；只做一次 ✓） */
    private _restoreSession(patch: Record<string, any>): void {
        if (this.sessionRestored) return;
        const tabs = Array.isArray(patch.tabs)
            ? patch.tabs.slice(0, 12) : [];
        if (!tabs.length) return;
        this.sessionRestored = true;
        // 等 boot 的路由（首页 / 报价）跑完再建页，避免被覆盖 ✓
        window.setTimeout(() => {
            const restore = (): void => {
                if (this.tabs.size > 1) return;  // 用户已经手动开过图 ✓
                for (const item of tabs) {
                    const symbol = String(item?.symbol || '');
                    if (!symbol) continue;
                    try {
                        const id = this.openChart(symbol, {
                            name: String(item?.name || ''),
                            cycle: Number(item?.cycle) || undefined,
                        });
                        // ★ session 里带了每格合约（`layout: [...]`）→ 一起恢复！
                        //   以前只 openChart(symbol) → 重启后变成**单图**，
                        //   多格布局（比如 布局1 的 8 格）全没了
                        //   （用户 2026-12-17 实测 ✗）
                        const cells = (Array.isArray(item?.layout)
                            ? item.layout : []).map((row: unknown) =>
                            String(row || '')).filter(Boolean);
                        const page = this.pages.get(id);
                        if (page instanceof ChartPage && cells.length > 1) {
                            page.applyLayout({
                                symbols: cells, count: cells.length,
                            });
                            page.syncLayoutToBackend();
                        }
                    } catch { /* 单个失败不影响其它 ✓ */ }
                }
                if (tabs.length) {
                    this.toast('info', `已恢复上次会话：${tabs.length} 个图表`);
                }
            };
            if (!chartConstructor()) this._whenChartReady(restore);
            else restore();
        }, 80);
    }

    private _showNewMenu(anchor: HTMLElement): void {
        const futuresOn = !!this.markets.futures;
        const stocksOn = !!this.markets.stocks;
        const cryptoOn = !!this.markets.crypto;
        const ctpOn = !!this.markets.ctp;
        const xtpOn = !!this.markets.xtp;
        showMenuBelow(anchor, [
            {
                // ★ 首页恢复可用（P105）：点它才打开，启动不再自动出现 ✓
                label: '首页',
                run: () => this.openHome(),
            },
            {
                // ★ 离线也能打开：只显示本地缓存的合约，连上行情才更新 ✓
                label: '行情报价',
                run: () => this.openQuote(),
            },
            {
                // ★ 实时图表（看盘窗口）：打开**空白图表**，再用商品搜索 /
                //   键盘精灵选合约（用户要求 ✓）
                label: '实时图表（看盘窗口）',
                separator: true,
                run: () => this.openBlankChart(),
            },
            {
                // ★ 「＋ → 本地图表」= 新建一个**副本**（本地图表1 / 2 / 3…）
                //   本地图表可多开 → 一个页面一个策略 ✓
                label: '本地图表（minibt 内置数据 / CSV）',
                run: () => this.newLocalChart(),
            },
            {
                // ★ 「指标和策略」：仿 TradingView 的指标库（tv: 组 ✓）
                label: '指标和策略（TradingView 指标库）',
                separator: true,
                prefetch: () => prefetchPageAssets('desk-tv.js'),
                run: () => this.openTvPage(),
            },
            {
                // ★ PI 助手：**独立界面**（对话 + 编辑代码，不用先开图表 ✓）
                label: 'PI 助手（对话 / 编辑代码）',
                separator: true,
                prefetch: () => prefetchPageAssets('desk-pi.js'),
                run: () => this.openPiWorkspace(),
            },
            {
                // ★ AI 悬浮窗：随时在右下角问一句（`F1` ✓）
                label: 'AI 悬浮窗（对话 / 快捷键 F1）',
                run: () => this.openPiFloat(),
            },
            {
                // ★ 资讯中心：快讯 / 要闻 / 财经日历（AkShare 可选依赖 ✓）
                label: '资讯中心（快讯 / 要闻 / 财经日历）',
                prefetch: () => prefetchPageAssets('desk-info.js'),
                run: () => this.openInfo(),
            },
            {
                // ★ 策略实验室：因子评估 / 过拟合检验 / 参数扫描 / 流水线 ✓
                label: '策略实验室（因子 / 过拟合 / 参数扫描）',
                prefetch: () => prefetchPageAssets('desk-lab.js'),
                run: () => this.openLab(),
            },
            {
                // ★ 筛选器：报价字段条件筛选（S1）✓
                label: '筛选器（报价字段条件筛选）',
                prefetch: () => prefetchPageAssets('desk-screener.js'),
                run: () => this.openScreener(),
            },
            {
                // ★ 独立日志页：不打开图表也能看日志（用户要求 ✓）
                label: '运行日志',
                run: () => this.openLog(),
            },
            /* 四个扩展入口暂时关闭（用户 2026-11-11：使用频率低 + 功能未完善 ✓）
               定时任务页仍然开放（它是独立页，见下一条）✓
            {
                label: '交易工作台（订单票 / 风控 / 审计）',
                separator: true,
                run: () => this.openWorkbench(),
            },
            {
                label: '策略研究（walk-forward / 实验库）',
                run: () => this.openResearch(),
            },
            {
                label: '本地数据平台（质检 / 换月 / SQL）',
                run: () => this.openDataHub(),
            },
            {
                label: '平台 / 运维（Token / 告警 / 版本）',
                run: () => this.openOps(),
            },
            */
            {
                label: '定时任务（工具 / AI / 内置）',
                separator: true,
                run: () => this.openSchedule(),
            },
            {
                label: '告警中心（历史告警 / 搜索）',
                run: () => this.openAlertLog(),
            },
            {
                label: futuresOn ? '切换 / 重新登录期货账户…'
                    : '登录期货账户（天勤）…',
                separator: true,
                // ⚠ 首页暂停用 → 登录不再打开首页（只弹登录框 ✓）
                run: () => this.openLogin('futures'),
            },
            {
                label: stocksOn ? '股票已连接（重新连接…）'
                    : '连接股票（富途 OpenD）…',
                run: () => this.openLogin('stocks'),
            },
            {
                label: cryptoOn ? '加密行情已连接（重新连接…）'
                    : '连接加密行情（币安 · 只读）…',
                run: () => this.openLogin('crypto'),
            },
            {
                label: ctpOn ? '期货柜台已连接（重新连接…）'
                    : '连接期货柜台（CTP · 只读行情）…',
                run: () => this.openLogin('ctp'),
            },
            {
                label: xtpOn ? 'XTP 交易已连接（重新连接…）'
                    : '连接股票柜台（XTP · 交易）…',
                run: () => this.openLogin('xtp'),
            },
            {
                // 本地模拟账户（离线也能设置初始资金 / 手续费）
                label: '本地模拟账户…',
                prefetch: () => prefetchPageAssets('desk-settings.js'),
                run: () => this.openSettings('sim'),
            },
        ]);
    }

    /** 打开登录框（离线状态下的接入口 ✓） */
    openLogin(kind: LoginKind = 'futures',
              saved: Record<string, any> | null = null,
              notice?: { kind?: string; error?: string;
                         retry_at?: number }): LoginDialog {
        if (!this.login) {
            this._withOverlays((bundle) => {
                if (!this.login) {
                    const LoginDialog = bundle.LoginDialog;
                    this.login = new LoginDialog({
                        theme: this._themeArg(),
                        onSubmit: (target, values) => {
                        const proceed = (): void => {
                            this.send(target === 'stocks'
                                ? 'connect_stocks'
                                : (target === 'crypto' ? 'connect_crypto'
                                    : (target === 'ctp' ? 'connect_ctp'
                                        : (target === 'xtp' ? 'connect_xtp'
                                            : 'connect_futures'))), values);
                        };
                        if (target === 'futures' && this.markets.futures) {
                            // ★ 换账户会断开旧连接 → 二次确认（用户 2026-11-05 要求 ✓）
                            const message = appT('将断开当前账户并重新订阅，确认？')
                                + '\n\n'
                                + appT('同一组账户不会重连；换账户后图表会自动补齐数据');
                            void uiConfirm(message, { danger: true }).then((ok) => {
                                if (!ok) return;
                                (values as Record<string, unknown>).switch = true;
                                proceed();
                            });
                            return;
                        }
                        proceed();
                    },
                onTest: (values) => this.send(
                    values.kind === 'crypto' ? 'test_crypto'
                        : (values.kind === 'ctp' ? 'test_ctp'
                            : (values.kind === 'xtp' ? 'test_xtp'
                                : 'test_futu')), values),
                // ★ 股票「帮助」在弹窗里点「打开下载页面」才开外链（复刻 miniqt ✓）
                onOpenUrl: (url) => this.send('open_url', { url }),
                onHelp: (which) => {
                    const urls: Record<string, string> = {
                        futu: 'https://openapi.futunn.com/futu-api-doc/quick/'
                            + 'opend-base.html',
                        real: 'https://www.minibt.cn',
                        tqsdk: 'https://www.shinnytech.com/tqsdk',
                    };
                    this.send('open_url', { url: urls[which] || urls.futu });
                },
                onCommand: (target) => this.send('login_info', { kind: target }),
                // ★ 字段一变就落盘（不依赖点「登录」✓ 用户 2026-11-05）
                        onDirty: (kind, values) => {
                            this.loginCache[kind] = { ...values };
                            this.send('login_save', { kind, values });
                        },
                    });
                }
                this.login.setTheme(this.theme);
                // ★ 先用**前端缓存**同步预填（点开就有数据，不等后端 ✓）
                const cached = saved || this.loginCache[kind] || null;
                this.login.open(kind, cached);
                if (notice?.error) {
                    this.login.setSourceNotice(
                        kind, notice.error, notice.retry_at);
                }
                this.send('login_info', { kind });    // 后端再校正一次 ✓
            });
            return this.login as unknown as LoginDialog;
        }
        this.login.setTheme(this.theme);
        // ★ 先用**前端缓存**同步预填（点开就有数据，不等后端 ✓）
        const cached = saved || this.loginCache[kind] || null;
        this.login.open(kind, cached);
        if (notice?.error) {
            this.login.setSourceNotice(kind, notice.error, notice.retry_at);
        }
        this.send('login_info', { kind });        // 后端再校正一次 ✓
        return this.login;
    }

    /** 对所有已打开的本地图表页的编辑器跑一个回调 ✓ */
    /** 每个页面里的编辑器都刷一遍（策略按钮 / 大纲 等 ✓） */
    private _refreshEditors(): void {
        const list: Array<{ refreshStrategyButtons?: () => void }> = [];
        for (const page of this.pages.values()) {
            const panel = (page as unknown as {
                editorPanel?: { refreshStrategyButtons?: () => void } })
                .editorPanel;
            if (panel) list.push(panel);
        }
        for (const panel of list) panel.refreshStrategyButtons?.();
    }

    private _forEditors(run: (page: ChartPage | LocalChartPage) => void): void {
        // ★ 实时图表（ChartPage）也有编辑器面板：以前只遍历 LocalChartPage →
        //   看盘窗口的「策略实盘 / 停止实盘」按钮永远收不到状态，
        //   停止按钮一直禁用（用户实测 ✗）
        for (const page of this.pages.values()) {
            if (!(page instanceof ChartPage)
                && !(page instanceof LocalChartPage)) continue;
            const editor = page.editorPanel;
            if (editor) run(page);
        }
    }

    /**
     * 禁用指定区域的**原生右键菜单**（2026-11-02 用户要求 ✓）
     *
     * 覆盖：主界面顶栏、看盘 / 本地图表工具栏、左侧画线导航条、右侧二级报价；
     * 图表 iframe 内部由驱动自己 `preventDefault` 后回调 `chartMenu`（我们自己的
     * 菜单）✓；编辑器 / 输入框 / 下拉**保留**原生菜单（复制、粘贴要用 ✓）。
     */
    private _blockNativeMenus(): void {
        if ((this as unknown as { _menusBlocked?: boolean })._menusBlocked) return;
        (this as unknown as { _menusBlocked?: boolean })._menusBlocked = true;
        const blocked = [
            '.desk-topbar',
            '.desk-chart-toolbar',
            '.desk-toolbar',
            '.desk-draw-rail',
            '.desk-book',
            '.desk-strategy-lab',
            '.desk-quote-head',
            '.desk-settings',      // 设置页空白区域禁用原始右键菜单 ✓
            '.desk-tv',            // 指标和策略页（卡片自己有右键菜单 ✓）
            // ★ 「指标、衡量标准和策略」选择器（pylightcharts IndicatorPicker）
            //   —— 用户 2026-11-08：这里的**原始右键菜单**要禁用 ✓
            //   （搜索框/输入框走下面的 allow，粘贴仍然可用 ✓）
            '.pylc-ip-mask',
            '.pylc-ip',
            // 其它 pylightcharts 浮层（模板选择器 / 提醒对话框…）同样禁用
            '.pylc-tp-mask',        // 模板选择器
            '.pylc-al-mask',        // 预警对话框
            '.pylc-ss-mask',        // 合约搜索
            '.pylc-menu',
            '.desk-menu',          // 工具栏下拉菜单（指标 / 模板 / 🗑 …）
        ].join(', ');
        const allow = [
            'input', 'textarea', 'select', '[contenteditable="true"]',
            '.cm-editor', '.desk-editor-body', '.desk-editor-panel',
        ].join(', ');
        document.addEventListener('contextmenu', (event) => {
            const target = event.target as HTMLElement | null;
            if (!target || typeof target.closest !== 'function') return;
            if (target.closest(allow)) return;      // 输入 / 可编辑区 → 原生菜单 ✓
            if (target.closest(blocked)) event.preventDefault();
        });
    }

    /** 编辑器「帮助」：复刻 MiniQT 的 Pi Agent Web 环境配置指引 ✓ */
    private _showEditorHelp(text: string, textEn = ''): void {
        if (!text && !textEn) return;
        ensureDeskDialogStyle();      // 没登录过也要有弹窗样式 ✓
        if (this.helpDialog) this.helpDialog.remove();
        const bodyText = getAppLanguage() === 'en'
            ? (textEn || text) : text;
        const mask = document.createElement('div');
        mask.className = 'desk-help-mask';
        const box = document.createElement('div');
        box.className = 'desk-help-box desk-help-wide';
        const head = document.createElement('div');
        head.className = 'desk-help-head';
        head.innerHTML = '<span>帮助</span>';
        const close = document.createElement('button');
        close.className = 'desk-help-close';
        close.textContent = '✕';
        close.title = '关闭';
        head.appendChild(close);
        const body = document.createElement('div');
        body.className = 'desk-help-body';
        const pre = document.createElement('pre');
        pre.className = 'desk-help-pre';
        pre.textContent = bodyText;
        body.appendChild(pre);
        const foot = document.createElement('div');
        foot.className = 'desk-help-foot';
        const ok = document.createElement('button');
        ok.className = 'desk-help-btn primary';
        ok.textContent = '确定';
        foot.appendChild(ok);
        box.append(head, body, foot);
        mask.appendChild(box);
        const dismiss = () => {
            mask.remove();
            this.helpDialog = null;
        };
        close.addEventListener('click', dismiss);
        ok.addEventListener('click', dismiss);
        mask.addEventListener('mousedown', (event) => {
            if (event.target === mask) dismiss();
        });
        document.body.appendChild(mask);
        this.helpDialog = mask;
    }

    /**
     * 「文件里有多个策略」→ 让用户选一个再加到图表 ✓
     *
     * 点某个策略 → 把同一个 `editor_add_indicator` 请求补上 `strategy: 类名`
     * 重发一次（后端 `_pick_strategy_class` 按名字取 ✓）；点「取消」什么都不做。
     */
    showStrategyChoice(info: Record<string, any>): void {
        ensureDeskDialogStyle();      // 弹窗样式和「帮助」共用 ✓
        if (this.choiceDialog) this.choiceDialog.remove();
        const items = (Array.isArray(info.strategies) ? info.strategies
            : []) as Array<{ name?: string; doc?: string }>;
        const mask = document.createElement('div');
        mask.className = 'desk-help-mask';
        const box = document.createElement('div');
        box.className = 'desk-help-box desk-choice-box';
        const head = document.createElement('div');
        head.className = 'desk-help-head';
        head.innerHTML = '<span>选择策略</span>';
        const close = document.createElement('button');
        close.className = 'desk-help-close';
        close.textContent = '✕';
        close.title = '关闭';
        head.appendChild(close);
        const body = document.createElement('div');
        body.className = 'desk-help-body desk-choice-body';
        const tip = document.createElement('div');
        tip.className = 'desk-choice-tip';
        const file = String(info.path || '').replace(/^.*[\/]/, '');
        tip.textContent = `${file} 里有 ${items.length} 个策略，`
            + '选一个加到图表：';
        body.appendChild(tip);
        const dismiss = (): void => {
            mask.remove();
            this.choiceDialog = null;
        };
        for (const item of items) {
            const name = String(item.name || '');
            if (!name) continue;
            const row = document.createElement('button');
            row.className = 'desk-choice-item';
            const title = document.createElement('b');
            title.textContent = name;
            row.appendChild(title);
            const doc = String(item.doc || '');
            if (doc) {
                const desc = document.createElement('span');
                desc.textContent = doc;
                row.appendChild(desc);
            }
            row.addEventListener('click', () => {
                dismiss();
                this.send('editor_add_indicator', {
                    path: String(info.path || ''),
                    local: !!info.local,
                    symbol: String(info.symbol || ''),
                    cell: Number(info.cell) || 0,
                    page: String(info.page || ''),
                    strategy: name,
                });
            });
            body.appendChild(row);
        }
        const foot = document.createElement('div');
        foot.className = 'desk-help-foot';
        const cancel = document.createElement('button');
        cancel.className = 'desk-help-btn';
        cancel.textContent = '取消';
        cancel.addEventListener('click', dismiss);
        foot.appendChild(cancel);
        box.append(head, body, foot);
        mask.appendChild(box);
        close.addEventListener('click', dismiss);
        mask.addEventListener('mousedown', (event) => {
            if (event.target === mask) dismiss();
        });
        document.body.appendChild(mask);
        this.choiceDialog = mask;
    }

    /** 模态提醒弹窗（体检没通过 / 加到图表失败 ✓） */
    showAlert(info: {
        title?: string; message?: string; detail?: string;
        level?: string; i18nKey?: string; params?: Record<string, unknown>;
        titleI18nKey?: string; titleParams?: Record<string, unknown>;
    }): void {
        ensureDeskDialogStyle();      // 同上 ✓
        const level = String(info.level || 'warning');
        if (this.alertDialog) this.alertDialog.remove();
        const mask = document.createElement('div');
        mask.className = 'desk-help-mask';
        const box = document.createElement('div');
        box.className = 'desk-help-box desk-alert-box';
        const head = document.createElement('div');
        head.className = 'desk-help-head';
        const headLabel = level === 'error' ? '错误'
            : (level === 'info' ? '提示' : '提醒');
        head.innerHTML = `<span>${backendTranslateText(headLabel)}</span>`;
        const close = document.createElement('button');
        close.className = 'desk-help-close';
        close.textContent = '✕';
        close.title = backendTranslateText('关闭');
        head.appendChild(close);
        const body = document.createElement('div');
        body.className = 'desk-help-body desk-alert-body';
        const title = document.createElement('div');
        title.className = `desk-alert-title is-${level}`;
        title.textContent = backendTitle(info, '提示');
        const message = document.createElement('div');
        message.className = 'desk-alert-message';
        message.textContent = backendText(info, 'message');
        body.append(title, message);
        const detail = backendTranslateText(info.detail || '');
        if (detail) {
            const tag = document.createElement('div');
            tag.className = 'desk-alert-detail';
            tag.textContent = detail;
            body.appendChild(tag);
        }
        const foot = document.createElement('div');
        foot.className = 'desk-help-foot';
        const ok = document.createElement('button');
        ok.className = 'desk-help-btn primary';
        ok.textContent = backendTranslateText('知道了');
        foot.appendChild(ok);
        box.append(head, body, foot);
        mask.appendChild(box);
        const dismiss = (): void => {
            mask.remove();
            this.alertDialog = null;
        };
        close.addEventListener('click', dismiss);
        ok.addEventListener('click', dismiss);
        mask.addEventListener('mousedown', (event) => {
            if (event.target === mask) dismiss();
        });
        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape') dismiss();
        }, { once: true });
        document.body.appendChild(mask);
        this.alertDialog = mask;
        ok.focus();
    }

    /** 策略管理（看盘窗口「指标 → 策略管理…」✓ 界面复用「布局管理」） */
    showStrategyManage(patch: Record<string, any>): void {
        if (this.strategyManager) {
            this.strategyManager.open((patch.rows || []) as StrategyRow[]);
            return;
        }
        void loadDeskExtrasBundle().then((bundle) => {
            if (!this.strategyManager) {
                const StrategyManager = bundle.StrategyManager;
                const manager = new StrategyManager();
                manager.onToggleCallback = (row, key, value) => {
                    // ★ 策略实盘那一行：用 `file` 定位（symbol 只是显示名 ✓）
                    this.send('strategy_manage_update', {
                        action: 'toggle', symbol: row.symbol,
                        cell: row.cell || 0, key, value,
                        live: !!row.live, file: row.file || row.path || '',
                    });
                };
                manager.onDeleteCallback = (row) => {
                    this.send('strategy_manage_update', {
                        action: 'delete', symbol: row.symbol,
                        // ★ 本地图表行带 `key`（页签 id / CSV 名）→ 后端按它删 ✓
                        key: (row as unknown as { key?: string }).key || '',
                        cell: row.cell || 0, local: !!row.local,
                        live: !!row.live, file: row.file || row.path || '',
                    });
                };
                document.body.appendChild(manager.element);
                this.strategyManager = manager;
            }
            this.strategyManager.open((patch.rows || []) as StrategyRow[]);
        }).catch(() => {
            this.toast('warning', '策略管理模块加载失败');
        });
    }

    private _goHome(): void {
        this.openHome();
    }

    /** 收起首页（离线启动时默认不显示，用户点「首页」再打开 ✓） */
    private _dropHome(): void {
        if (!this.tabs.has(HOME_TAB_ID)) return;
        this.pages.delete(HOME_TAB_ID);
        this.tabs.delete(HOME_TAB_ID);
        this.buttons.get(HOME_TAB_ID)?.remove();
        this.buttons.delete(HOME_TAB_ID);
        this.home?.element.remove();
        this.home = null;
        this.homeActive = false;
    }

/** 启动时是否自动打开首页（`boot.home`；**只有命令行带账号**才为真 ✓） */
    private autoHome = false;

    /** 打开（必要时重建）首页 ✓ */
    openHome(): void {
        if (!this.tabs.has(HOME_TAB_ID)) {
            this._withAux((bundle) => {
                if (!this.tabs.has(HOME_TAB_ID)) {
                    this._createHomePage(bundle);
                    this._addTab({ id: HOME_TAB_ID, label: '首页', kind: 'home' });
                    // ★ 首页固定在 logo 与「＋」之间（可关闭页全部在「＋」右边）✓
                    const button = this.buttons.get(HOME_TAB_ID);
                    if (button) this.homeStrip.prepend(button);
                }
                this.home?.setMarkets(this.markets);
                this.activate(HOME_TAB_ID);
                this.send('home', { active: true });
            });
            return;
        }
        this.home?.setMarkets(this.markets);
        this.activate(HOME_TAB_ID);
        this.send('home', { active: true });
        // ★ 事件日历的刷新统一放在 `activate()` 里（打开 / 切回首页各一次 ✓）
    }

    /**
     * 首页「布局」面板：双击某条已保存布局 → 打开对应的图表页并应用它 ✓
     *
     * * 本地图表布局 → 复用空白本地页 / 新建本地页 → `layout_apply {local, page}`；
     * * 实时图表布局 → 打开布局第 1 格的合约（已有 `chart:合约` 页则切过去）
     *   → `layout_apply {symbol, page}`。
     */
    openSavedLayout(local: boolean, row: HomeLayoutRow): void {
        const key = String(row?.key || row?.name || '');
        if (!key) return;
        if (local) {
            if (!localChartConstructor()) {
                this._whenLocalChartReady(
                    () => this.openSavedLayout(local, row));
                return;
            }
            const id = this.openLocalChart('');
            if (!id) return;
            const page = this.pages.get(id);
            if (page instanceof LocalChartPage) {
                // 后端「活动本地页」= 这一页（同页第二次打开时 activate 不会再报 ✓）
                this.send('local_cells', {
                    page: id,
                    cells: page.cellNames.filter((name) => !!name),
                });
            }
            this.send('layout_apply', {
                local: true, key, page: id, symbol: '',
            });
            return;
        }
        if (!chartConstructor()) {
            this._whenChartReady(() => this.openSavedLayout(local, row));
            return;
        }
        const cells = Array.isArray(row?.cells) ? row.cells : [];
        const symbol = String(cells[0]?.symbol || '');
        if (!symbol) {
            this.toast('warning', '这个实时布局里没有可打开的合约');
            return;
        }
        if (this.localDataNames.has(symbol)) {
            this.toast('warning',
                `布局里的合约是本地数据（${symbol}），不能按实时图表打开`);
            return;
        }
        const id = this.openChart(symbol);
        if (!id || !(this.pages.get(id) instanceof ChartPage)) return;
        this.send('layout_apply', { symbol, key, page: id });
    }

    // ------------------------------------------------------- workspace session
    private _workspaceRestored = false;
    private _workspaceReady = false;
    private _workspaceTimer = 0;
    private readonly _workspaceKey = 'minibt.desk.workspace.v1';
    /** D5：工作区 saved revision / dirty 标识 ✓ */
    private _workspaceRevision = 0;
    private _workspaceSavedSig = '';
    private _workspaceSavedTabs: Array<Record<string, unknown>> = [];
    private readonly _workspaceTabSigs = new Map<string, string>();

    /** 去掉保存时被剔除的 layoutSave，保证比较口径一致 ✓ */
    private _workspaceNormalizeTab(tab: Record<string, unknown>):
            Record<string, unknown> {
        const copy = {...tab};
        delete (copy as { layoutSave?: unknown }).layoutSave;
        return copy;
    }

    private _workspaceTabSig(tab: Record<string, unknown>): string {
        try {
            return JSON.stringify(this._workspaceNormalizeTab(tab));
        } catch {
            return String(tab);
        }
    }

    private _workspaceCurrentTabs(): Array<Record<string, unknown>> {
        return this.workspacePayload().tabs.map((tab) =>
            this._workspaceNormalizeTab(tab));
    }

    private _setWorkspaceBaseline(tabs: Array<Record<string, unknown>>,
                                  revision = 0): void {
        const normalized = tabs.map((tab) => this._workspaceNormalizeTab(tab));
        this._workspaceSavedTabs = JSON.parse(JSON.stringify(normalized));
        this._workspaceSavedSig = JSON.stringify(normalized);
        this._workspaceTabSigs.clear();
        for (const tab of normalized) {
            const id = String(tab.tabId || tab.id || '');
            if (id) this._workspaceTabSigs.set(id, this._workspaceTabSig(tab));
        }
        this._workspaceRevision = Math.max(0, Number(revision) || 0);
    }

    /** 当前工作区相对上次保存是否有未保存修改 ✓ */
    workspaceDirty(): boolean {
        if (!this._workspaceReady) return false;
        try {
            return JSON.stringify(this._workspaceCurrentTabs())
                !== this._workspaceSavedSig;
        } catch {
            return false;
        }
    }

    /** 单个图表页是否有未保存的工作区修改（未保存过也算 dirty）✓ */
    private _tabWorkspaceDirty(id: string): boolean {
        const tab = this.tabs.get(id);
        if (!tab || (tab.kind !== 'chart' && tab.kind !== 'local')) {
            return false;
        }
        const page = this.pages.get(id) as unknown as {
            workspaceSnapshot?: () => Record<string, unknown>;
        } | undefined;
        if (!page?.workspaceSnapshot) return false;
        try {
            const snap = page.workspaceSnapshot();
            const cells: unknown[] = Array.isArray(snap.cells)
                ? snap.cells : [];
            if (tab.kind === 'local'
                    && !cells.some((name) => !!name)) {
                return false;
            }
            snap.tabId = id;
            snap.tabKind = tab.kind;
            const saved = this._workspaceTabSigs.get(id);
            return saved === undefined
                || this._workspaceTabSig(snap) !== saved;
        } catch {
            return false;
        }
    }

    /**
     * 把这个页签记成「已经存进命名布局」（关它时不再提示"还没保存到工作区"）✓
     *
     * 用户 2026-12-25：右键「保存当前布局」→ 提示「已保存布局：LPP2701」✓
     * 接着关这个页签却说「还没有保存到工作区，关闭后将被删除」✗
     * —— 工作区（关程序时的页签快照）和布局是两回事；已存进布局同样算存好了。
     * 这里把**当前**快照当成基线：之后没再改 → 关它不提示；
     * 改了（加指标 / 换合约…）→ 仍会提示「有未保存的修改」✓
     */
    private _markTabLayoutSaved(id: string): void {
        const tab = this.tabs.get(id);
        if (!tab || (tab.kind !== 'chart' && tab.kind !== 'local')) return;
        const page = this.pages.get(id) as unknown as {
            workspaceSnapshot?: () => Record<string, unknown>;
        } | undefined;
        if (!page?.workspaceSnapshot) return;
        try {
            const snap = page.workspaceSnapshot();
            const cells: unknown[] = Array.isArray(snap.cells)
                ? snap.cells : [];
            if (tab.kind === 'local'
                    && !cells.some((name) => !!name)) {
                return;
            }
            snap.tabId = id;
            snap.tabKind = tab.kind;
            this._workspaceTabSigs.set(id, this._workspaceTabSig(snap));
        } catch { /* ignore */ }
    }

    /** 只在关闭时保存（用户要求不要每 2 秒写盘 ✓） */
    private _bindWorkspacePersistence(): void {
        if (this._workspaceTimer) return;
        this._workspaceTimer = 1;
        window.addEventListener('beforeunload', () => this.saveWorkspace());
        window.addEventListener('pagehide', () => this.saveWorkspace());
        try {
            window.addEventListener('minibt-pi-ask', (event: any) => {
                const detail = event?.detail || {};
                const text = String(detail.text || '').trim();
                if (!text) return;
                this.analyzeInfoWithPi(text, String(detail.title || ''));
            });
        } catch { /* ignore */ }
    }

    /** Qt 壳关闭前会直接调用这个入口 ✓ */
    saveWorkspace(): void {
        this._workspaceReady = true;
        this._saveWorkspace();
    }

    /** 当前工作区快照（Qt 壳关窗前会把它取回 Python 落盘 ✓） */
    workspacePayload(): {
        tabs: Array<Record<string, unknown>>;
        at: number;
        ready: boolean;
        active: string;
        piOpen: boolean;
    } {
        const tabs: Array<Record<string, unknown>> = [];
        for (const [id, tab] of this.tabs) {
            // ★ PI 助手页面没有 workspaceSnapshot，但也要记下来：
            //   关闭时 PI 开着 → 重启后自动重新打开；没开 → 不打开 ✓
            if (id === PI_TAB_ID || tab.kind === 'pi') {
                tabs.push({
                    id: PI_TAB_ID,
                    tabId: PI_TAB_ID,
                    kind: 'pi',
                    tabKind: 'pi',
                });
                continue;
            }
            const page = this.pages.get(id) as unknown as {
                workspaceSnapshot?: () => Record<string, unknown>;
                options?: { tvKey?: string };
            } | undefined;
            if (!page?.workspaceSnapshot) continue;
            // ★ 指标和策略页（`tv:` / 带 tvKey）是独立图表页，不是本地 CSV
            //   工作区；以前按本地页保存，重启后会在本地图表里重复加载 ✗
            if (tab.kind === 'tv' || id.startsWith('tv:')
                    || page.options?.tvKey) {
                continue;
            }
            try {
                const snap = page.workspaceSnapshot();
                snap.tabId = id;
                snap.tabKind = tab.kind;
                const flags = page as unknown as {
                    botPaused?: boolean; copyOf?: string;
                };
                if (flags.botPaused) snap.botPaused = true;
                if (flags.copyOf) snap.copyOf = String(flags.copyOf);
                snap.toolbox = {
                    realtime: getToolboxOn(TOOLBOX_KEY_REALTIME),
                    local: getToolboxOn(TOOLBOX_KEY_LOCAL),
                };
                tabs.push(snap);
            } catch (error) {
                // ★ 单页快照失败**不能静默**：这一页会从工作区里消失 →
                //   重启后少一个图表（用户 2026-12-17 实测：实时图表没了 ✗）
                try {
                    this.send('client_log', {
                        text: `[工作区] 页签 ${id} 快照失败：${String(
                            (error as { message?: string })?.message
                            || error)}`,
                        level: 'warning',
                    });
                } catch { /* ignore */ }
            }
        }
        return {
            tabs, at: Date.now(), ready: this._workspaceReady,
            active: this.activeId || '',
            piOpen: this.tabs.has(PI_TAB_ID),
        };
    }

    private _saveWorkspace(): void {
        // 启动恢复完成前不要用空工作区覆盖上次快照 ✗
        if (!this._workspaceReady) return;
        const payload = this.workspacePayload();
        const tabs = payload.tabs;
        try {
            if (tabs.length) {
                // 关闭时覆盖布局由 Qt 壳落盘前的 layoutSave 处理；localStorage
                // 快照不必重复存整份 layoutSave（减小体积 ✓）
                const savedTabs = tabs.map((tab) =>
                    this._workspaceNormalizeTab(tab));
                this._workspaceRevision += 1;
                this._setWorkspaceBaseline(savedTabs, this._workspaceRevision);
                window.localStorage.setItem(this._workspaceKey,
                    JSON.stringify({...payload, tabs: savedTabs,
                        revision: this._workspaceRevision,
                        savedAt: Date.now()}));
            } else {
                window.localStorage.removeItem(this._workspaceKey);
                this._workspaceRevision += 1;
                this._setWorkspaceBaseline([], this._workspaceRevision);
            }
        } catch { /* 存储禁用：忽略 ✓ */ }
        try {
            const kinds: Record<string, number> = {};
            for (const tab of tabs) {
                const kind = String(tab.kind || tab.tabKind || '?');
                kinds[kind] = (kinds[kind] || 0) + 1;
            }
            this.send('client_log', {
                text: `[工作区] 保存 ${tabs.length} 个页签 ${JSON.stringify(kinds)}`,
                level: 'info',
            });
        } catch { /* 关闭阶段发不出去也不影响落盘 ✓ */ }
    }

    /** 重启恢复：先建页，再按保存的布局 / 指标 / 策略逐格还原 ✓ */
    private _restoreWorkspace(): void {
        if (this._workspaceRestored) return;
        this._workspaceRestored = true;
        let saved: {
            tabs?: Array<Record<string, unknown>>;
            active?: string;
            piOpen?: boolean;
        } | null = null;
        // ★ 优先用 Qt 壳注入的 Python 快照（localStorage 在 file:// 页面里
        //   可能不落盘 → 重启后本地图表消失 ✗）；浏览器壳继续用 localStorage ✓
        const injected = (window as unknown as {
            __deskWorkspace?: {
                tabs?: Array<Record<string, unknown>>;
                active?: string;
                piOpen?: boolean;
            };
        }).__deskWorkspace;
        // ★ 有注入就用注入（**空列表也算**：后端已过滤掉未登录的加密 / 股票页；
        //   不能因为空就回退 localStorage，否则又建出空图表 ✗）
        if (injected && Array.isArray(injected.tabs)) {
            saved = injected;
        } else {
            try {
                saved = JSON.parse(window.localStorage.getItem(
                    this._workspaceKey) || 'null');
            } catch { saved = null; }
        }
        const tabs = (saved?.tabs || []).slice(0, 12);
        this._setWorkspaceBaseline(tabs,
            Number((saved as { revision?: number } | null)?.revision || 0));
        const activeId = String(saved?.active || '');
        const piOpen = saved?.piOpen === true || tabs.some((item) =>
            String(item?.kind || '') === 'pi'
            || String(item?.tabKind || '') === 'pi'
            || String(item?.id || item?.tabId || '') === PI_TAB_ID);
        if (!tabs.length && !piOpen) {
            this._workspaceReady = true;
            try {
                this.send('client_log', {
                    text: '[工作区] 没有找到上次的工作区快照', level: 'info',
                });
            } catch { /* ignore */ }
            return;
        }
        try {
            this.send('client_log', {
                text: `[工作区] 读取 ${tabs.length} 个页签，开始恢复`,
                level: 'info',
            });
        } catch { /* ignore */ }

        let restoredPi = false;
        for (const item of tabs) {
            try {
                const tabKind = String(item.tabKind || '');
                const tabId = String(item.id || item.tabId || '');
                // ★ PI 助手：当时开着才恢复（没开时上面 piOpen=false 不会进来）✓
                if (tabKind === 'pi' || String(item.kind || '') === 'pi'
                        || tabId === PI_TAB_ID) {
                    this.openPiWorkspace();
                    restoredPi = true;
                    continue;
                }
                // 兼容旧快照：指标和策略页以前被误存成 local，直接忽略 ✓
                if (tabKind === 'tv' || tabId.startsWith('tv:')) continue;
                if (String(item.kind || '') === 'local') {
                    this._restoreLocalWorkspace(item);
                } else {
                    this._restoreChartWorkspace(item);
                }
            } catch (error) {
                try { recordClientFailure('workspace', 'restore', error); } catch { /* ignore */ }
                console.warn('[desk] 恢复工作区失败', error);
            }
        }
        // 极端情况（页签超过 12 个被截掉）仍按 piOpen 恢复 PI 助手 ✓
        if (piOpen && !restoredPi) {
            try {
                this.openPiWorkspace();
                restoredPi = true;
            } catch (error) {
                console.warn('[desk] 恢复 PI 助手失败', error);
            }
        }
        // 还原关闭时的激活页签：PI 当时在前台就停在 PI；否则切回原图表 ✓
        if (restoredPi) {
            if (activeId === PI_TAB_ID) {
                this.activate(PI_TAB_ID);
            } else if (activeId && this.tabs.has(activeId)) {
                this.activate(activeId);
            }
        } else if (activeId && this.tabs.has(activeId)) {
            this.activate(activeId);
        }
        // 给页面补丁 / 指标命令留出时间，再允许周期保存 ✓
        window.setTimeout(() => { this._workspaceReady = true; }, 1500);
    }

    /**
     * 旧快照 / 后端 line payload → 可恢复的指标 key + params ✓
     *
     * 旧快照按「线条」保存（一个 ADX 可能 6 条线），直接恢复会加 6 个；
     * 实时图表还会把 `pta_adx:adx` 这种线 key 当指标 key → 后端判未知。
     * 这里统一还原成目录 key（`pta_adx` / `tv:MACD` / `pi:cat/file`）。
     */
    private _indicatorRestoreRow(row: Record<string, unknown>): {
        key: string; params: Record<string, unknown>; identity: string;
    } {
        const raw = String(row.source || row.key || '');
        const lower = raw.toLowerCase();
        let key = raw;
        if (!row.source) {
            if (lower.startsWith('tv:')) {
                key = raw.split(':').slice(0, 2).join(':');
            } else if (lower.startsWith('pi:')) {
                key = raw.split(':').length >= 3
                    ? raw.slice(0, raw.lastIndexOf(':')) : raw;
            } else {
                key = raw.split(':')[0];
            }
        }
        const params = (row.params || {}) as Record<string, unknown>;
        return {
            key, params,
            identity: `${key}|${JSON.stringify(params)}`,
        };
    }

    /** 等这一页真的拿到 K 线再补指标 / 策略（默认最多等 8 秒）✓ */
    private _whenPageReady(page: unknown, run: () => void, attempt = 0,
                           maxAttempts = 80): void {
        const target = page as {
            bars?: unknown[];
            cellBars?: unknown[][]
        } | null;
        const bars = target?.bars;
        const cells = target?.cellBars;
        const ready = (Array.isArray(bars) && bars.length > 0)
            || (Array.isArray(cells) && cells.some((list) =>
                Array.isArray(list) && list.length > 0));
        if (ready || attempt >= maxAttempts) {
            run();
            return;
        }
        window.setTimeout(
            () => this._whenPageReady(page, run, attempt + 1, maxAttempts), 100);
    }

    /** 工作区里的比较商品：重新向后端要 K 线，前端收到 compare_kline 再挂 ✓ */
    private _restoreCompareWorkspace(
            item: Record<string, unknown>, cells: string[],
            pageId: string, local: boolean): void {
        const rows = (item.compare || []) as Array<
            Record<string, unknown> | null>;
        rows.forEach((row, cell) => {
            if (!row) return;
            const symbol = String(row.symbol || '');
            if (!symbol) return;
            this.send('compare_load', {
                symbol,
                mode: String(row.mode || 'price'),
                cell,
                page: pageId,
                cycle: Number(row.cycle) || undefined,
                local,
            });
            void cells;
        });
    }

    private _restoreChartWorkspace(item: Record<string, unknown>,
                                   forceNew = false): void {
        if (!chartConstructor()) {
            this._whenChartReady(
                () => this._restoreChartWorkspace(item, forceNew),
                () => {
                    const symbol = String(item.symbol || '');
                    if (symbol) this.openChart(symbol, { forceNew: true });
                });
            return;
        }
        const symbol = String(item.symbol || '');
        if (!symbol) return;
        const wanted = String(item.id || '');
        let page = forceNew ? undefined : this.pages.get(wanted);
        if (!(page instanceof ChartPage)) {
            const id = this.openChart(symbol, {
                name: String(item.name || ''),
                cycle: Number(item.cycle) || undefined,
                forceNew: forceNew || (wanted.startsWith('chart:') && wanted
                    !== `chart:${symbol}`),
            });
            page = this.pages.get(id);
        }
        if (!(page instanceof ChartPage)) {
            try {
                this.send('client_log', {
                    text: `[工作区] 实时图表打不开：${symbol}`, level: 'warning',
                });
            } catch { /* ignore */ }
            return;
        }
        const pageId = String(this._pageIdOf(page) || wanted);
        const layout = item.layout as never;
        const chartType = String(item.chartType || '');
        // ★ 先不要 layout_sync（此时每格合约还是主合约，后端会立刻把
        //   主合约 K 线推给每一格 → 重启后 9 格全变成 PP2701 / 图标却对 ✓）
        //   等下面恢复每格合约 / 周期后再统一同步后端 ✓
        if (layout) page.setLayoutSpec(layout, false);
        if (Array.isArray(item.cellSettings)) {
            (page as unknown as {
                restoreCellSettings?: (value: unknown, custom?: unknown) => void;
            }).restoreCellSettings?.(item.cellSettings, item.cellCustom);
        } else {
            (page as unknown as {restoreChartView?: (view: unknown) => void})
                .restoreChartView?.(item.view);
            (page as unknown as {restoreChartExtra?: (value: unknown) => void})
                .restoreChartExtra?.(item.extra);
        }
        (page as unknown as {restoreMarkers?: (value: unknown) => void})
            .restoreMarkers?.(item.markers);
        const toolbox = (item.toolbox || {}) as {realtime?: boolean};
        if (typeof toolbox.realtime === 'boolean') {
            page.setToolBox(toolbox.realtime);
        }
        const cells = (item.cells || []) as string[];
        const names = (item.names || []) as string[];
        cells.forEach((symbol, cell) => {
            if (!symbol) return;
            if (cell > 0 || String(names[cell] || '')) {
                // 只改前端符号（不通知后端；避免旧的 switch 流程清指标）
                // ⚠ 名称也要恢复：否则其它格 K 线信息 / 水印会回退主合约名 ✗
                (page as unknown as {
                    setCellSymbol?: (c: number, s: string, n?: string) => void;
                }).setCellSymbol?.(cell, symbol, String(names[cell] || ''));
            }
        });
        // ★ 名称按工作区快照写回（空 = 按该格合约去查）：
        //   `setCellSymbol` 在合约已相同时会提前返回，光靠它清不掉
        //   「继承自主合约的旧名」→ 8 格水印全写「铝合金2612」✗
        (page as unknown as {
            setCellNames?: (value: Array<string | undefined>) => void;
        }).setCellNames?.(names);
        // ★ 每格可视 K 线根数（布局 / 工作区保存的视窗）→ 数据到位就恢复 ✓
        const savedView = (item.visibleBars || []) as unknown[];
        if (Array.isArray(savedView) && savedView.length) {
            (page as unknown as {
                restoreVisibleBars?: (value: Array<number | undefined>) => void;
            }).restoreVisibleBars?.(savedView.map((value) => Number(value) || 0));
        }
        const savedCycles = (item.cycles || []) as unknown[];
        savedCycles.forEach((value, cell) => {
            const cycle = Number(value);
            if (Number.isFinite(cycle) && cycle > 0) {
                page.adoptCellCycle(cell, cycle);
            }
        });
        const lockedCells = (item.cellLocked || []) as unknown[];
        if (Array.isArray(lockedCells)) {
            lockedCells.forEach((value, cell) => {
                page.setCellLock?.(value === true, cell, { silent: true });
            });
        }
        page.restoreLinkState?.({
            linked: typeof item.linked === 'boolean' ? item.linked : undefined,
            linkDims: item.linkDims,
        });
        // ★ 现在每格合约 / 周期都正确了 → 同步给后端，由后端推各格自己的 K 线 ✓
        (page as unknown as { syncLayoutToBackend?: () => void })
            .syncLayoutToBackend?.();
        // ★ 从已保存布局恢复的页面：保持绑定布局 + 页面名显示布局名称 ✓
        const layoutKey = String(item.layoutKey || '');
        const layoutName = String(item.layoutName || '');
        if (layoutKey || layoutName) {
            (page as unknown as {
                setBoundLayout?: (key: string, name?: string) => void;
            }).setBoundLayout?.(layoutKey || layoutName, layoutName || layoutKey);
            this._setLayoutTabName(pageId, layoutName || layoutKey);
        }
        const indicators = (item.indicators || []) as Array<
            Array<Record<string, unknown>>>;
        const add = (cell: number, rows: Array<Record<string, unknown>>) => {
            const seen = new Set<string>();
            for (const row of rows) {
                const item = this._indicatorRestoreRow(row);
                if (!item.key || seen.has(item.identity)) continue;
                seen.add(item.identity);
                this.send('add_indicator', {
                    symbol: cells[cell] || symbol,
                    key: item.key,
                    params: item.params,
                    cell, page: pageId,
                });
            }
        };
        this._whenPageReady(page, () => {
            if (chartType) {
                (page as unknown as {
                    setChartType?: (kind: string) => void;
                }).setChartType?.(chartType);
            }
            this._restoreCompareWorkspace(item, cells, pageId, false);
            indicators.forEach((rows, cell) => add(cell, rows || []));
            const researchLayers = (item.researchLayers || []) as Array<
                Record<string, unknown>>;
            for (const layer of researchLayers) {
                const snapshotId = String(
                    layer?.snapshotId || layer?.snapshot_id || '');
                if (!snapshotId) continue;
                const cell = Math.max(0, Number(layer?.cell) || 0);
                this.send('research_layer', {
                    action: 'apply', snapshot_id: snapshotId,
                    symbol: cells[cell] || symbol, cell, page: pageId,
                });
            }
            const strategy = (item.strategy || {}) as Record<string, unknown>;
            if (strategy.path) {
                this.send('editor_add_indicator', {
                    path: String(strategy.path),
                    symbol: String(cells[0] || symbol),
                    cell: 0, page: pageId,
                    ...(strategy.name
                        ? {strategy: String(strategy.name)} : {}),
                });
            }
        });
    }

    private _restoreLocalWorkspace(item: Record<string, unknown>,
                                   forceNew = false): void {
        if (!localChartConstructor()) {
            this._whenLocalChartReady(
                () => this._restoreLocalWorkspace(item, forceNew),
                () => { this._createLocalChart(''); });
            return;
        }
        const cells = (item.cells || []) as string[];
        const first = cells.find((name) => !!name) || '';
        const id = forceNew ? this._createLocalChart(first)
            : this.openLocalChart(first);
        if (!id) return;
        const page = this.pages.get(id);
        if (!(page instanceof LocalChartPage)) {
            try {
                this.send('client_log', {
                    text: `[工作区] 本地图表打不开：${first || '(空)'}`,
                    level: 'warning',
                });
            } catch { /* ignore */ }
            return;
        }
        const layout = item.layout as never;
        const chartType = String(item.chartType || '');
        if (layout) page.setLayoutSpec(layout);
        if (Array.isArray(item.cellSettings)) {
            (page as unknown as {
                restoreCellSettings?: (value: unknown, custom?: unknown) => void;
            }).restoreCellSettings?.(item.cellSettings, item.cellCustom);
        } else {
            (page as unknown as {restoreChartView?: (view: unknown) => void})
                .restoreChartView?.(item.view);
            (page as unknown as {restoreChartExtra?: (value: unknown) => void})
                .restoreChartExtra?.(item.extra);
        }
        (page as unknown as {restoreMarkers?: (value: unknown) => void})
            .restoreMarkers?.(item.markers);
        const toolbox = (item.toolbox || {}) as {local?: boolean};
        if (typeof toolbox.local === 'boolean') {
            page.setToolBox(toolbox.local);
        }
        cells.forEach((name, cell) => {
            if (name) this.send('local_load', {name, cell, page: id});
        });
        const localLocked = (item.cellLocked || []) as unknown[];
        if (Array.isArray(localLocked)) {
            localLocked.forEach((value, cell) => {
                page.setCellLock?.(value === true, cell, { silent: true });
            });
        }
        page.restoreLinkState?.({
            linked: typeof item.linked === 'boolean' ? item.linked : undefined,
            linkDims: item.linkDims,
        });
        const layoutKey = String(item.layoutKey || '');
        const layoutName = String(item.layoutName || '');
        if (layoutKey || layoutName) {
            (page as unknown as {
                setBoundLayout?: (key: string, name?: string) => void;
            }).setBoundLayout?.(layoutKey || layoutName, layoutName || layoutKey);
            this._setLayoutTabName(id, layoutName || layoutKey);
        }
        const indicators = (item.indicators || []) as Array<
            Array<Record<string, unknown>>>;
        this._whenPageReady(page, () => {
            if (chartType) {
                (page as unknown as {
                    setChartType?: (kind: string) => void;
                }).setChartType?.(chartType);
            }
            this._restoreCompareWorkspace(item, cells, id, true);
            indicators.forEach((rows, cell) => {
                const seen = new Set<string>();
                for (const row of rows) {
                    const item = this._indicatorRestoreRow(row);
                    if (!item.key || seen.has(item.identity)) continue;
                    seen.add(item.identity);
                    this.send('local_add_indicator', {
                        symbol: cells[cell] || first,
                        key: item.key,
                        params: item.params,
                        cell, page: id, local: true,
                    });
                }
            });
            const researchLayers = (item.researchLayers || []) as Array<
                Record<string, unknown>>;
            for (const layer of researchLayers) {
                const snapshotId = String(
                    layer?.snapshotId || layer?.snapshot_id || '');
                if (!snapshotId) continue;
                const cell = Math.max(0, Number(layer?.cell) || 0);
                this.send('research_layer', {
                    action: 'apply', snapshot_id: snapshotId,
                    symbol: cells[cell] || first, cell, page: id,
                    local: true,
                });
            }
            const strategy = (item.strategy || {}) as Record<string, unknown>;
            if (strategy.path) {
                this.send('editor_add_indicator', {
                    path: String(strategy.path),
                    symbol: first, cell: 0, page: id, local: true,
                    ...(strategy.name
                        ? {strategy: String(strategy.name)} : {}),
                });
            }
        });
    }

    private _routeInitial(): void {
        if (this.initialRouted) return;
        this.initialRouted = true;
        // ★ 首页只在「命令行带账号登录」时自动出现（用户要求 ✓）
        if (this.autoHome) {
            this.openHome();
            return;
        }
        this.home?.setMarkets(this.markets);
        if (this.markets.futures || this.markets.stocks) {
            this.openQuote();
            return;
        }
        this._dropHome();
        this.pendingLocalAutoLoad = true;
        this.openLocalChart();
    }

    /** 打开行情报价（懒加载 QuotePage + 按需拉数；首页启动时不请求全市场 ✓） */
    openQuote(): void {
        const first = !this.quoteRequested;
        this.quoteRequested = true;
        if (first) this.quoteFirstOpenAt = Date.now();
        if (this.quotePage) {
            this.activate(QUOTE_TAB_ID);
            // ★ 关闭后重新打开 / 全局搜索进入：chips 也要重发（否则类型 /
            //   交易所按钮全空 ✗）
            this.send('quote_chips', {});
            this._flushQuoteActions();
            return;
        }
        if (this.quoteOpenPromise) return;
        const promise = this._ensureQuoteTab().then(() => {
            if (this.quoteOpenPromise === promise) this.quoteOpenPromise = null;
            this.activate(QUOTE_TAB_ID);
            this.send('quote_chips', {});
            if (first) {
                const queued = this.quoteQueue;
                this.quoteQueue = [];
                for (const patch of queued) this.applyPatch(patch);
                this.send('reload_contracts', {});
            }
            this._flushQuoteActions();
        }).catch(() => {
            if (this.quoteOpenPromise === promise) this.quoteOpenPromise = null;
            this.quoteRequested = false;
            this.toast('error', '行情报价模块加载失败，请重试');
        });
        this.quoteOpenPromise = promise;
    }

    /** 懒加载 QuotePage 并按需建 tab（首次打开可能异步） ✓ */
    private _ensureQuoteTab(): Promise<void> {
        if (this.quotePage) {
            if (!this.tabs.has(QUOTE_TAB_ID)) {
                this._addTab({
                    id: QUOTE_TAB_ID, label: '行情报价', kind: 'quote',
                });
            }
            return Promise.resolve();
        }
        return loadQuotePageBundle().then((bundle) => {
            if (this.quotePage) return;
            this._createQuotePage(bundle);
            if (!this.tabs.has(QUOTE_TAB_ID)) {
                this._addTab({
                    id: QUOTE_TAB_ID, label: '行情报价', kind: 'quote',
                });
            }
        });
    }

    /** 报价页懒加载完成前先把操作排队，建好后按顺序执行 ✓ */
    public withQuotePage(action: (page: QuotePageInstance) => void): void {
        if (this.quotePage) {
            action(this.quotePage);
            return;
        }
        this.pendingQuoteActions.push(action);
        this.openQuote();
    }

    private _flushQuoteActions(): void {
        const actions = this.pendingQuoteActions;
        this.pendingQuoteActions = [];
        const page = this.quotePage;
        if (!page) return;
        for (const action of actions) {
            try { action(page); } catch { /* ignore */ }
        }
    }

    /** 报价页还没打开：先攒补丁（只留 screen 状态，rows 打开后会重拉）✓ */
    private _queueQuote(patch: Record<string, any>): void {
        if (this.quoteQueue.length >= 120) return;
        this.quoteQueue.push(patch);
    }

    // ------------------------------------------------------------- tabs
    /** 布局名称 → 页面页签显示（保存布局 / 打开布局 / 布局恢复）✓ */
    private _setLayoutTabName(id: string, name: string): void {
        const label = String(name || '').trim();
        if (!id || !label) return;
        const tab = this.tabs.get(id);
        if (!tab) return;
        tab.baseLabel = label;
        tab.label = label;
        const node = this.tabLabels.get(id);
        if (node) node.textContent = label;
    }

    /** 页签标签后缀 = 当前页面的策略名（`本地图表1 · test` ✓） */
    private _syncTabStrategy(id: string, name: string): void {
        const tab = this.tabs.get(id);
        if (!tab) return;
        const base = tab.baseLabel || tab.label.split(' · ')[0];
        const next = name ? `${base} · ${name}` : base;
        if (next === tab.label) return;
        tab.label = next;
        tab.baseLabel = base;
        const label = this.tabLabels.get(id);
        if (label) label.textContent = next;
    }

    /** 图表页变成前台时补一次「标的专属事件」（页面早开、数据后到 ✓） */
    private _ensureCalendarForPage(id: string): void {
        const page = this.pages.get(id);
        if (!(page instanceof ChartPage) && !(page instanceof LocalChartPage)) {
            return;
        }
        const target = page as unknown as {
            calendarMarkerCount?: number;
            refreshSymbolEvents?: () => void;
        };
        if (Number(target.calendarMarkerCount || 0) > 0) return;
        const now = Date.now();
        if (now - this._calendarAskedAt < 60000) return;
        this._calendarAskedAt = now;
        target.refreshSymbolEvents?.();
    }

    private _addTab(tab: TabItem): void {
        tab.baseLabel = tab.baseLabel || tab.label;
        this.tabs.set(tab.id, tab);
        const button = document.createElement('button');
        button.className = 'desk-tab';
        button.dataset.id = tab.id;
        const label = document.createElement('span');
        label.textContent = tab.label;
        button.appendChild(label);
        if (tab.kind !== 'home') {
            const close = document.createElement('span');
            close.className = 'desk-tab-close';
            close.textContent = '×';
            close.addEventListener('click', (event) => {
                event.stopPropagation();
                this.closeTab(tab.id);
            });
            button.appendChild(close);
        }
        button.addEventListener('click', () => this.activate(tab.id));
        // ★ 页签右键菜单：关闭 / 关闭其它 / 复制 / **查看原始码（只读）** ✓
        button.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            this._showTabMenu(tab.id, button);
        });
        if (tab.kind === 'home') this.homeStrip.appendChild(button);
        else this.tabStrip.appendChild(button);
        this._scrollTabIntoView(button);
        this.buttons.set(tab.id, button);
        this.tabLabels.set(tab.id, label);
        this.workspacePage?.refresh();          // 图表工作台列表跟着刷新 ✓
    }

    /** 页签标签上的 ★（收藏状态；只有指标 / 策略图表页会用到 ✓） */
    private _setTabStar(id: string, on: boolean): void {
        const label = this.tabLabels.get(id);
        const tab = this.tabs.get(id);
        if (!label || !tab) return;
        const base = (tab.baseLabel || tab.label).replace(/\s*★$/, '');
        tab.baseLabel = base;
        tab.label = on ? `${base} ★` : base;
        label.textContent = tab.label;
    }

    /** 把某个页签横向滚进可见区（新开 / 切换时用 ✓） */
    private _scrollTabIntoView(button?: HTMLElement | null): void {
        const bar = this.tabStrip;
        const target = button || this.buttons.get(this.activeId);
        if (!target || target.parentElement !== bar) return;
        const barRect = bar.getBoundingClientRect();
        const tabRect = target.getBoundingClientRect();
        if (!barRect.width) return;
        if (tabRect.left < barRect.left) {
            bar.scrollLeft -= barRect.left - tabRect.left + 8;
        } else if (tabRect.right > barRect.right) {
            bar.scrollLeft += tabRect.right - barRect.right + 8;
        }
    }

    /** 页签右键菜单（「指标和策略」的图表页多一项「查看原始码」✓） */
    private _showTabMenu(id: string, anchor: HTMLElement): void {
        const tab = this.tabs.get(id);
        if (!tab) return;
        const items: Array<{
            label: string; run: () => void; separator?: boolean;
        }> = [];
        // 指标图表页（`tv:xxx#nnn`）→ 只读原始码 ✓
        if (id.startsWith('tv:')) {
            // ★ 页签 id 里的是 **slug**（用户文件的绝对路径被洗成 `C__..._py`）
            //   → 拿它查源码 / 加到图表都找不到（`tutorials/strategies` 打开
            //   原始码是空的 ✗ 用户实测）。这里读页面里保存的**原始 key** ✓
            const openPage = this.pages.get(id) as unknown as {
                options?: { tvKey?: string } };
            const key = String(openPage?.options?.tvKey
                || `tv:${id.replace(/^tv:/, '').split('#')[0]}`);
            items.push({
                label: '查看原始码（只读）',
                run: () => this.send('tv_source', { page: id, key }),
            });
            items.push({
                label: '在图表上使用（当前图表）',
                separator: true,
                run: () => this._tvApplyToChart(key),
            });
        }
        if (tab.kind === 'chart' || tab.kind === 'local') {
            items.push({
                label: '保存布局…', separator: items.length > 0,
                run: () => {
                    this.activate(id);
                    const page = this.pages.get(id) as unknown as {
                        openSaveLayout?: () => void;
                    } | null;
                    page?.openSaveLayout?.();
                },
            });
            items.push({
                label: '保存当前布局',
                run: () => {
                    this.activate(id);
                    const page = this.pages.get(id) as unknown as {
                        saveBoundLayout?: () => void;
                    } | null;
                    page?.saveBoundLayout?.();
                },
            });
        }
        items.push({
            label: '关闭页签', separator: id.startsWith('tv:'),
            run: () => this.closeTab(id),
        });
        items.push({
            label: '关闭其它页签',
            run: () => {
                for (const other of [...this.tabs.keys()]) {
                    if (other !== id && other !== HOME_TAB_ID) {
                        this.closeTab(other);
                    }
                }
            },
        });
        showMenuBelow(anchor, items as never);
    }

    /** 打开「运行日志」页（独立 tab；历史日志一起带过来 ✓） */
    openLog(): LogPage {
        const id = LOG_TAB_ID;
        if (!this.logPage) {
            this._withAux((bundle) => {
                if (!this.logPage) {
                    const LogPage = bundle.LogPage;
                    const page = new LogPage({
                        theme: this._themeArg(),
                        items: this.logBuffer.slice(),
                        onCommand: (cmd, payload) =>
                            this.send(cmd, payload || {}),
                    });
                    this.logPage = page;
                    this.pages.set(id, page);
                    this._addTab({ id, label: '运行日志', kind: 'log' });
                    this.stack.appendChild(page.element);
                }
                this.logPage?.setTheme(this.theme);
                this.activate(id);
            });
            return this.logPage as unknown as LogPage;
        }
        this.logPage.setTheme(this.theme);
        this.activate(id);
        return this.logPage;
    }

    /** 图表工作台：当前打开的图表列表 + 新建入口 ✓ */
    openWorkspace(): WorkspacePage {
        if (!this.tabs.has(WORKSPACE_TAB_ID)) {
            this._withAux((bundle) => {
                if (!this.tabs.has(WORKSPACE_TAB_ID)) {
                    const WorkspacePage = bundle.WorkspacePage;
                    const page = new WorkspacePage({
                        theme: this._themeArg(),
                        getTabs: () => [...this.tabs.values()].map((tab) => ({
                            id: tab.id, label: tab.label, kind: tab.kind,
                        })),
                        getDirty: () => this.workspaceDirty(),
                        getRevision: () => this._workspaceRevision,
                        onSave: () => {
                            this.saveWorkspace();
                            this.workspacePage?.refresh();
                            this.toast('success',
                                `工作区已保存（v${this._workspaceRevision}）`);
                        },
                        onCopy: () => { this.copyWorkspace(); },
                        onRevert: () => { this.revertWorkspace(); },
                        onActivate: (id) => this.activate(id),
                        onNewQuote: () => this.openQuote(),
                        onNewLocal: () => this.newLocalChart(),
                    });
                    this.workspacePage = page;
                    this.pages.set(WORKSPACE_TAB_ID, page as never);
                    this.stack.appendChild(page.element);
                    this._addTab({ id: WORKSPACE_TAB_ID, label: '图表工作台',
                                   kind: 'workspace' });
                }
                this.activate(WORKSPACE_TAB_ID);
            });
            return this.workspacePage as unknown as WorkspacePage;
        }
        this.activate(WORKSPACE_TAB_ID);
        return this.workspacePage as WorkspacePage;
    }

    /** 回放实验室：选一个本地图表页打开 / 直接进入回放 ✓ */
    openReplayLab(): ReplayLabPage {
        if (!this.tabs.has(REPLAY_LAB_TAB_ID)) {
            this._withAux((bundle) => {
                if (!this.tabs.has(REPLAY_LAB_TAB_ID)) {
                    const ReplayLabPage = bundle.ReplayLabPage;
                    const page = new ReplayLabPage({
                        theme: this._themeArg(),
                        // ★ 本地图表可多开 → 按钮弹菜单列出「本地图表1 / 2 / 3…」
                        getLocals: () => [...this.tabs.values()]
                            .filter((tab) => tab.kind === 'local')
                            .map((tab) => ({ id: tab.id, label: tab.label,
                                             kind: tab.kind })),
                        onOpenLocal: (id) => this.activate(id),
                        onStartReplay: (id) => this._startReplayOf(id),
                        // 一个本地图表都没建过 → 新建一个并转过去 ✓
                        onNewLocal: () => { this.newLocalChart(); },
                    });
                    this.replayLabPage = page;
                    this.pages.set(REPLAY_LAB_TAB_ID, page as never);
                    this.stack.appendChild(page.element);
                    this._addTab({ id: REPLAY_LAB_TAB_ID, label: '回放实验室',
                                   kind: 'replay-lab' });
                }
                this.activate(REPLAY_LAB_TAB_ID);
            });
            return this.replayLabPage as unknown as ReplayLabPage;
        }
        this.activate(REPLAY_LAB_TAB_ID);
        return this.replayLabPage as ReplayLabPage;
    }

    /** 打开指定的本地图表页并进入回放 ✓ */
    private _startReplayOf(id: string): void {
        const page = this.pages.get(id);
        if (!(page instanceof LocalChartPage)) return;
        this.activate(id);
        window.setTimeout(() => {
            (page as unknown as { toggleReplay?: () => void })
                ?.toggleReplay?.();
        }, 450);
    }

    /** 预警中心：全局预警列表 / 删除 / 清空 ✓ */
    /**
     * 「指标和策略」页（仿 TradingView 的 Indicators & Strategies ✓）
     *
     * 入口：首页左侧「工作区」、顶栏「＋」菜单、命令面板 ✓
     */
    /**
     * 打开 PI 助手：**没有独立页面** —— 打开当前图表页的编辑器，
     * 并切到左栏「PI 会话」（用户 2026-11-08 要求 ✓）
     */
    /** 所有带编辑器面板的页面（图表 / 本地图表 / **PI 独立界面** ✓） */
    private _editorPanels(): EditorPanelLike[] {
        const rows: EditorPanelLike[] = [];
        for (const page of this.pages.values()) {
            const panel = (page as { editorPanel?: unknown }).editorPanel;
            if (panel) rows.push(panel as EditorPanelLike);
        }
        return rows;
    }

    /** 所有收 PI 补丁的目标（编辑器 / PI 页 / 图表右侧栏 PI 会话页）✓ */
    private _piTargets(): EditorPanelLike[] {
        const rows = this._editorPanels().filter((panel) => {
            const probe = panel.piCapable;
            return typeof probe !== 'function' || probe.call(panel) !== false;
        });
        for (const page of this.pages.values()) {
            const target = (page as unknown as {
                chartPiTarget?: () => EditorPanelLike | null;
            }).chartPiTarget?.();
            if (target) rows.push(target);
        }
        return rows;
    }

    /**
     * AI 悬浮窗：**先出现 PI 小球**（双击小球才开对话窗口 ✓ 用户 2026-11-08）
     *
     * 小球可以拖到界面任意位置（不再吸附边界）；关掉对话窗口又会变回小球。
     */
    openPiFloat(): PiFloat {
        this.onboarding?.completeStep('ai');
        if (!this.piFloat) {
            this.piFloat = new PiFloat({
                theme: this._themeArg(),
                // ★ 用户自选的小球背景色（设置 → 个性化 → PI 操控 desk ✓）
                ballColor: String(this.settingsValues.pi_float_color || ''),
                onCommand: (cmd, payload) => this.send(cmd, payload),
                onToast: (level, text) => this.toast(level, text),
                onOpenSession: (id) => {
                    const page = this.openPiWorkspace();
                    page.editorPanel.openPiSession(String(id));
                },
                onModels: () => {
                    const page = this.openPiWorkspace();
                    (page.editorPanel as unknown as {
                        _openPiModels?: () => void;
                    })._openPiModels?.();
                },
                onClose: () => { /* 保持实例，下次直接复用 ✓ */ },
                // ★ 右键「关闭悬浮窗」= 彻底退出：销毁实例 + 关掉独立小窗 ✓
                onQuit: () => {
                    this.piFloat?.destroy();
                    this.piFloat = null;
                    this.send('pi_float_close', {});
                    this.toast('info', '已关闭 AI 悬浮窗（菜单 / F1 可再打开）');
                },
            });
            document.body.appendChild(this.piFloat.element);
            document.body.appendChild(this.piFloat.icon);
        }
        this.piFloat.setTheme(this._themeArg());
        // ★ 快捷入口 = 出现小球（不是直接弹对话窗口 ✓）
        if (!this.piFloat.visible) this.piFloat.show();
        else this.piFloat.showBall();
        return this.piFloat;
    }

    /** 资讯中心「让 AI 分析这条」：打开悬浮球 → PI 窗 → 发送 ✓ */
    private analyzeInfoWithPi(text: string, title = ''): void {
        const value = String(text || '').trim();
        if (!value) return;
        const float = this.openPiFloat();     // 没打开 → 自动创建悬浮球
        float.ask(value);                     // 内部会打开 PI 对话窗并发送
        this.toast('info', title
            ? `已发送到 PI 悬浮窗：${title}`
            : '已发送到 PI 悬浮窗，正在分析…');
    }

    /** 图表右键「AI 分析行情」：组装提示词 → 打开 PI 悬浮窗发送 ✓ */
    private analyzeChartWithPi(request: ChartAiRequest): void {
        void loadDeskExtrasBundle().then((bundle) => {
            try {
                const prompt = bundle.buildChartAiPrompt(request);
                const float = this.openPiFloat();
                float.ask(prompt);
                this.toast('info', '已发送到 PI 悬浮窗，正在分析当前图表…');
            } catch (error) {
                this.toast('warning', `AI 分析准备失败：${String(error)}`);
            }
        }).catch(() => {
            this.toast('warning', 'AI 分析模块加载失败');
        });
    }

    /** PI 独立界面：编辑器 + 对话（不需要本地图表 / 实时图表 ✓） */
    openPiWorkspace(): PiPage {
        this.onboarding?.completeStep('ai');
        if (!this.tabs.has(PI_TAB_ID)) {
            const page = new PiPage({
                theme: this._themeArg(),
                version: this.version,
                // ⚠ 不能覆盖 `payload.id`：PI 的命令里 `id` = **会话 id**
                //   （以前被改成 `pi:app` → 删除 / 历史 / 发送全打错会话 ✗）
                onCommand: (cmd: string, payload?: unknown) =>
                    this.send(cmd, payload),
                onToast: (level: string, text: string) => this.toast(level,
                                                                    text),
                lsp: () => this.lspInfo || undefined,
                formatOnSave: this.settingsValues
                    .editor_format_on_save === true,
                keymap: String(
                    (this.settingsValues as { editor_keymap?: string })
                        .editor_keymap || 'default'),
                editorOptions: editorOptionsFromSettings(
                    this.settingsValues as Record<string, unknown>),
                // ★ pi（命令行）自己的版本，不是 minibt 版本 ✓
                piVersion: String(this._piVersion || ''),
                rootHint: String(
                    (this.settingsValues as { pi_root?: string })
                        .pi_root || ''),
            });
            this.pages.set(PI_TAB_ID, page as never);
            this.stack.appendChild(page.element);
            this._addTab({ id: PI_TAB_ID, label: 'PI 助手', kind: 'pi' });
            // ★ 用户 2026-11：PI 页是**用到才建**的 → 建的时候必须把当前
            //   设置喂进去，否则 `applyPiLayout` 永远不跑：
            //   「上次的会话 / 输入框比例 / 草稿」全都恢复不了 ✗
            const stored = (this.settingsValues || {}) as Record<
                string, unknown>;
            if (Object.keys(stored).length) page.setSettings(stored);
        }
        this.activate(PI_TAB_ID);
        const page = this.pages.get(PI_TAB_ID) as unknown as PiPage;
        page?.show();
        return page;
    }

    /**
     * 右侧栏「PI 助手打开」：打开 PI 助手页并切到默认会话 ✓
     * 带 path 时（只读预览头部按钮）在 PI 助手里打开该文件并跳行 ✓
     */
    private openPiAssistantDefault(path = '', line = 0): void {
        const page = this.openPiWorkspace();
        if (path) {
            page?.editorPanel?.openFileAt?.(
                String(path), Math.max(0, Number(line) || 0));
        } else {
            page?.editorPanel?.openPiDefaultSession?.();
        }
    }

    /**
     * 兼容旧入口：图表编辑器现在只做文件编辑，不再承载 PI 会话；
     * 需要 PI 交互请用右侧栏 PI 会话页 / PI 助手 / 悬浮球 ✓
     */
    openChartEditorForPi(): void {
        const page = this._activeChartPage() || this._activeLocalPage();
        if (!page) {
            this.toast('warning', '先打开一个实时图表 / 本地图表，再打开编辑器');
            return;
        }
        page.openEditor();
    }


    /** 「指标和策略」用的**默认本地数据**（可空 → `test`）✓ */
    private tvDatasetName(): string {
        try {
            const value = window.localStorage.getItem(TV_DATASET_KEY) || '';
            if (String(value).trim()) return String(value).trim();
        } catch { /* ignore */ }
        return 'test';
    }

    /** 选了新的默认本地数据 → 记住 + 刷新按钮 + 提示 ✓ */
    private setTvDataset(name: string): void {
        const value = String(name || '').trim();
        if (!value) return;
        try {
            window.localStorage.setItem(TV_DATASET_KEY, value);
        } catch { /* ignore */ }
        this.tvPage?.setDataset(value);
        this.toast('success', `默认本地数据 → ${value}`);
    }

    openTvPage(): TvPage {
        const page = this._openBundlePage<TvBundle, TvPage>(
            TV_TAB_ID, '指标和策略', 'tv', '',
            'desk-tv.js', 'DeskTvBundle',
            (bundle) => {
                const TvPage = bundle.TvPage;
                const created = new TvPage({
                    id: TV_TAB_ID,
                    theme: this._themeArg(),
                    onCommand: (cmd: string,
                                payload?: Record<string, unknown>) =>
                        this.send(cmd, {
                            ...(payload || {}), id: TV_TAB_ID,
                        }),
                    onToast: (level: string, text: string) =>
                        this.toast(level, text),
                    onApply: (key: string,
                              position?: {x: number; y: number}) =>
                        this._tvApplyToChart(key, {}, position),
                    charts: () => this._chartTargets().map((target) => ({
                        id: target.id,
                        label: `${target.label}`
                            + (getAppLanguage() === 'en'
                                ? (target.kind === 'local'
                                    ? ' (Local Chart)' : ' (Realtime Chart)')
                                : (target.kind === 'local'
                                    ? '（本地图表）' : '（实时图表）')),
                    })),
                    onApplyToChart: (key: string, targetId: string) =>
                        this._tvApplyToPage(key, {}, targetId),
                    onOpen: (key, name, kind) => this.openTvIndicator(
                        key, name, kind),
                    // ★ 用户 2026-12-26：筛选行「🔍 数据集」→ 选默认用哪个本地数据 ✓
                    dataset: this.tvDatasetName(),
                    onPickDataset: (name: string) => this.setTvDataset(name),
                });
                // ★ 记住「光标停在哪个卡片上」（下次打开定位到它 ✓ 用户 2026-11-18）
                created.onFocusCallback = (key: string) => {
                    try {
                        window.localStorage.setItem('desk.tvPage.focus', key);
                    } catch { /* ignore */ }
                };
                // ★ `local_data` 可能早于「指标和策略」页到达 → 创建时补喂
                //   缓存，否则第一次点「🔍 数据集」是空白（用户 2026-12-26 ✗）
                const cachedLocal = this.localDataCache;
                if (cachedLocal) {
                    created.setLocalItems(cachedLocal.items, cachedLocal.tdx);
                }
                return created as TvPage;
            },
            (created) => { this.tvPage = created; },
            (created) => {
                // ★ 上次停留的卡片 → 打开时定位 + 高亮（没有则用滚动位置 ✓）
                try {
                    const key = window.localStorage.getItem(
                        'desk.tvPage.focus') || '';
                    if (key) created.setFocusKey(key);
                } catch { /* ignore */ }
                this.send('tv_list', {
                    id: TV_TAB_ID, theme: themeMode(this.theme),
                });
            },
        );
        return page as unknown as TvPage;
    }

    /**
     * 「指标和策略」点卡片 → **新开一个页签**（多开互不影响 ✓ 用户需求 3）
     *
     * 页面就是**本地图表的图表组件**（preset `tv`：工具栏只留商品搜索框 /
     * 周期（禁用）/ 图表类型，左侧画线导航栏默认显示 ✓ 需求 5）；
     * 加载 `test` 数据后自动把该指标加进去（失败会回滚 + 弹窗 ✓）。
     */
    openTvIndicator(key: string, name = '', kind = 'indicator'): void {
        if (!key) return;
        if (!localChartConstructor()) {
            this._whenLocalChartReady(
                () => this.openTvIndicator(key, name, kind));
            return;
        }
        // ★ 记住刚打开的卡片：从指标 / 策略图表切回列表时，列表会把它
        //   **完整滚进可视区**（最后一行也不会只露半张卡 ✓）
        try {
            window.localStorage.setItem('desk.tvPage.focus', key);
        } catch { /* ignore */ }
        this.tvPage?.setFocusKey(key);
        // ★ 已经打开过同一个指标 / 策略 → 直接跳过去（不重复开 ✓）
        for (const [openId, openPage] of this.pages) {
            const target = openPage as unknown as {
                options?: { tvKey?: string } };
            if (target?.options?.tvKey === key) {
                this.activate(openId);
                return;
            }
        }
        // ★ 用户自己的指标 / 策略：`file:<绝对路径>`（打开原文件，不加头 ✓）
        const isFile = key.startsWith('file:');
        const label = name || (isFile
            ? (key.slice('file:'.length).split(/[\\/]/).pop() || '指标')
            : key.replace(/^tv:/, ''));
        // ★ 页签 id 唯一 → 同一个指标也能开多个页（互不影响 ✓）
        const slug = isFile
            ? key.slice('file:'.length).replace(/[^\w.-]+/g, '_')
            : key.replace(/^tv:/, '');
        const id = `tv:${slug}#${Date.now().toString(36)}`;
        // ★ 用「指标和策略」页选的**默认本地数据**（用户 2026-12-26）✓
        const dataset = this.tvDatasetName();
        let pageRef: LocalChartPage | null = null;
        const page = this._newLocalChartPage({
            symbol: dataset,
            pageId: id,
            name: label,
            preset: 'tv',
            // ★ 「截图」按钮 → 覆盖「指标和策略」里这张卡片的封面 ✓
            tvKey: key,
            // ★ 编辑器要的 LSP（以前**只给**本地图表页传了 → 指标 / 策略页的
            //   编辑器永远显示「LSP 未启用」、补全 / 悬停全哑 ✗ 用户 2026-11-22）
            lsp: () => this.lspInfo || undefined,
            // 连了股票 / 期货 → 商品搜索框走在线搜索（否则照旧搜本地数据 ✓）
            online: () => !!(this.markets.futures || this.markets.stocks),
            onTicketAll: (visible, cells) =>
                this._rememberTicket(visible, cells, id),
            ticketVisibleOf: () => this.ticketsOn,
            theme: this._themeArg(),
            cycle: 60,
            onCycleChange: () => undefined,      // 周期由数据决定（禁用 ✓）
            onChartTypeChange: (kind) => pageRef?.setChartType(kind),
            onCommand: (cmd, payload) => {
                const body = (payload || {}) as Record<string, unknown>;
                const cell = Number(body.cell ?? pageRef?.activeCellIndex ?? 0);
                const cellSymbol = pageRef?.symbolForCell(cell) || dataset;
                this.send(cmd === 'add_indicator' ? 'local_add_indicator'
                    : (cmd === 'remove_indicator' ? 'local_remove_indicator'
                        : cmd), {
                    ...body,
                    symbol: body.symbol || cellSymbol,
                    cell,
                    local: true,
                    page: id,
                });
            },
            onAddIndicator: (item, params) => this.send(
                'local_add_indicator', {
                    symbol: pageRef?.symbolForCell(0) || dataset,
                    key: item, params: params || {}, cell: 0,
                    local: true, page: id,
                }),
            onToast: (level, text) => this.toast(level, text),
            onOpenLogin: (kind) => this.openLogin(kind as LoginKind),
            onStrategy: (path, mode) => this.openStrategyLab(path, mode),
            onAiAnalyze: (request) => this.analyzeChartWithPi(request),
            onOpenPiAssistant: (path, line) => this.openPiAssistantDefault(path, line),
            onOpenPiFloat: () => this.openPiFloat(),
        });
        pageRef = page;
        page.element.style.display = 'none';
        this.stack.appendChild(page.element);
        this.pages.set(id, page);
        // ★ 标签上写清楚是**指标**还是**策略** ✓
        const tag = kind === 'strategy' ? '策略' : '指标';
        this._addTab({ id, label: `${tag} · ${label}`, kind: 'local' });
        this.activate(id);
        // ★ 底部「交易 / 编辑器」面板直接展开（用户要求 ✓）
        page.openEditor();
        // ★ 本地数据列表：商品搜索框和本地图表一样（内置 + 用户文件夹 ✓）
        this.send('local_list', {});
        // ★ 收藏状态（顶栏 ★ / 工具栏 ⭐ 初始值 ✓）
        this.send('tv_star', { key, query: true });
        // 先加载数据（K 线），再把指标加进去（后端按 page 路由 ✓）
        this.send('local_load', { name: dataset, cell: 0, page: id });
        if (isFile) {
            // 用户文件：把分类副本开在编辑器里 ✓
            this.send('tv_script', { page: id, path: key.slice('file:'.length) });
            // ★ 用户的指标 / 策略都**自动加载到图表**（和 TradingView 卡片一致 ✓）
            //   策略走 `editor_add_indicator`：只画线 / 信号，不建 runner、不下单 ✓
            this.send('editor_add_indicator', {
                path: key.slice('file:'.length), symbol: dataset,
                cell: 0, local: true, page: id,
                // 策略：**预览模式**（不逐根回放 → 秒开；线 / 信号照样有 ✓）
                preview: kind === 'strategy',
            });
        } else {
            this.send('local_add_indicator', {
                symbol: dataset, key, params: {}, cell: 0,
                local: true, page: id,
            });
            // ★ 把指标源码落成一个**持久化**的 .py（个人指标目录）并在编辑器里打开；
            //   文件已存在就直接加载，不再覆盖（用户要求 ✓）
            this.send('tv_script', { page: id, key });
        }
    }

    /**
     * 「指标和策略」→「在图表上使用」：加到**当前**图表 ✓
     *
     * 本地图表优先（`local_add_indicator`，带 CSV 名 + 格 + 页），
     * 其次实时图表（`add_indicator`）；都没有就提示先开图。
     * 一律走后端既有路径 → 算不出来会回滚 + 弹窗（不会假成功 ✓）
     */
    private _tvApplyToChart(key: string,
                            params: Record<string, unknown> = {},
                            position?: { x: number; y: number }): void {
        if (!key) return;
        // ★ 列出**当前打开的所有**图表（本地 + 实时），让用户选加到哪个 ✓
        const targets = this._chartTargets();
        if (!targets.length) {
            this.toast('warning',
                '先打开一个图表（本地图表 / 实时图表），再点「在图表上使用」');
            return;
        }
        const apply = (targetId: string) => {
            this._tvApplyToPage(key, params, targetId);
        };
        if (targets.length === 1) {
            apply(targets[0].id);
            return;
        }
        // 多个图表 → 弹菜单选（当前激活页放最前面并标注 ✓）
        targets.sort((a, b) => (a.id === this.activeId ? -1
            : (b.id === this.activeId ? 1 : a.order - b.order)));
        const items = targets.map((target) => ({
            label: `${target.label}`
                + (getAppLanguage() === 'en'
                    ? (target.kind === 'local'
                        ? ' (Local Chart)' : ' (Realtime Chart)')
                    : (target.kind === 'local'
                        ? '（本地图表）' : '（实时图表）')),
            run: () => apply(target.id),
        }));
        if (position && Number.isFinite(position.x)) {
            showMenu(position.x, position.y, items as never);
            return;
        }
        const anchor = document.querySelector(
            '.desk-tv-card-use, .desk-tv-grid') as HTMLElement | null;
        if (anchor) {
            showMenuBelow(anchor, items as never);
            return;
        }
        // 没找到锚点（少见）→ 直接加到最后打开的那个图表
        apply(targets[0].id);
    }

    /** 当前打开的**本地图表 / 实时图表**（「在图表上使用」用 ✓）
     *
     * 排除「指标和策略」卡片打开的图表页（它们带 `tvKey` ✓）
     */
    private _chartTargets(): Array<{
        id: string; label: string; kind: 'local' | 'chart'; order: number;
    }> {
        const targets: Array<{
            id: string; label: string; kind: 'local' | 'chart';
            order: number;
        }> = [];
        let order = 0;
        for (const [id, page] of this.pages) {
            order += 1;
            const isTvChart = !!((page as unknown as {
                options?: { tvKey?: string } }).options?.tvKey);
            if (isTvChart) continue;
            if (page instanceof LocalChartPage) {
                const tab = this.tabs.get(id);
                const symbol = page.symbolForCell(page.activeCellIndex);
                targets.push({
                    id, kind: 'local', order,
                    label: `${tab?.label || id}${symbol ? ` · ${symbol}` : ''}`,
                });
            } else if (page instanceof ChartPage) {
                const tab = this.tabs.get(id);
                targets.push({
                    id, kind: 'chart', order,
                    label: `${tab?.label || id}`
                        + (page.symbol ? ` · ${page.symbol}` : ''),
                });
            }
        }
        return targets;
    }

    /** 把指标 / 策略加到**指定页签**的图表里 ✓ */
    private _tvApplyToPage(key: string,
                           params: Record<string, unknown>,
                           targetId: string): void {
        const isFile = key.startsWith('file:');
        const name = isFile
            ? (key.slice('file:'.length).split(/[\\/]/).pop() || '指标')
            : key.replace(/^tv:/, '');
        const page = this.pages.get(targetId) as unknown as {
            activeCellIndex?: number;
            symbolForCell?: (cell: number) => string;
            symbol?: string;
            pageId?: string;
        } | undefined;
        if (!page) return;
        // ★ 用户选了要加载的图表 → **直接跳到那张图表**（用户要求 ✓）：
        //   以前只是把指标推过去，页面还停在「指标和策略」上，
        //   看起来像“点了没反应”（得自己切页签才看得到 ✗）
        this.activate(targetId);
        // ★ 用 instanceof 区分本地图表 / 实时图表：ChartPage 也有
        //   `symbolForCell` / `pageId`，之前被误判成本地图表 → 把
        //   `US.AAPL` 这类实时合约当成 CSV 名推给本地页，指标被安全网丢掉 ✗
        if (page instanceof LocalChartPage) {
            const cell = Number(page.activeCellIndex || 0);
            const symbol = page.symbolForCell(cell) || '';
            if (isFile) {
                this.send('editor_add_indicator', {
                    path: key.slice('file:'.length), symbol, cell,
                    local: true, page: page.pageId,
                });
            } else {
                this.send('local_add_indicator', {
                    symbol, key, params, cell, local: true,
                    page: page.pageId,
                });
            }
            this.toast('success', `已加到本地图表：${name}`);
            return;
        }
        this.send('add_indicator', {
            symbol: page.symbol || '', key, params,
            cell: Number(page.activeCellIndex || 0),
        });
        this.toast('success', `已加到图表：${name}`);
    }

    openAlertCenter(): AlertCenterPage {
        if (!this.tabs.has(ALERT_CENTER_TAB_ID)) {
            this._withAux((bundle) => {
                if (!this.tabs.has(ALERT_CENTER_TAB_ID)) {
                    const AlertCenterPage = bundle.AlertCenterPage;
                    const page = new AlertCenterPage({
                        theme: this._themeArg(),
                        onRefresh: () => this.send('alerts', {}),
                        onDrop: (id) => this.send('drop_alert', { id }),
                        onDropMany: (ids) => this.send('drop_alert', { ids }),
                        onUpdate: (id, payload) => this.send('add_alert', {
                            id, ...payload,
                        }),
                        onBatchUpdate: (ids, edit) => this.send('alert_state', {
                            action: 'batch_edit', ids, edit,
                        }),
                        onUndoBatch: () => this.send('alert_state', {
                            action: 'batch_undo',
                        }),
                        onRedoBatch: () => this.send('alert_state', {
                            action: 'batch_redo',
                        }),
                        onClear: () => this.send('clear_alerts', {}),
                        onOpen: (symbol) => this.openChart(symbol),
                        onExportCsv: (filename, text) => {
                            this.send('export_csv', { name: filename, text });
                        },
                        onToast: (level, text) =>
                            this.toast(level as never, text),
                    });
                    this.alertCenter = page;
                    this.pages.set(ALERT_CENTER_TAB_ID, page as never);
                    this.stack.appendChild(page.element);
                    this._addTab({ id: ALERT_CENTER_TAB_ID, label: '预警中心',
                                   kind: 'alerts' });
                }
                this.activate(ALERT_CENTER_TAB_ID);
                this.send('alerts', {});
            });
            return this.alertCenter as unknown as AlertCenterPage;
        }
        this.activate(ALERT_CENTER_TAB_ID);
        this.send('alerts', {});
        return this.alertCenter as AlertCenterPage;
    }

    // -------------------------------------------------- 扩展功能页
    private _suitePage<T extends { element: HTMLDivElement }>(
            id: string, label: string, kind: TabItem['kind'],
            make: () => T, command: string): T {
        if (!this.tabs.has(id)) {
            const page = make();
            this.pages.set(id, page as never);
            this.stack.appendChild(page.element);
            this._addTab({ id, label, kind });
        }
        this.activate(id);
        this.send(command, {});
        return this.pages.get(id) as unknown as T;
    }

    /** 第 7 项：大页面按需懒加载（已加载后同步建页；首次打开插 <script>） */
    private _openBundlePage<B, P extends { element: HTMLDivElement }>(
            id: string, label: string, kind: TabItem['kind'],
            command: string, file: string, globalName: string,
            make: (bundle: B) => P,
            assign: (page: P) => void,
            after?: (page: P) => void,
            preload?: () => Promise<unknown>): P | null {
        if (this.tabs.has(id)) {
            const existing = (this.pages.get(id) as unknown as P) || null;
            if (existing) {
                this.activate(id);
                if (command) this.send(command, {});
                after?.(existing);
            }
            return existing;
        }
        const attach = (bundle: B): P => {
            const page = make(bundle);
            assign(page);
            this.pages.set(id, page as never);
            this.stack.appendChild(page.element);
            this._addTab({ id, label, kind });
            this.activate(id);
            if (command) this.send(command, {});
            after?.(page);
            return page;
        };
        const cached = cachedPageBundle<B>(globalName);
        if (cached) return attach(cached);
        if (this._lazyPageLoading.has(id)) return null;
        this._lazyPageLoading.add(id);
        // ★ 可选前置依赖（如英文词典 chunk）：先等它（失败不阻断）再加载页面 ✓
        const ready = preload
            ? Promise.resolve(preload()).catch(() => undefined)
            : Promise.resolve();
        ready.then(() => loadPageBundle<B>(id, file, globalName)).then((bundle) => {
            this._lazyPageLoading.delete(id);
            if (this.pages.has(id)) return;
            attach(bundle);
        }).catch((error) => {
            this._lazyPageLoading.delete(id);
            this.toast('error', `${label}加载失败：${String(error)}`);
        });
        return null;
    }

    /** 交易工作台：订单票 / 条件单 / 风控 / 对账 / 审计 ✓ */
    openWorkbench(): WorkbenchPage {
        const page = this._openBundlePage<SuiteBundle, WorkbenchPage>(
            WORKBENCH_TAB_ID, '交易工作台', 'workbench', 'workbench',
            'desk-suite.js', 'DeskSuiteBundle',
            (bundle) => {
                const WorkbenchPage = bundle.WorkbenchPage;
                return new WorkbenchPage({
                    theme: this._themeArg(),
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                }) as WorkbenchPage;
            },
            (created) => { this.workbenchPage = created; },
            () => ensurePhase7EnDict(),
        );
        return page as unknown as WorkbenchPage;
    }

    /** 策略研究：walk-forward / 批量 / 网格 / 实验库 ✓ */
    openResearch(): ResearchPage {
        const page = this._openBundlePage<SuiteBundle, ResearchPage>(
            RESEARCH_TAB_ID, '策略研究', 'research', 'research',
            'desk-suite.js', 'DeskSuiteBundle',
            (bundle) => {
                const ResearchPage = bundle.ResearchPage;
                return new ResearchPage({
                    theme: this._themeArg(),
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                }) as ResearchPage;
            },
            (created) => { this.researchPage = created; },
            () => ensurePhase7EnDict(),
        );
        return page as unknown as ResearchPage;
    }

    /**
     * 策略实验室：因子 / 过拟合 / 参数扫描 / 流水线 / 台账（minibt.lab ✓）
     *
     * ⚠ 懒加载：`lab-page.ts` 1.1 万行，单独打成 `desk-lab.js`，
     *   第一次点进来才下载（首屏 desk.js 少 ~1MB）✓
     */
    openLab(): LabPage | null {
        if (this.labPage && this.pages.has(LAB_TAB_ID)) {
            this.activate(LAB_TAB_ID);
            return this.labPage;
        }
        if (!this.labLoading) {
            this.labLoading = true;
            this.toast('info', '正在加载策略实验室…');
            loadLabBundle().then((bundle) => {
                this.labLoading = false;
                const page = this._suitePage(LAB_TAB_ID, '策略实验室', 'lab',
                    () => bundle.create({
                        theme: this._themeArg(),
                        onCommand: (cmd: string, payload?: unknown) =>
                            this.send(cmd, payload),
                        onOpenStrategy: (path: string, name?: string) =>
                            this.openStrategyInLocalChart(path, name),
                        onResearchLayer: (payload: {
                            runId?: string; snapshotId?: string;
                            symbol?: string; name?: string; cell?: number;
                        }) => this.openResearchLayer(payload),
                    }) as LabPage,
                    'lab');
                this.labPage = page;
            }).catch((error) => {
                this.labLoading = false;
                this.toast('error',
                    `策略实验室加载失败：${String(error)}`);
            });
        }
        return this.labPage;
    }

    /** 筛选器：报价字段条件筛选（S1，独立页面 ✓） */
    openScreener(seed: {market?: string; type?: string;
                        exchange?: string; symbols?: string[];
                        spec?: Record<string, any>;
                        autorun?: boolean} = {}): ScreenerPage {
        const page = this._openBundlePage<ScreenerBundle, ScreenerPage>(
            SCREENER_TAB_ID, '筛选器', 'screener', '',
            'desk-screener.js', 'DeskScreenerBundle',
            (bundle) => {
                const ScreenerPageCtor = bundle.ScreenerPage;
                return new ScreenerPageCtor({
                    theme: this._themeArg(),
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                    onOpenChart: (symbol, name) => {
                        if (symbol) this.openSymbolRouted(symbol, name || '');
                    },
                    onToast: (level, text) => this.toast(level as never, text),
                    onSendToHeatmap: (symbols, spec) =>
                        this.openQuoteHeatmapSymbols(symbols, spec),
                    initialFilter: seed,
                    initialSpec: seed.spec,
                    autorun: seed.autorun === true,
                }) as ScreenerPage;
            },
            (created) => {
                this.screenerPage = created;
                if (seed && (seed.market || seed.type || seed.exchange
                             || (seed.symbols && seed.symbols.length)
                             || seed.spec || seed.autorun)) {
                    created.applyQuoteFilter?.(seed);
                }
            },
        );
        return page as unknown as ScreenerPage;
    }

    /** 筛选结果回填热力图（打开报价页并切到「筛选结果」范围）✓ */
    openQuoteHeatmapSymbols(symbols: string[],
                            spec?: Record<string, unknown>): void {
        this.withQuotePage(() => {
            const page = this.quotePage as unknown as {
                setScreenerSymbols?: (items: string[],
                    spec?: Record<string, unknown>) => void;
            } | null;
            page?.setScreenerSymbols?.(symbols || [], spec);
            this.activate(QUOTE_TAB_ID);
        });
    }

    /** 用上次回填的筛选条件重新运行并更新热力图 ✓ */
    rerunScreener(spec: Record<string, unknown>): void {
        this.openScreener({spec, autorun: true});
    }

    /** 资讯中心：快讯 / 要闻 / 财经日历（AkShare，可选依赖 ✓） */
    openInfo(): InfoPage {
        const page = this._openBundlePage<InfoBundle, InfoPage>(
            INFO_TAB_ID, '资讯中心', 'info', 'info_news',
            'desk-info.js', 'DeskInfoBundle',
            (bundle) => {
                const InfoPage = bundle.InfoPage;
                return new InfoPage({
                    theme: this._themeArg(),
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                    onToast: (level, text) => this.toast(level as never, text),
                    // ★ 资讯右键「让 AI 分析这条」→ 打开 PI 悬浮球 + 悬浮窗并发送
                    onAnalyze: (text, title) => this.analyzeInfoWithPi(
                        text, title || ''),
                }) as InfoPage;
            },
            (created) => { this.infoPage = created; },
            undefined,
            () => ensurePhase8EnDict(),
        );
        return page as unknown as InfoPage;
    }

    /**
     * 标的资讯页：`symbols` 来自图表**每格**的合约（多布局可切换 ✓）
     *
     * 入口：图表右键「资讯 / 财务…」、命令面板「标的资讯」。
     */
    openSymbolInfo(symbols: string[], active = ''): SymbolInfoPage {
        // ★ 页签被关掉后 `pages` 里没有了，但字段还挂着旧对象 →
        //   以前再点「资讯 / 财务…」什么都不出现（用户 2026-11-08 ✗）
        if (this.symbolInfoPage && !this.pages.has(SYMBOL_INFO_TAB_ID)) {
            this.symbolInfoPage = null;
        }
        const existed = !!this.symbolInfoPage;
        if (!this.symbolInfoPage) {
            this._withAuxSymbol((bundle) => {
                const current = this.symbolInfoPage;
                if (current && this.pages.has(SYMBOL_INFO_TAB_ID)) {
                    current.setSymbols(symbols || [], active, true);
                    this.activate(SYMBOL_INFO_TAB_ID);
                    current.show();
                    return;
                }
                const SymbolInfoPage = bundle.SymbolInfoPage;
                const page = new SymbolInfoPage({
                    theme: this._themeArg(),
                    symbols,
                    active,
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                    onToast: (level, text) => this.toast(level as never, text),
                });
                this.symbolInfoPage = page;
                this.pages.set(SYMBOL_INFO_TAB_ID, page as never);
                this.stack.appendChild(page.element);
                this._addTab({ id: SYMBOL_INFO_TAB_ID, label: '标的资讯',
                               kind: 'symbol-info' });
                page.setSymbols(symbols || [], active, existed);
                this.activate(SYMBOL_INFO_TAB_ID);
                page.show();
            });
            return this.symbolInfoPage as unknown as SymbolInfoPage;
        }
        // ★ 页面已经开着 → **追加**标的（DCE.i2701 和股票可以同时留在 pill 栏）；
        //   只有关掉整个「标的资讯」页后才重新从空开始 ✓
        this.symbolInfoPage.setSymbols(symbols || [], active, existed);
        this.activate(SYMBOL_INFO_TAB_ID);
        this.symbolInfoPage.show();
        return this.symbolInfoPage;
    }

    /** 数据管理：Library / Sources / Get data（旧入口仍打开同一页 ✓） */
    openDataHub(section = ''): DataPage {
        const tab = String(section || '');
        const page = this._openBundlePage<SuiteBundle, DataPage>(
            DATAHUB_TAB_ID, '数据平台', 'datahub', 'datahub',
            'desk-suite.js', 'DeskSuiteBundle',
            (bundle) => {
                const DataPage = bundle.DataPage;
                return new DataPage({
                    theme: this._themeArg(),
                    initialTab: tab,
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                }) as DataPage;
            },
            (created) => { this.datahubPage = created; },
            (created) => {
                if (tab) created.setTab?.(tab);
            },
            () => ensurePhase7EnDict(),
        );
        return page as unknown as DataPage;
    }

    /** 运维：API Token / 定时任务 / 告警 / 策略版本 ✓ */
    openOps(): OpsPage {
        const page = this._openBundlePage<SuiteBundle, OpsPage>(
            OPS_TAB_ID, '平台 / 运维', 'ops', 'ops',
            'desk-suite.js', 'DeskSuiteBundle',
            (bundle) => {
                const OpsPage = bundle.OpsPage;
                return new OpsPage({
                    theme: this._themeArg(),
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                    onToast: (level, text) => this.toast(level, text),
                    onOpenModuleManager: () => this._openModuleManager(),
                }) as OpsPage;
            },
            (created) => { this.opsPage = created; },
            () => ensurePhase7EnDict(),
        );
        return page as unknown as OpsPage;
    }

    /** 定时任务：独立页（v1.3.7-88；原来在运维页里）✓ */
    openSchedule(): SchedulePage {
        const page = this._openBundlePage<SuiteBundle, SchedulePage>(
            SCHEDULE_TAB_ID, '定时任务', 'ops', 'ops_task_history',
            'desk-suite.js', 'DeskSuiteBundle',
            (bundle) => {
                const Ctor = bundle.SchedulePage;
                return new Ctor({
                    theme: this._themeArg(),
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                    onToast: (level, text) => this.toast(level, text),
                }) as SchedulePage;
            },
            (created) => { this.schedulePage = created; },
            () => ensurePhase7EnDict(),
        );
        return page as unknown as SchedulePage;
    }

    /** 告警中心：所有命中过的告警（时间轴 + 搜索 ✓ v1.3.7-97） */
    openAlertLog(): AlertLogPage {
        const page = this._openBundlePage<SuiteBundle, AlertLogPage>(
            ALERT_LOG_TAB_ID, '告警中心', 'ops', 'ops_alert_log',
            'desk-suite.js', 'DeskSuiteBundle',
            (bundle) => {
                const Ctor = bundle.AlertLogPage;
                return new Ctor({
                    theme: this._themeArg(),
                    onCommand: (cmd, payload) => this.send(cmd, payload),
                    onToast: (level, text) => this.toast(level, text),
                    // 一键复现：打开对应合约的实时图表 ✓
                    onOpen: (symbol) => {
                        if (!symbol) return;
                        this.openChart(symbol);
                    },
                }) as AlertLogPage;
            },
            (created) => { this.alertLogPage = created; },
            () => ensurePhase7EnDict(),
        );
        return page as unknown as AlertLogPage;
    }

    // -------------------------------------------------- 命令面板
    /** 命令面板无规则上下文时：打开报价页并聚焦搜索框引导选标的 ✓ */
    private _guideHeatmapRuleSelection(): void {
        this.withQuotePage((page) => {
            page.focusSearch();
            this.toast('info',
                '先选标的：在报价页选中一个标的（或启用规则筛选）后再执行规则操作');
        });
    }

    private _paletteCommands(): CommandItem[] {
        const heatRuleCtx = this.quotePage?.heatmapRuleContextSummary?.() || null;
        const heatRuleHint = heatRuleCtx
            ? `${heatRuleCtx.name} · 命中 ${heatRuleCtx.count} 个标的`
                + (heatRuleCtx.only ? '（当前已只看）' : '')
                + (heatRuleCtx.highlighted
                    ? ` · 已高亮 ${heatRuleCtx.highlighted}` : '')
            : '';
        const activeEditorPanel = () => {
            const page = (this.pages.get(this.activeId) || null) as
                | ChartPage | LocalChartPage | null;
            return page?.editorPanel || this._editorPanels()[0] || null;
        };
        const base: CommandItem[] = [
            { label: '编辑器：在 VS Code 中打开当前文件',
              hint: '定位到当前行列（Ctrl+Alt+O）',
              keywords: 'vscode external editor open 编辑器 外部 打开 定位',
              run: () => {
                  const panel = activeEditorPanel();
                  if (!panel) {
                      this.toast('warning', '先打开一个编辑器页签 / 文件');
                      return;
                  }
                  panel.openInExternal?.();
              } },
            { label: '编辑器：问题列表（诊断）',
              hint: 'Ctrl+Shift+M',
              keywords: 'problems diagnostics lint 问题 诊断 错误 警告',
              run: () => {
                  const panel = activeEditorPanel();
                  if (!panel) {
                      this.toast('warning', '先打开一个编辑器页签 / 文件');
                      return;
                  }
                  (panel as unknown as { showProblems?: () => void })
                      .showProblems?.();
              } },
            { label: '编辑器：快速修复（Quick Fix）',
              hint: 'Ctrl+.',
              keywords: 'quick fix code action ruff lsp 快速修复 修复 建议',
              run: () => {
                  const panel = activeEditorPanel();
                  if (!panel) {
                      this.toast('warning', '先打开一个编辑器页签 / 文件');
                      return;
                  }
                  panel.quickFix?.();
              } },
            { label: '首页', hint: 'Home', run: () => this.openHome() },
            { label: '行情报价', hint: '搜索合约 / 双击看盘',
              run: () => this.openQuote() },
            { label: '实时图表（空白看盘）', hint: '空格搜索合约',
              run: () => this.openBlankChart() },
            { label: '本地图表', hint: 'CSV / 回放',
              run: () => this.openLocalChart() },
            { label: '指标进程状态', hint: 'Worker',
              run: () => {
                  this.openSettings('worker');
                  this.send('worker_status', {});
              } },
            { label: '重启指标进程池', hint: 'Worker',
              run: () => this.send('worker_restart', { name: 'compute' }) },
            { label: '复制当前本地图表页', hint: '同布局 + 同数据，不带策略',
              run: () => this.duplicateLocalChart() },
            { label: '图表工作台', hint: '当前打开的图表',
              run: () => this.openWorkspace() },
            { label: '数据管理', hint: 'Library / Sources / Get data',
              keywords: 'data library sources coverage governance get data 数据管理 数据平台 数据源 覆盖 缺口 取数',
              prefetch: () => prefetchPageAssets('desk-suite.js'),
              run: () => this.openDataHub() },
            { label: '图表：跳转到日期…', hint: '定位到指定时间（Alt+G）',
              keywords: 'goto date time jump 跳转 日期 时间 导航',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.promptGotoTime?.();
              } },
            { label: '图表：跳转到区间…', hint: '定位到起止时间区间',
              keywords: 'goto range date start end 跳转 区间 范围 导航',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.promptGotoRange?.();
              } },
            { label: '图表：跳到最新', hint: '显示最新 K 线（Alt+L）',
              keywords: 'jump latest recent 最新 回到 实时 导航',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.jumpLatest?.();
              } },
            { label: '图表：重置视图', hint: '恢复默认缩放',
              keywords: 'reset view zoom 重置 视图 缩放 导航',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.resetView?.();
              } },
            { label: '图表：切换自动缩放', hint: '价格轴自动缩放开 / 关',
              keywords: 'autoscale price scale 自动缩放 坐标轴 导航',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.toggleAutoScale?.();
              } },
            { label: '图表：导出当前窗口 CSV', hint: 'K 线 + 指标列',
              keywords: 'export csv 导出 当前窗口 指标 数据',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.exportChartData?.('csv');
              } },
            { label: '图表：导出当前窗口 JSON', hint: 'K 线 + 指标列',
              keywords: 'export json 导出 当前窗口 指标 数据',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.exportChartData?.('json');
              } },
            { label: '图表：导出当前窗口 Parquet', hint: 'K 线 + 指标列',
              keywords: 'export parquet 导出 当前窗口 指标 数据',
              run: () => {
                  const page = this._activeLocalPage()
                      || this._activeChartPage();
                  (page as any)?.exportChartData?.('parquet');
              } },
            { label: '回放实验室', hint: '本地图表回放',
              run: () => this.openReplayLab() },
            { label: '指标和策略', hint: 'TradingView 指标库',
              keywords: 'tradingview tv indicators strategies',
              prefetch: () => prefetchPageAssets('desk-tv.js'),
              run: () => this.openTvPage() },
            { label: '标的资讯', hint: '当前合约 / 个股资料（多布局可切换）',
              keywords: 'symbol info contract inventory basis 合约 资料',
              prefetch: () => prefetchPageBundle('desk-aux-symbol.js'),
              run: () => this._openSymbolInfoFromChart() },
            { label: '资讯中心', hint: '快讯 / 要闻 / 财经日历',
              keywords: 'news info calendar macro 资讯 快讯 日历',
              prefetch: () => prefetchPageAssets('desk-info.js'),
              run: () => this.openInfo() },
            { label: '策略实验室', hint: '因子 / 过拟合 / 参数扫描 / 流水线',
              keywords: 'lab factor ic dsr pbo walkforward overfit scan '
                  + 'pipeline ledger 因子 过拟合 参数 扫描 流水线 台账',
              prefetch: () => prefetchPageAssets('desk-lab.js'),
              run: () => this.openLab() },
            { label: '筛选器', hint: '报价字段条件筛选 / 自选 / 导出',
              keywords: 'screener screen filter scanner 筛选 选股 条件',
              prefetch: () => prefetchPageAssets('desk-screener.js'),
              run: () => this.openScreener() },
            { label: '预警中心', hint: '全局价格预警',
              run: () => this.openAlertCenter() },
            { label: heatRuleCtx
                ? `热力图：只看规则（${heatRuleCtx.name} · ${heatRuleCtx.count}）`
                : '热力图：只看规则（先选标的）',
              hint: heatRuleHint || '先选标的：打开报价页并聚焦搜索框',
              keywords: 'heatmap rule filter only 热力图 规则 只看 筛选',
              run: () => {
                  if (!heatRuleCtx) {
                      this._guideHeatmapRuleSelection();
                      return;
                  }
                  this.withQuotePage((page) => {
                      page.toggleOnlyHeatmapRule();
                  });
              } },
            { label: heatRuleCtx
                ? `热力图：高亮同规则标的（${heatRuleCtx.count}）`
                : '热力图：高亮同规则标的（先选标的）',
              hint: heatRuleHint || '先选标的查看同规则标的',
              keywords: 'heatmap rule highlight 热力图 规则 高亮',
              run: () => {
                  if (!heatRuleCtx) {
                      this._guideHeatmapRuleSelection();
                      return;
                  }
                  this.withQuotePage((page) => {
                      page.toggleHighlightHeatmapRule();
                  });
              } },
            { label: '热力图：清除规则高亮',
              hint: heatRuleCtx?.highlighted
                ? `移除 ${heatRuleCtx.highlighted} 个同规则高亮`
                : '移除全部同规则高亮',
              keywords: 'heatmap highlight clear 热力图 清除 高亮',
              run: () => {
                  this.withQuotePage((page) => {
                      page.clearHeatmapRuleHighlightAll();
                  });
              } },
            /* 四个扩展页暂时不进命令面板（v1.3.7-94 再次关闭，同 ＋新建 ▾）✓
            { label: '交易工作台', hint: '订单票 / 风控 / 审计',
              keywords: 'order trade risk audit 工作台 订单 风控 审计',
              run: () => this.openWorkbench() },
            { label: '策略研究', hint: 'walk-forward / 实验库',
              keywords: 'research walk forward pareto 研究 实验',
              run: () => this.openResearch() },
            { label: '数据平台', hint: '质检 / 换月 / SQL',
              keywords: 'data parquet duckdb quality 数据 质检 换月',
              run: () => this.openDataHub() },
            { label: '平台 / 运维', hint: 'Token / 告警 / 版本',
              keywords: 'ops token notify version 运维 令牌 告警',
              run: () => this.openOps() },
            */
            { label: '定时任务', hint: '每 N 秒 / 每天 HH:MM / 前置任务',
              keywords: 'schedule cron timer task 定时 任务 调度 定时器',
              prefetch: () => prefetchPageAssets('desk-suite.js'),
              run: () => this.openSchedule() },
            { label: '告警中心', hint: '历史告警 / 时间轴 / 搜索',
              keywords: 'alert log history 告警 记录 历史 通知',
              prefetch: () => prefetchPageAssets('desk-suite.js'),
              run: () => this.openAlertLog() },
            { label: '运行日志', hint: '后端日志',
              prefetch: () => prefetchPageAssets('desk-aux.js'),
              run: () => this.openLog() },
            { label: '设置', hint: '本地文件 / 图表 / 个性化',
              prefetch: () => prefetchPageAssets('desk-settings.js'),
              run: () => this.openSettings() },
            { label: '期货登录', hint: '天勤（模拟 / 实盘）',
              prefetch: () => prefetchPageAssets('desk-overlays.js'),
              run: () => this.openLogin('futures') },
            { label: '股票连接', hint: '富途 OpenD',
              prefetch: () => prefetchPageAssets('desk-overlays.js'),
              run: () => this.openLogin('stocks') },
            { label: '加密行情', hint: '币安 / 欧易 / Bybit（只看盘）',
              keywords: 'crypto binance btc okx bybit 加密 币安 欧易 比特币',
              prefetch: () => prefetchPageAssets('desk-overlays.js'),
              run: () => this.openLogin('crypto') },
            { label: '期货柜台（CTP）', hint: 'SimNow / 期货公司 · 只读行情',
              keywords: 'ctp simnow 期货 柜台 前置 行情',
              prefetch: () => prefetchPageAssets('desk-overlays.js'),
              run: () => this.openLogin('ctp') },
            { label: '股票柜台（XTP）', hint: '中泰 XTP · 只做交易',
              keywords: 'xtp 中泰 股票 柜台 交易 openctp',
              prefetch: () => prefetchPageAssets('desk-overlays.js'),
              run: () => this.openLogin('xtp') },
            /* 工作台入口关了 → 这两条也先关（v1.3.7-94）✓
            { label: '工作台：对账', hint: '本地流水 vs 券商',
              keywords: 'reconcile 对账',
              run: () => { this.openWorkbench();
                  this.send('workbench_reconcile', {}); } },
            { label: '工作台：导出审计 CSV', hint: '交易审计日志',
              keywords: 'audit csv export 审计 导出',
              run: () => { this.openWorkbench();
                  this.send('workbench_export', { table: 'audit' }); } },
            */
        ];
        const extra: CommandItem[] = [];
        for (const panel of this.modulePanels) {
            const label = String(panel?.label || panel?.id || '');
            if (!label) continue;
            extra.push({
                label: `模块面板：${label}`,
                hint: String(panel?.module || 'module'),
                keywords: `module 模块 panel 面板 ${String(panel?.module || '')} ${String(panel?.id || '')}`,
                run: () => this._openModulePanelTab(panel),
            });
        }
        for (const item of this.moduleCommands) {
            const label = String(item?.label || item?.id || '');
            if (!label) continue;
            extra.push({
                label,
                hint: String(item?.hint || item?.module || '模块命令'),
                keywords: `module 模块 command 命令 ${String(item?.module || '')} ${String(item?.id || '')}`,
                run: () => this._runModuleCommand(item),
            });
        }
        extra.push({
            label: '模块管理',
            hint: '个人包面板 / 命令 / 热重载',
            keywords: 'module 模块 管理 面板 命令 热重载 reload',
            run: () => this._openModuleManager(),
        });
        return [...base, ...extra];
    }

    /** 「指标计算」条：**短任务一律不显示**（用户 2026-12-23）
     *
     * 实时图表加指标时右下角一直闪「指标计算（1）/ 完整指标库 · 0/1 · 开始计算」
     * —— 这种计算通常几百毫秒就完，弹出来又立刻消失 = 一直闪现，影响看盘 ✗
     * → 等 `INDICATOR_JOB_SHOW_DELAY` 才画：算得快就一次都不出现 ✓
     */
    private _applyIndicatorJobs(patch: Record<string, any>): void {
        const jobs = Array.isArray(patch.jobs) ? patch.jobs : [];
        const now = Date.now() / 1000;
        // ★ 用户 2026-12-23：实时图表里**每次加指标**都会算一遍「完整指标库」
        //   （几百毫秒就完）→ 右下角一直闪「指标计算（1）/ 完整指标库 · 0/1 ·
        //   开始计算」✗ → 这类任务**默认不显示**，只有真卡住（> 4 秒）才弹出来
        //   （那时候才需要「取消」✓）；其它慢任务照旧（延迟 1.2 秒再显示）
        const active = jobs.filter((job) => {
            const status = String(job?.status || '');
            if (status !== 'queued' && status !== 'running') return false;
            const kind = String(job?.kind || '');
            const owner = String(job?.owner || '');
            if (kind === 'catalog' && owner.startsWith('chart:')) {
                const started = Number(job?.started || job?.created || 0)
                    || 0;
                return started > 0
                    && now - started >= INDICATOR_JOB_QUIET_LONG / 1000;
            }
            return true;
        });
        const recentError = jobs.find((job) => {
            const status = String(job?.status || '');
            const finished = Number(job?.finished || 0);
            return status === 'error' && finished > 0
                && now - finished < 15;
        });
        if (!active.length && !recentError) {
            this._hideIndicatorJobs();
            return;
        }
        this.indicatorJobsPending = { active, recentError };
        // 已经显示着了 → 就地更新（不再等，也不重建 DOM，避免闪 ✓）
        if (this.indicatorJobsBar && this.indicatorJobsBar.isConnected) {
            this._renderIndicatorJobs(active, recentError);
            return;
        }
        if (this.indicatorJobsTimer !== undefined) return;
        this.indicatorJobsTimer = window.setTimeout(() => {
            this.indicatorJobsTimer = undefined;
            const pending = this.indicatorJobsPending;
            if (!pending) return;
            this._renderIndicatorJobs(pending.active, pending.recentError);
        }, INDICATOR_JOB_SHOW_DELAY);
    }

    /** 立刻收起「指标计算」条 / 取消待显示的计时器 ✓ */
    private _hideIndicatorJobs(): void {
        if (this.indicatorJobsTimer !== undefined) {
            window.clearTimeout(this.indicatorJobsTimer);
            this.indicatorJobsTimer = undefined;
        }
        this.indicatorJobsPending = null;
        this.indicatorJobsBar?.remove();
        this.indicatorJobsBar = null;
    }

    /** 真的画「指标计算 N」条（只有慢任务才会走到这里 ✓） */
    private _renderIndicatorJobs(active: Array<Record<string, any>>,
                                recentError: any): void {
        let bar = this.indicatorJobsBar;
        if (!bar || !bar.isConnected) {
            bar = document.createElement('div');
            bar.className = 'desk-indicator-jobs';
            document.body.appendChild(bar);
            this.indicatorJobsBar = bar;
        }
        while (bar.firstChild) bar.removeChild(bar.firstChild);
        const head = document.createElement('div');
        head.className = 'desk-indicator-jobs-head';
        head.textContent = `指标计算（${active.length}）`;
        bar.appendChild(head);
        for (const job of [...active, ...(recentError ? [recentError] : [])]) {
            const row = document.createElement('div');
            row.className = 'desk-indicator-job'
                + (String(job?.status || '') === 'error' ? ' error' : '');
            const label = document.createElement('span');
            label.className = 'desk-indicator-job-label';
            const status = String(job?.status || '');
            const total = Number(job?.progress_total || 0);
            const current = Number(job?.progress_current || 0);
            let text = String(job?.label || job?.kind || '指标计算');
            if (status === 'queued') {
                text += ` · 排队 #${Number(job?.queue_position || 1)}`;
            } else if (status === 'running') {
                if (total > 0) text += ` · ${current}/${total}`;
            } else if (status === 'error') {
                text += ` · 失败：${String(job?.error || '')}`;
            }
            if (job?.progress_label) text += ` · ${String(job.progress_label)}`;
            label.textContent = text;
            row.appendChild(label);
            if (status === 'queued' || status === 'running') {
                const cancel = document.createElement('button');
                cancel.type = 'button';
                cancel.className = 'desk-indicator-job-cancel';
                cancel.textContent = '取消';
                cancel.addEventListener('click', () => {
                    this.send('indicator_job', {
                        action: 'cancel', id: String(job?.id || ''),
                    });
                });
                row.appendChild(cancel);
            }
            bar.appendChild(row);
        }
        if (active.length > 1) {
            const cancelAll = document.createElement('button');
            cancelAll.type = 'button';
            cancelAll.className = 'desk-indicator-job-cancel-all';
            cancelAll.textContent = '全部取消';
            cancelAll.addEventListener('click', () => {
                this.send('indicator_job', { action: 'cancel_all' });
            });
            bar.appendChild(cancelAll);
        }
    }

    /** D6：应用后端推送的声明式模块面板 / 命令 ✓ */
    private _applyModuleSdk(patch: Record<string, any>): void {
        this.modulePanels = Array.isArray(patch.panels)
            ? patch.panels.slice() : [];
        this.moduleCommands = Array.isArray(patch.commands)
            ? patch.commands.slice() : [];
        this.moduleAll = Array.isArray(patch.all_modules)
            ? patch.all_modules.slice()
            : (Array.isArray(patch.modules) ? patch.modules.slice() : []);
        if (this.modulePanels.length) {
            prefetchPageBundle('desk-module-panel.js');
        }
        // 热重载：已打开的模块标签页同步刷新规格 ✓
        for (const [key, page] of this.modulePanelPages) {
            const match = this.modulePanels.find((entry) =>
                this._modulePanelKey(entry) === key);
            if (match) {
                try { page.setSpec(match as ModulePanelSpec); }
                catch { /* ignore */ }
                if (this.modulePendingResults.delete(key)) {
                    page.showResult('已收到模块更新 / 刷新 ✓', 'success');
                }
            } else if (this.modulePendingResults.delete(key)) {
                page.showResult('模块面板已停用或移除', 'warning');
            }
        }
        if (this.moduleManagerOverlay) this._renderModuleManager();
    }

    private _modulePanelKey(panel: Record<string, any>): string {
        return `module:${String(panel?.module || '')}:${String(panel?.id || '')}`;
    }

    private _runModuleCommand(item: Record<string, any>): void {
        const action = String(item?.action || 'notify').toLowerCase();
        if (action === 'open_panel') {
            const panelId = String(item?.panel || '');
            const moduleName = String(item?.module || '');
            const panel = this.modulePanels.find((entry) =>
                String(entry?.id || '') === panelId
                && (!moduleName || String(entry?.module || '') === moduleName),
            ) || this.modulePanels.find((entry) =>
                String(entry?.id || '') === panelId);
            if (!panel) {
                this.toast('warning', `模块面板不存在：${panelId}`);
                return;
            }
            this._openModulePanelTab(panel);
            return;
        }
        if (item?.requires_confirm) {
            const label = String(item?.command || item?.message
                || item?.label || action);
            const message = appT('模块命令「{label}」不在安全白名单，确定执行？', { label });
            void uiConfirm(message, { danger: true }).then((ok) => {
                if (!ok) return;
                const next = { ...(item || {}) };
                delete next.requires_confirm;
                this._runModuleCommand(next);
            });
            return;
        }
        const moduleName = String(item?.module || '');
        const sourcePanel = String(item?.source_panel || '');
        const pageKey = sourcePanel
            ? `module:${moduleName}:${sourcePanel}` : '';
        if (action === 'command') {
            const command = String(item?.command || '');
            if (!command) {
                this.toast('warning', '模块命令缺少 command');
                return;
            }
            const payload = item?.payload;
            this.send(command,
                payload && typeof payload === 'object' ? payload : {});
            if (pageKey) {
                this.modulePendingResults.add(pageKey);
                const page = this.modulePanelPages.get(pageKey);
                if (item?.from_form) {
                    page?.showResult(`已提交：${command}，等待响应…`, 'info');
                    this.toast('info', `已提交模块命令：${command}`);
                }
            } else if (item?.from_form) {
                this.toast('info', `已提交模块命令：${command}`);
            }
            return;
        }
        if (action === 'notify') {
            const level = String(item?.level || 'info');
            const message = String(item?.message || '');
            this.toast(level, message);
            if (pageKey && item?.from_form) {
                this.modulePanelPages.get(pageKey)?.showResult(message, level);
            }
            return;
        }
        this.toast(String(item?.level || 'info'), String(item?.message || ''));
    }

    private _openModulePanel(panelId: string,
                             direct?: Record<string, any>): void {
        const panel = direct || this.modulePanels.find((entry) =>
            String(entry?.id || '') === panelId);
        if (!panel) {
            this.toast('warning', `模块面板不存在：${panelId}`);
            return;
        }
        const cached = cachedPageBundle<ModulePanelBundle>(
            'DeskModulePanelBundle');
        if (cached) {
            this._openModulePanelOverlay(cached, panel);
            return;
        }
        void loadModulePanelBundle()
            .then((bundle) => this._openModulePanelOverlay(bundle, panel))
            .catch(() => this.toast('warning', '模块面板组件加载失败'));
    }

    private _openModulePanelOverlay(bundle: ModulePanelBundle,
                                    panel: Record<string, any>): void {
        try { this.moduleOverlay?.remove(); } catch { /* ignore */ }
        const overlay = document.createElement('div');
        overlay.className = 'desk-modal-overlay desk-module-overlay';
        const box = document.createElement('div');
        box.className = 'desk-modal desk-module-panel';
        const head = document.createElement('div');
        head.className = 'desk-modal-title';
        const title = String(panel.title || panel.label || panel.id || '模块面板');
        const moduleName = String(panel.module || '');
        head.textContent = moduleName ? `${title} · ${moduleName}` : title;
        const body = bundle.buildModulePanelBody(
            panel as ModulePanelSpec, (action) => {
                this._runModuleCommand({ ...action,
                    module: String(panel.module || '') });
            });
        const foot = document.createElement('div');
        foot.className = 'desk-modal-foot';
        const tabButton = document.createElement('button');
        tabButton.type = 'button';
        tabButton.className = 'desk-book-btn plain desk-module-newtab';
        tabButton.textContent = '在新标签页打开';
        tabButton.addEventListener('click', () => {
            overlay.remove();
            if (this.moduleOverlay === overlay) this.moduleOverlay = null;
            this._openModulePanelTab(panel);
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-book-btn flat desk-module-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => {
            overlay.remove();
            if (this.moduleOverlay === overlay) this.moduleOverlay = null;
        });
        foot.appendChild(tabButton);
        foot.appendChild(close);
        box.append(head, body, foot);
        overlay.appendChild(box);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) {
                overlay.remove();
                if (this.moduleOverlay === overlay) this.moduleOverlay = null;
            }
        });
        document.body.appendChild(overlay);
        this.moduleOverlay = overlay;
    }

    /** D6：把模块面板注册为独立页签（而不是只有模态框）✓ */
    private _openModulePanelTab(panelOrId: Record<string, any> | string,
                                direct?: Record<string, any>): ModulePanelPage | null {
        let panel = direct;
        if (typeof panelOrId === 'string') {
            panel = panel || this.modulePanels.find((entry) =>
                String(entry?.id || '') === panelOrId);
        } else if (!panel) {
            panel = panelOrId;
        }
        if (!panel) {
            this.toast('warning', '模块面板不存在');
            return null;
        }
        const key = this._modulePanelKey(panel);
        const existing = this.modulePanelPages.get(key);
        if (existing) {
            existing.setSpec(panel as ModulePanelSpec);
            this.activate(key);
            return existing;
        }
        const cached = cachedPageBundle<ModulePanelBundle>(
            'DeskModulePanelBundle');
        if (cached) return this._openModulePanelTabWith(cached, panel, key);
        void loadModulePanelBundle().then((bundle) => {
            this._openModulePanelTabWith(bundle,
                panel as Record<string, any>, key);
        }).catch(() => this.toast('warning', '模块面板组件加载失败'));
        return null;
    }

    private _openModulePanelTabWith(bundle: ModulePanelBundle,
            panel: Record<string, any>, key: string): ModulePanelPage {
        let page = this.modulePanelPages.get(key);
        if (!page) {
            page = new bundle.ModulePanelPage({
                theme: this._themeArg(),
                panel: panel as ModulePanelSpec,
                onAction: (action: ModuleActionSpec) => this._runModuleCommand({
                    ...action,
                    module: action.module || String(panel?.module || ''),
                }),
            });
            this.modulePanelPages.set(key, page);
            this.pages.set(key, page as never);
            this.stack.appendChild(page.element);
            const label = `模块：${String(panel.label || panel.title
                || panel.id || '面板')}`;
            this._addTab({ id: key, label, kind: 'module' });
            page.hide();
        } else {
            page.setSpec(panel as ModulePanelSpec);
        }
        this.activate(key);
        return page;
    }

    /** D6：模块管理（全部已安装模块 / 启停 / 热重载）✓ */
    private _openModuleManager(): void {
        try { this.moduleManagerOverlay?.remove(); } catch { /* ignore */ }
        const overlay = document.createElement('div');
        overlay.className = 'desk-modal-overlay desk-module-manager-overlay';
        const box = document.createElement('div');
        box.className = 'desk-modal desk-module-manager';
        const head = document.createElement('div');
        head.className = 'desk-modal-title';
        head.textContent = '模块管理（个人包声明式模块）';
        const body = document.createElement('div');
        body.className = 'desk-module-manager-body';
        this.moduleManagerBody = body;
        const foot = document.createElement('div');
        foot.className = 'desk-modal-foot';
        const refresh = document.createElement('button');
        refresh.type = 'button';
        refresh.className = 'desk-book-btn plain desk-module-manager-refresh';
        refresh.textContent = '刷新 / 重载';
        refresh.addEventListener('click', () => {
            this.send('personal_package', { action: 'list' });
            this.toast('info', '已请求刷新模块列表');
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-book-btn flat desk-module-manager-close';
        close.textContent = '关闭';
        close.addEventListener('click', () => {
            overlay.remove();
            if (this.moduleManagerOverlay === overlay) {
                this.moduleManagerOverlay = null;
                this.moduleManagerBody = null;
            }
        });
        foot.appendChild(refresh);
        foot.appendChild(close);
        box.appendChild(head);
        box.appendChild(body);
        box.appendChild(foot);
        overlay.appendChild(box);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) {
                overlay.remove();
                this.moduleManagerOverlay = null;
                this.moduleManagerBody = null;
            }
        });
        document.body.appendChild(overlay);
        this.moduleManagerOverlay = overlay;
        this._renderModuleManager();
    }

    private _renderModuleManager(): void {
        const body = this.moduleManagerBody;
        if (!body) return;
        while (body.firstChild) body.removeChild(body.firstChild);
        const modules: Array<Record<string, any>> = this.moduleAll.length
            ? this.moduleAll
            : this.modulePanels.map((panel) => ({
                name: panel.module, enabled: true,
                panels: [panel], commands: [],
            }));
        if (!modules.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-side-empty';
            empty.textContent = '还没有声明式模块：在个人包 manifest.ui 里声明 panels / commands 后安装或重载';
            body.appendChild(empty);
            return;
        }
        for (const module of modules) {
            const row = document.createElement('div');
            row.className = 'desk-module-manager-row'
                + (module?.enabled ? ' on' : ' off');
            const info = document.createElement('div');
            info.className = 'desk-module-manager-info';
            const name = document.createElement('div');
            name.className = 'desk-module-manager-name';
            name.textContent = `${String(module?.name || '')}`
                + ` · ${String(module?.version || '0.0.0')}`
                + (module?.enabled ? ' · 已启用' : ' · 已停用');
            const sub = document.createElement('div');
            sub.className = 'desk-module-manager-sub';
            const panelList = Array.isArray(module?.panels)
                ? module.panels as Array<Record<string, any>> : [];
            const commandList = Array.isArray(module?.commands)
                ? module.commands as Array<Record<string, any>> : [];
            sub.textContent = `面板 ${panelList.length} · 命令 ${commandList.length}`
                + (panelList.length ? ' · ' + panelList.map(
                    (item) => String(item?.label || item?.id || '')).join(' / ') : '');
            info.appendChild(name);
            info.appendChild(sub);
            const meta = document.createElement('div');
            meta.className = 'desk-module-manager-sub desk-module-manager-meta';
            const permissions = Array.isArray(module?.permissions)
                ? module.permissions as string[] : [];
            const sideEffects = Array.isArray(module?.sideEffects)
                ? module.sideEffects as string[] : [];
            const hash = String(module?.sha256 || '');
            meta.textContent = [
                `来源 ${String(module?.path || module?.source || '—')}`,
                `Hash ${hash ? hash.slice(0, 12) : '—'}`,
                `权限 ${permissions.length ? permissions.join(',') : '默认'}`,
                `副作用 ${sideEffects.length ? sideEffects.join(',') : '无'}`,
            ].join(' · ');
            info.appendChild(meta);
            if (module?.load_error) {
                const err = document.createElement('div');
                err.className = 'desk-module-manager-error';
                err.textContent = `加载错误：${String(module.load_error)}`;
                info.appendChild(err);
            }
            if (panelList.length) {
                const openRow = document.createElement('div');
                openRow.className = 'desk-module-manager-panels';
                for (const panel of panelList) {
                    const open = document.createElement('button');
                    open.type = 'button';
                    open.className = 'desk-book-btn plain desk-module-manager-open';
                    open.textContent = `打开 ${String(panel?.label || panel?.id || '')}`;
                    open.addEventListener('click', () => {
                        this._openModulePanelTab({
                            ...panel, module: String(module?.name || ''),
                        });
                    });
                    openRow.appendChild(open);
                }
                info.appendChild(openRow);
            }
            const actions = document.createElement('div');
            actions.className = 'desk-module-manager-actions';
            const toggle = document.createElement('button');
            toggle.type = 'button';
            toggle.className = 'desk-book-btn plain desk-module-manager-toggle';
            toggle.textContent = module?.enabled ? '停用' : '启用';
            toggle.addEventListener('click', () => {
                this.send('personal_package', {
                    action: module?.enabled ? 'disable' : 'enable',
                    name: String(module?.name || ''),
                });
            });
            const reload = document.createElement('button');
            reload.type = 'button';
            reload.className = 'desk-book-btn plain desk-module-manager-reload';
            reload.textContent = '热重载';
            reload.addEventListener('click', () => {
                this.send('personal_package', {
                    action: 'reload', name: String(module?.name || ''),
                });
            });
            actions.appendChild(toggle);
            actions.appendChild(reload);
            row.appendChild(info);
            row.appendChild(actions);
            body.appendChild(row);
        }
    }

    /** 全局命令面板（Ctrl / ⌘ + P）✓ */
    openPalette(): CommandPalette {
        if (!this.palette) {
            this._withAux((bundle) => {
                if (!this.palette) {
                    const CommandPalette = bundle.CommandPalette;
                    const palette = new CommandPalette({
                        theme: this._themeArg(),
                        commands: () => this._paletteCommands(),
                    });
                    this.palette = palette;
                    this.root.appendChild(palette.element);
                }
                this.palette.applyTheme(this._themeArg());
                this.palette.open();
            });
            return this.palette as unknown as CommandPalette;
        }
        this.palette.applyTheme(this._themeArg());
        this.palette.open();
        return this.palette;
    }

    /** 打开「设置」页（顶栏页签，可关闭 ✓） */
    openSettings(section = 'personal'): SettingsPage {
        const id = SETTINGS_TAB_ID;
        const page = this._openBundlePage<SettingsBundle, SettingsPage>(
            id, '设置', 'settings', '',
            'desk-settings.js', 'DeskSettingsBundle',
            (bundle) => {
                const SettingsPage = bundle.SettingsPage;
                return new SettingsPage({
                    theme: this._themeArg(),
                    values: this.settingsValues,
                    version: this.version,
                    onSetting: (key: string, value: unknown) =>
                        this._onSetting(key, value),
                    onCommand: (cmd: string, payload?: unknown) =>
                        this.send(cmd, payload),
                    onToast: (level: string, text: string) =>
                        this.toast(level, text),
                    // ★ 行情源 → 连接入口：打开顶栏「＋ 新建」菜单（登录期货 /
                    //   CTP / 股票 / 加密都从那里进 ✓）
                    onNewMenu: () => {
                        if (this.addButton) this._showNewMenu(this.addButton);
                    },
                    // ★ 「查看最近导出」→ 弹菜单（以前只发 `exports` 命令，
                    //   列表谁也不显示 → 按钮像"没反应"✗ 用户 2026-12-08）
                    onExports: (anchor: HTMLElement) =>
                        this.openExportsMenu(anchor),
                }) as SettingsPage;
            },
            (created) => { this.settingsPage = created; },
            (created) => {
                created.setTheme(this._themeArg());
                created.setValues({
                    ...this.settingsValues, theme: this._themeArg(),
                });
                created.show(section);
                this.settingsButton?.classList.add('on');
            },
            // ★ 英文界面：先加载设置页英文词典（desk-settings-en.js）再建页 ✓
            () => ensureSettingsEnDict(),
        );
        return page as unknown as SettingsPage;
    }

    /** 设置页改了某一项 → 立即生效 + 交给后端落盘 ✓ */
    /** AI 配置：设置里的值 + 浏览器本地缓存（后端没存成功也能用 ✓） */
    private _aiOverride(): Record<string, unknown> {
        const read = (key: string): string => {
            const fromStore = this.settingsValues
                ? String((this.settingsValues as Record<string, unknown>)[key]
                    ?? '') : '';
            if (fromStore) return fromStore;
            try {
                return window.localStorage.getItem(`desk.ai.${key}`) || '';
            } catch {
                return '';
            }
        };
        const turns = Number(read('ai_max_turns') || 0) || 6;
        const config: Record<string, unknown> = {
            base: read('ai_base_url'),
            model: read('ai_model'),
            key: read('ai_api_key'),
            priceIn: read('ai_price_in'),
            priceOut: read('ai_price_out'),
            window: read('ai_context_window'),
            turns,
        };
        if ('ai_tools' in (this.settingsValues || {})) {
            config.tools = (this.settingsValues as Record<string, unknown>)
                .ai_tools !== false;
        }
        return config;
    }

    private _onSetting(key: string, value: unknown): void {
        if (key === 'app_theme') {
            const picked = normalizeThemeSetting(value);
            this.applyTheme(picked);
            this.send('set_theme', { theme: picked });
            this.settingsValues = {
                ...this.settingsValues, app_theme: picked, theme: this.themeSetting,
            };
            return;
        }
        if (key === 'chart_reset') {
            // ★ 必须交给后端统一恢复：后端会一起清掉
            //   `indicator_main/sub/custom_interval_ms` / `custom_new_bar`，
            //   再由 settings 补丁回推，前端按真实默认值重绘 ✓。
            //   以前前端手写 defaults（且没有指标刷新键）→ 指标刷新不恢复 ✗
            // 画线工具默认值也跟随图表配置重置（清本地缓存 / 其它图表同步）✓
            for (const page of this.pages.values()) {
                if (page instanceof ChartPage
                    || page instanceof LocalChartPage) {
                    (page as unknown as {
                        setChartConfig?: (item: Record<string, unknown>) => void;
                    }).setChartConfig?.({ drawing_tool_defaults: {} });
                }
            }
            this.send('set_setting', { key: 'chart_reset', value: true });
            return;
        }
        this.settingsValues = { ...this.settingsValues, [key]: value };
        this.send('set_setting', { key, value });
        if (key === 'onboarding') {
            this._ensureOnboarding();
            if (this.onboarding) this.onboarding.applyUserState(value);
            else this.pendingOnboardingUser = value;
        }
        if (key === 'app_lang') {
            setAppLanguage(value);
            this._applyLanguageChange();
            this.settingsPage?.setValues({
                ...this.settingsValues, theme: this._themeArg(),
            });
        }
        if (key === 'drawing_menu_lang') {
            setDrawingMenuLanguage(value);
        }
        // ★ 编辑器设置：不等后端回包，立即作用到所有已打开的编辑器 ✓
        if (key.startsWith('editor_')) {
            const patch = { [key]: value };
            for (const panel of this._editorPanels()) {
                panel.applyEditorSettings?.(patch);
            }
            for (const page of this.pages.values()) {
                if (page instanceof ChartPage || page instanceof LocalChartPage) {
                    (page as unknown as {
                        setEditorSettings?: (v: Record<string, unknown>) => void;
                    }).setEditorSettings?.(patch);
                }
            }
        }
        // ★ 水印开关 / 内容：不等后端回包，先**立即**作用到所有打开图表 ✓
        if (key === 'indicator_legend_style') {
            try {
                window.localStorage.setItem(
                    'minibt.desk.indicatorLegendStyle', String(value || 'tradingview'));
            } catch { /* 存储禁用：忽略 ✓ */ }
        }
        if (key === 'watermark' || key === 'watermark_mode'
            || key === 'symbol_search_display'
            || key === 'indicator_legend_style') {
            const settings = { ...this.settingsValues };
            this.pages.forEach((page) => {
                if (page instanceof ChartPage
                    || page instanceof LocalChartPage) {
                    page.setSettings(settings);
                    if (key === 'indicator_legend_style') {
                        page.setLegendStyle(value);
                    }
                }
            });
        }
        // ★ PI 悬浮球颜色：立即生效（不用重开悬浮窗 ✓）
        if (key === 'pi_float_color') {
            this.piFloat?.setBallColor(String(value || ''));
        }
        // ★ 「全部事件都画」开关：让所有图表页重新拉一次事件 ✓
        if (key === 'chart_events_all') {
            for (const page of this.pages.values()) {
                (page as unknown as {
                    refreshSymbolEvents?: () => void;
                }).refreshSymbolEvents?.();
            }
        }
        // 立即在前端生效（不用等后端回推 ✓）
        const charts = [...this.pages.values()].filter(
            (page): page is ChartPage | LocalChartPage =>
                page instanceof ChartPage || page instanceof LocalChartPage);
        if (key === 'position_line' || key === 'order_line') {
            // 立即作用到**所有**图表（不等后端回推 ✓）
            for (const page of charts) {
                (page as unknown as {
                    setChartConfig?: (item: Record<string, unknown>) => void;
                }).setChartConfig?.({ [key]: value });
            }
            return;
        }
        if (key === 'ui_zoom') {
            this._applyZoom(Number(value) || 0);
        } else if (key === 'theme_accent') {
            this._applyAccent(String(value || ''));
            this.applyTheme(this.themeSetting);
        } else if (key === 'theme_accent_opacity') {
            this._applyAccent(this.accent, Number(value));
            this.applyTheme(this.themeSetting);
        } else if (key === 'theme_bg') {
            this.themeBg = String(value || '').trim();
            this.applyTheme(this.themeSetting);
        } else if (key === 'theme_contrast') {
            const next = Number(value);
            this.themeContrast = Number.isFinite(next)
                ? Math.min(100, Math.max(0, Math.round(next))) : 50;
            this.applyTheme(this.themeSetting);
        } else {
            const patch = { [key]: value };
            for (const page of charts) {
                (page as unknown as {
                    setChartConfig?: (values: Record<string, unknown>) => void;
                }).setChartConfig?.(patch);
            }
            // 策略回测 / 参数优化页的图是 iframe，也要立即同步（字体 / 鼠标标签色 ✓）
            for (const page of this.strategyPages.values()) {
                page.setChartConfig?.(patch);
            }
        }
    }

    /** G1：首次进入 3 步任务卡（可跳过；双层持久化；chunk 按需加载）*/
    private _ensureOnboarding(): void {
        if (this.onboarding || this.onboardingLoading) return;
        this.onboardingLoading = true;
        void loadOnboardingBundle().then((bundle) => {
            this.onboardingLoading = false;
            if (this.onboarding) return;
            registerI18nBundle(bundle.ONBOARDING_EN);
            const OnboardingCard = bundle.OnboardingCard;
            const card = new OnboardingCard({
                onOpenSample: () => {
                    this.openLocalChart(
                        this.onboardingSampleData || 'sample_btc_daily');
                    return true;
                },
                onRunBacktest: () => {
                    const file = this.onboardingSamplePath;
                    if (file) {
                        const id = this.openStrategyLab(file, 'backtest');
                        return !!id;
                    }
                    this.openLocalChart(
                        this.onboardingSampleData || 'sample_btc_daily');
                    this.toast('warning',
                        '示例策略文件不可用，已打开示例数据；请在编辑器中运行回测');
                    return true;
                },
                onOpenPi: () => {
                    this.openPiWorkspace();
                    return true;
                },
                onPersist: (state) => {
                    this.settingsValues = {
                        ...this.settingsValues, onboarding: state,
                    } as SettingsValues;
                    this.send('set_setting', { key: 'onboarding', value: state });
                },
                onNotify: (notice) => {
                    const actions: ToastAction[] = [];
                    if (notice.offerStar) {
                        actions.push({
                            label: 'GitHub Star（可选）',
                            cmd: 'open_url',
                            payload: {
                                url: this.onboardingGithubUrl
                                    || 'https://github.com/MiniBtMaster/minibt',
                            },
                        });
                    }
                    this.toast(notice.level, notice.text, actions);
                },
            });
            this.onboarding = card;
            this.root.appendChild(card.element);
            const saved = (this.settingsValues as Record<string, unknown>)
                .onboarding;
            if (saved !== undefined) card.syncFromBackend(saved);
            if (this.pendingOnboardingBackend !== undefined) {
                card.syncFromBackend(this.pendingOnboardingBackend);
                this.pendingOnboardingBackend = undefined;
            }
            if (this.pendingOnboardingUser !== undefined) {
                card.applyUserState(this.pendingOnboardingUser);
                this.pendingOnboardingUser = undefined;
            }
        }).catch(() => { this.onboardingLoading = false; });
    }

    /**
     * 窗口 / 文档标题：记住原文并按当前语言写 `document.title`（Phase 0 ✓）
     *
     * 标题通常是专有名词（MiniBT Desk）或用户 `--title` 自定义文字，
     * 词典未命中时 `translateUiText` 原样返回，不会误改用户标题。
     */
    private _applyDocumentTitle(base?: string): void {
        if (base !== undefined) this.documentBaseTitle = String(base);
        try {
            const source = this.documentBaseTitle || document.title || '';
            document.title = translateUiText(source);
        } catch { /* 测试 stub / 无 document */ }
    }

    /**
     * 界面语言切换（Phase 0）：<html lang> 已由 setAppLanguage 写入，这里负责
     * ① 让设置页里正处于焦点的下拉/输入框失焦（否则 setValues 会 pendingRepaint 停在旧语言）；
     * ② 全 DOM 重扫翻译层（zh 还原 / en 翻译）；
     * ③ 设置页按新语言强制重绘（t() 文案 + 左侧导航）；
     * ④ 窗口标题同步。
     */
    private _applyLanguageChange(): void {
        try {
            const active = document.activeElement as HTMLElement | null;
            if (active && this.settingsPage?.element.contains(active)) {
                active.blur?.();
            }
        } catch { /* ignore 老内核 / stub */ }
        refreshDomLanguage();
        // ★ 切到英文：按需拉取各页英文词典（懒加载 chunk；已拉过只走缓存 ✓）
        if (getAppLanguage() === 'en') {
            void ensureQuotePageEnDict();
            void ensureChartEnDict();
            void ensureSettingsEnDict();
            void ensureAppEnDict();
            void ensureAuxEnDict();
            void ensurePhase7EnDict();
            void ensurePhase8EnDict();
            void ensurePhase9EnDict().then(() => {
                // Phase 9 词典加载完成后重算后端状态栏的结构化消息 ✓
                if (this.serverStatusPatch) {
                    this._applyServerStatusPatch(this.serverStatusPatch);
                }
            });
        }
        try { this.home?.refreshForLanguage?.(); } catch { /* ignore */ }
        try { this.tvPage?.refreshForLanguage?.(); } catch { /* ignore */ }
        try {
            (this.infoPage as unknown as
                { refreshForLanguage?: () => void } | null)
                ?.refreshForLanguage?.();
        } catch { /* ignore */ }
        try {
            (this.symbolInfoPage as unknown as
                { refreshForLanguage?: () => void } | null)
                ?.refreshForLanguage?.();
        } catch { /* ignore */ }
        const settings = this.settingsPage;
        if (settings) {
            try { settings.refreshForLanguage(); } catch { /* ignore */ }
        }
        this._applyDocumentTitle();
    }

    /** 后端推来的设置 → 一次性应用到界面 ✓ */
    private _applySettings(values: Record<string, unknown>): void {
        if (!values) return;
        // ★ 界面语言（i18n 基础设施）：同步 <html lang> + 语言事件 + 全 DOM 翻译 ✓
        //   只在语言真正变化时才触发重绘（其它设置补丁不打扰设置页 / 焦点）
        if ('app_lang' in values) {
            const nextLang = normalizeAppLanguage(values.app_lang);
            if (nextLang !== getAppLanguage()) {
                setAppLanguage(nextLang);
                this._applyLanguageChange();
            }
        }
        if ('onboarding' in values) {
            this._ensureOnboarding();
            if (this.onboarding) this.onboarding.syncFromBackend(values.onboarding);
            else this.pendingOnboardingBackend = values.onboarding;
        }
        // ★ 没设置过 = **100%**（不缩放）；`0` 才是「跟随系统」✓
        this._applyZoom(values.ui_zoom === undefined
            || values.ui_zoom === null ? 1 : Number(values.ui_zoom) || 0);
        if ('theme_bg' in values || 'theme_contrast' in values) {
            this.themeBg = String(values.theme_bg || '').trim();
            const nextContrast = Number(values.theme_contrast);
            this.themeContrast = Number.isFinite(nextContrast)
                ? Math.min(100, Math.max(0, Math.round(nextContrast))) : 50;
            this.applyTheme(this.themeSetting);
        }
        if ('theme_accent' in values || 'theme_accent_opacity' in values) {
            const accent = 'theme_accent' in values
                ? String(values.theme_accent || '') : this.accent;
            const rawOpacity = values.theme_accent_opacity;
            const opacity = rawOpacity === undefined || rawOpacity === null
                || rawOpacity === '' ? undefined : Number(rawOpacity);
            this._applyAccent(accent, opacity);
            this.applyTheme(this.themeSetting);
        }
        if ('watch_default_group' in values) {
            this.home?.setDefaultGroup(String(values.watch_default_group || ''));
        }
        // ★ AI 助手：配置一变就刷新页头的模型 / Key 提示 ✓
        if (['ai_model', 'ai_base_url', 'ai_api_key', 'ai_tools']
            .some((key) => key in values)) {
            this.send('ai_status', {});
        }
        // ★ 编辑器字号 = 设置里的基准 × 界面缩放（v1.3.7 ✓）
        if ('editor_font_size' in values || 'ui_zoom' in values) {
            const base = Number(values.editor_font_size) || 12.5;
            const zoom = values.ui_zoom === undefined
                || values.ui_zoom === null
                ? 1 : (Number(values.ui_zoom) || 1);
            const px = Math.max(9, Math.min(28, base * (zoom || 1)));
            for (const panel of this._editorPanels()) {
                panel.setFontSize?.(px);
            }
        }
        // ★ 编辑器键位 / 外观 / 保存格式化：所有已打开的编辑器立即生效 ✓
        if (['editor_format_on_save', 'editor_keymap',
             'editor_word_wrap', 'editor_line_numbers',
             'editor_highlight_line', 'editor_auto_close_brackets',
             'editor_tab_size', 'editor_minimap']
            .some((key) => key in values)) {
            for (const panel of this._editorPanels()) {
                panel.applyEditorSettings?.(values);
            }
            for (const page of this.pages.values()) {
                if (page instanceof ChartPage || page instanceof LocalChartPage) {
                    (page as unknown as {
                        setEditorSettings?: (v: Record<string, unknown>) => void;
                    }).setEditorSettings?.(values);
                }
            }
        }
        const chartKeys = ['chart_compress_gaps',
            'chart_status_auto_hide_seconds', 'chart_color_up',
            'chart_color_down', 'chart_color_crosshair',
            'chart_crosshair_style', 'position_line', 'order_line',
            'drawing_defaults', 'drawing_tool_defaults',
            'editor_format_on_save'];
        // ★ 只把**真的变了**的图表设置项传下去（没变 → 不重画 1 万根 K 线 ✓）
        const changedMap = (this._settingsChanged || values) as
            Record<string, unknown>;
        const chartChanged: Record<string, unknown> = {};
        for (const key of chartKeys) {
            if (key in changedMap) chartChanged[key] = values[key];
        }
        if (Object.keys(chartChanged).length) {
            // 策略回测 / 参数优化页的图表是 iframe，也要跟着改字号 ✓
            for (const page of this.strategyPages.values()) {
                page.setChartConfig?.(chartChanged);
            }
            for (const page of this.pages.values()) {
                if (page instanceof ChartPage
                    || page instanceof LocalChartPage) {
                    (page as unknown as {
                        setChartConfig?: (item: Record<string, unknown>) => void;
                    }).setChartConfig?.(chartChanged);
                }
            }
        }
    }

    /** 界面缩放（`ui_zoom`：0 = 跟随系统 ✓） */
    /**
     * 界面缩放（`ui_zoom`：0 = 跟随系统 ✓）
     *
     * 用 `transform: scale()` 而不是 CSS `zoom`：
     * `.desk-root` 是 `position:absolute; inset:0`，`zoom` 在 QtWebEngine 里
     * 表现不一致（缩 125% 后右侧 / 底部留白 ✗）。`transform` 不影响布局，
     * 再配合 `width/height = 100%/z` 就刚好铺满视口 ✓
     */
    /**
     * 界面缩放变了 → 让每页**重新量一遍尺寸**
     *
     * ★ 用 `transform: scale()` 缩放时，元素的**布局尺寸**（`offsetWidth`）会
     *   随根元素的 `width: 100/z %` 变化，但浏览器不会给子元素发 `resize`
     *   事件（`ResizeObserver` 只报内容盒变化，页面根宽度变了才算）——
     *   实测切缩放后图表仍是旧尺寸（用户 2026-12-08：125% 右侧 Y 轴被切 ✗）。
     *   这里显式重排一次 ✓
     */
    private _resizeAllPages(): void {
        for (const page of this.pages.values()) {
            const resize = (page as unknown as { resize?: () => void }).resize;
            if (typeof resize !== 'function') continue;
            try {
                resize.call(page);
            } catch {
                /* 单页失败不影响其它页 ✓ */
            }
        }
    }

    private appliedZoom: number | null = null;

    private _applyZoom(zoom: number): void {
        const value = Number(zoom) || 0;
        // ★ 每次 settings 补丁都会调 `_applySettings` → `_applyZoom`：
        //   以前即使缩放没变也会重写 root 样式 + `_resizeAllPages()` 强制布局 ✗
        //   一边流式输出一边输入草稿（旧版每 400ms 触发一次）→ QtWebEngine 闪退。
        if (this.appliedZoom === value) return;
        this.appliedZoom = value;
        const root = this.root;
        if (value > 0 && Math.abs(value - 1) > 0.001) {
            root.style.zoom = '';
            root.style.inset = 'auto';
            root.style.left = '0';
            root.style.top = '0';
            root.style.right = 'auto';
            root.style.bottom = 'auto';
            root.style.width = `${100 / value}%`;
            root.style.height = `${100 / value}%`;
            root.style.transformOrigin = '0 0';
            root.style.transform = `scale(${value})`;
        } else {
            root.style.zoom = '';
            root.style.transform = '';
            root.style.transformOrigin = '';
            root.style.inset = '0';
            root.style.left = '';
            root.style.top = '';
            root.style.right = '';
            root.style.bottom = '';
            root.style.width = '';
            root.style.height = '';
        }
        // ★ 缩放改完让每页重新量尺寸（否则图表还是旧的布局尺寸 ✗）
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        const apply = () => this._resizeAllPages();
        if (typeof raf === 'function') {
            raf(() => raf(apply));
        } else {
            apply();
        }
    }

    /** 当前主题色（启动时由 settings 补丁恢复 ✓） */
    /** 自定义底色（`theme_bg`，空 = 用主题默认底色）✓ */
    private themeBg = '';
    /** 对比度 0..100（`theme_contrast`，50 = 默认）✓ */
    private themeContrast = 50;
    /** 上一轮写过的主题变量（恢复默认时要清掉多出来的那些 ✓） */
    private appliedThemeVars: string[] = [];
    private accent = '';
    /** 主题色背景透明度（0-100，默认 50%；仅用于图标背景 ✓） */
    private accentOpacity = 50;

    /**
     * 主题色（`theme_accent`：空 = 用主题默认 accent ✓）
     *
     * ★ 同时写到 `html` 和 `body`：浅色主题的 `body.theme-light` 自己声明了
     *   `--desk-accent`，只写 html 会被 body 的 CSS 变量盖住（重启后按钮还
     *   是蓝色，用户实测 ✗）。
     * ★ `--desk-accent-bg`：主题色背景（图标按钮）—— 按透明度设置派生；
     *   `--desk-accent` 本身保持 100% 不透明，给文字 / 边框用 ✓
     */
    private _applyAccent(accent: string, opacity?: number): void {
        this.accent = String(accent || '');
        if (opacity !== undefined && opacity !== null
                && Number.isFinite(Number(opacity))) {
            this.accentOpacity = Math.max(0, Math.min(100,
                Math.round(Number(opacity))));
        }
        for (const node of [document.documentElement, document.body]) {
            const tokens = themeCssVars(this.theme);
            const color = this.accent || tokens['--desk-accent'];
            node.style.setProperty('--desk-accent', color);
            node.style.setProperty('--desk-accent-bg',
                `color-mix(in srgb, ${color} ${this.accentOpacity}%, transparent)`);
            if (this.accent) {
                // 选中 / 开启态的背景也从主题色派生（以前固定蓝色 ✗）
                node.style.setProperty('--desk-active',
                    `color-mix(in srgb, ${this.accent} 16%, transparent)`);
            } else {
                // 没设自定义强调色 → 恢复当前主题自带的 active
                // （不能 removeProperty，否则会退到 CSS 里写死的值 ✗）
                node.style.setProperty('--desk-active',
                    tokens['--desk-active']);
            }
        }
    }

    /**
     * A1：所有外部打开合约（报价页 / 筛选器 / 首页 / 预览 / 右键菜单）
     * 统一路由：优先落到最近活跃且**未锁定**的图表格；全部锁定 / 无图时新建图；
     * 单格未锁仍保持原来的「每合约一个 tab」行为 ✓
     */
    openSymbolRouted(symbol: string, name = '',
                     options: { cycle?: number } = {}): string {
        const target = String(symbol || '').trim();
        if (!target) return '';
        if (this.localDataNames.has(target)) {
            return this.openLocalChart(target);
        }
        // 已有这个合约的图表页 → 直接切过去（不改动任何锁定格）✓
        const existing = [...this.tabs.keys()].find((id) => id === `chart:${target}`
            || id.startsWith(`chart:${target}~`));
        if (existing && this.pages.get(existing) instanceof ChartPage) {
            this.activate(existing);
            return existing;
        }
        const active = this._activeChartPage();
        const last = this._lastChartTabId
            ? this.pages.get(this._lastChartTabId) : null;
        const page = active || (last instanceof ChartPage ? last : null);
        if (page instanceof ChartPage && page.cellCount > 1) {
            const cell = Number(page.routeOpenCell?.(page.activeCellIndex) ?? -1);
            if (cell >= 0) {
                const pageId = this._pageIdOf(page) || '';
                if (pageId) this.activate(pageId);
                if (Number(page.activeCellIndex) !== cell) page.focusCell?.(cell);
                const current = page.symbolForCell(cell);
                if (current !== target) {
                    page._switchSymbolCell?.(cell, target, name || '');
                }
                return pageId;
            }
        }
        const forceNew = page instanceof ChartPage
            && page.cellCount <= 1 && page.isCellLocked(0);
        return this.openChart(target, {
            name: name || undefined,
            cycle: options.cycle,
            forceNew,
        });
    }

    openChart(symbol: string, options: { name?: string; cycle?: number;
        blank?: boolean; label?: string; forceNew?: boolean } = {}): string {
        // ★ 用户 2026-11-22：名字命中**本地数据集**（CSV / 通达信）→ 一律用
        //   本地图表打开，绝不发 `open_chart`（否则后端报"不是合法合约代码"✗）
        if (!options.blank && symbol && this.localDataNames.has(symbol)) {
            return this.openLocalChart(symbol);
        }
        if (!chartConstructor()) {
            this._whenChartReady(() => this.openChart(symbol, options));
            return '';
        }
        // ★ `forceNew`：同一合约也**再开一页**（`chart:X` → `chart:X~2`
        //   → `chart:X~3`…），「＋ → 实时图表」走这条路 ✓
        if (symbol && options.name) {
            this.symbolNames.set(symbol, String(options.name));
        }
        const id = options.forceNew
            ? this._uniqueChartId(`chart:${symbol}`)
            : `chart:${symbol}`;
        if (!options.forceNew && this.tabs.has(id)) {
            const existing = this.pages.get(id);
            if (existing instanceof ChartPage && options.name) {
                existing.setName(String(options.name));
            }
            this.activate(id);
            return id;
        }
        if (this.tabs.size >= MAX_CHART_TABS + 1) {
            this.toast('warning',
                `最多同时打开 ${MAX_CHART_TABS} 个图表，请先关掉一些`);
            return id;
        }
        // ⚠ 这些回调是**创建时**闭包：切合约后 `page.symbol` 变了，
        //   闭包里的 `symbol` 仍是旧合约 → 周期 / 指标会被推到旧 tab，
        //   图表出现新旧合约混合 / 闪烁 ✗。统一走 currentSymbol()。
        let pageRef: ChartPage | null = null;
        const currentSymbol = () => pageRef?.symbol || symbol;
        const page = new ChartPage({
            symbol,
            // ★ 页签 id 必须**唯一**：同一合约可以开多页（`chart:X~2`），
            //   写死 `chart:${symbol}` 会让两页共用同一个 pageId →
            //   账户 / 买卖盘 / 策略补丁全落到同一页（用户实测"串联"✗）
            pageId: id,
            // ★ 编辑器要的 LSP（以前**只给本地图表页**传了 → 实时图表页
            //   的编辑器永远「LSP 未启用」，用户实测 2026-11-18 ✗）
            lsp: () => this.lspInfo || undefined,
            theme: this._themeArg(),
            name: options.name,
            nameOf: (code: string) => this.symbolNames.get(code) || '',
            cycle: options.cycle,
            // ★ 换周期要带**鼠标最后点击的那一格**（多布局每格自己一个周期 ✓）
            onCycleChange: (cycle, cell) => this.send('set_cycle', {
                symbol: pageRef?.symbolForCell(cell ?? 0) || currentSymbol(),
                cycle,
                cell: Number(cell ?? 0),
            }),
            onChartTypeChange: (kind) => {
                const cell = pageRef?.activeCellIndex ?? 0;
                this.send('set_chart_type', {
                    symbol: pageRef?.symbolForCell(cell) || currentSymbol(),
                    kind, cell,
                    cycle: pageRef?.cycleOfCell(cell) || 0,
                });
            },
            onIndicatorMenu: () => this.send('indicator_menu', {
                symbol: currentSymbol(),
            }),
            onCommand: (cmd, payload) => this.send(cmd, payload),
            onOpenLogin: (kind) => this.openLogin(kind as LoginKind),
            onOpenAlerts: () => this.openAlertCenter(),
            onOpenHeatmap: () => {
                this.withQuotePage(() => {
                    this.quotePage?.setView('heatmap');
                });
            },
            onOpenHeatmapRule: (rule) => {
                this.withQuotePage(() => {
                    this.quotePage?.applyRuleFilterFromAudit(
                        rule as Record<string, unknown>);
                });
            },
            onOpenHeatmapRuleMenu: (rule) => {
                this.withQuotePage(() => {
                    this.quotePage?.openHeatmapRuleMenu(
                        rule as Record<string, unknown>);
                });
            },
            onAddIndicator: (key, params) => {
                // ★ 工具栏 / 收藏 / 键盘精灵 / 右键都走这里：
                //   必须按鼠标最后点击的格子取合约 + cell，不能总是格 1 ✗
                const cell = pageRef?.activeCellIndex ?? 0;
                this.send('add_indicator', {
                    symbol: pageRef?.symbolForCell(cell) || currentSymbol(),
                    key, params: params || {}, cell,
                    page: pageRef?.pageId || '',
                });
            },
            onToast: (level, text) => this.toast(level, text),
            onAiAnalyze: (request) => this.analyzeChartWithPi(request),
            onOpenPiAssistant: (path, line) => this.openPiAssistantDefault(path, line),
            onOpenPiFloat: () => this.openPiFloat(),
            favorites: this.favorites,
            strategyFavorites: this.strategyFavorites,
            // 买卖盘：每格 👁 → 落盘 + 让后端订阅 / 退订该格盘口 ✓
            onTicketAll: (visible, cells) =>
                this._rememberTicket(visible, cells, `chart:${symbol}`),
            ticketVisibleOf: () => this.ticketsOn,
        });
        pageRef = page;
        page.element.style.display = 'none';
        this.stack.appendChild(page.element);
        this.pages.set(id, page);
        if (this.watchRows.length) page.setWatchRows(this.watchRows);
        (page as unknown as {
            setChartConfig?: (values: Record<string, unknown>) => void;
        }).setChartConfig?.({ ...this.settingsValues });
        const seqText = /~(\d+)$/.exec(id);
        const baseLabel = options.label || symbol;
        this._addTab({
            id,
            label: seqText ? `${baseLabel} ${seqText[1]}` : baseLabel,
            kind: 'chart', symbol,
        });
        this.activate(id);
        // ★ 必须让后端推 K 线（以前只在前端建了空页 → 打开后没有图 ✗）
        // 空白实时图表（未连天勤）不请求后端，避免 `blank:` 非法合约告警 ✓
        if (!options.blank) {
            this.send('open_chart', {
                symbol, name: options.name, cycle: options.cycle,
                // ★ 页签 id：后端据此把**策略 / 布局**存到这一页
                //   （同合约多页互不继承，用户 2026-11-20）
                page: id,
            });
        }
        this.home?.recordRecent(symbol, options.name || '', 'chart');
        // 交易开关 / 是否实盘（开启下单按钮 + 二次确认 ✓）
        page.applyTheme(this._themeArg());
        page.setSettings({ ...this.settingsValues });
        // ★ 跨周期联动：任一 tab 拖动时间轴 → 其它 tab 按**时间**对齐 ✓
        page.onRangeChange = (from, to) => this._broadcastRange(id, from, to);
        // ★ 用户 2026-11-08：开图**先要 K 线**，其余（账户 / 预警 / 收藏 /
        //   模板 / 布局 / 事件圆点）全部**延后**发 —— 以前一上来就排 6 条命令，
        //   后端在主线程逐条处理（favorites 实测 4~7s）→ 图表一直「加载数据」✗
        this._deferCommands([
            ['account_kind', { page: id, symbol }, 0],
            ['trading_state', { symbol }, 0],
            ['alerts', {}, 260],
            ['favorites', {}, 400],
            ['templates', {}, 520],
            ['layouts', { local: false }, 640],
            ['info_symbol_events', { symbol, page: `chart:${symbol}` }, 800],
        ]);
        return id;
    }

    /**
     * 「＋ → 本地图表」：静态 CSV 图表（独立副本，不跟实时看盘共用 ✓）。
     *
     * ★ 本地图表可以**多开**：每个页面一个副本、一个策略（页面标签
     *   「本地图表1」「本地图表2」…，从 1 开始 ✓）。
     * * 带 `name`：已经在某个页面加载过这份 CSV → 直接激活那一页；
     *   没有的话，若存在**空白**本地图表页 → 复用它并加载这份 CSV；
     * * 不带 `name`：复用现成的**空白**本地图表页，没有才新建；
     * * 要强制新建一个副本 → `newLocalChart()` ✓
     */
    openLocalChart(name = ''): string {
        if (name && name === this.onboardingSampleData) {
            this.onboarding?.completeStep('sample');
        }
        if (!localChartConstructor()) {
            this._whenLocalChartReady(() => this.openLocalChart(name));
            return '';
        }
        if (name) {
            const existing = this._localPageByName(name);
            if (existing) {
                this.activate(existing);
                return existing;
            }
            // ★ 空白本地页（如离线启动 `_routeInitial` 刚建的）→ 直接复用并
            //   加载这份 CSV；否则后端先推 `ui_action open_local_chart(name)`
            //   时会多建一个空白页（竞态 / 启动采样节点翻倍 ✗）
            const blank = this._blankLocalPage();
            if (blank) {
                this.pendingLocalAutoLoad = false;
                this.activate(blank);
                const page = this.pages.get(blank);
                if (page instanceof LocalChartPage) page.loadLocal(name);
                return blank;
            }
        } else {
            const blank = this._blankLocalPage();
            if (blank) {
                this.activate(blank);
                return blank;
            }
        }
        return this._createLocalChart(name);
    }

    /** 策略实验室：本地图表打开数据 + 编辑器打开生成策略 ✓ */
    openStrategyInLocalChart(path: string, name = ''): void {
        if (!path) {
            this.toast('warning', '策略文件路径为空');
            return;
        }
        if (!localChartConstructor()) {
            this._whenLocalChartReady(
                () => this.openStrategyInLocalChart(path, name));
            return;
        }
        const id = this.openLocalChart(name);
        const page = this.pages.get(id);
        if (page instanceof LocalChartPage) {
            page.openEditor();
            // 打开编辑器后让编辑器所在底部面板最大化 ✓
            page.toggleDockMaximize(true);
        }
        this.send('editor_open', { path });
    }

    /**
     * 研究图层一键叠到图表：先打开匹配合约（本地 CSV 名 → 本地图表），
     * 等 K 线就绪后再发 `research_layer`（含 snapshot_id 或 run_id）✓
     */
    openResearchLayer(payload: {
        runId?: string; snapshotId?: string; symbol?: string;
        name?: string; cell?: number;
    } = {}): void {
        const runId = String(payload.runId || '');
        const snapshotId = String(payload.snapshotId || '');
        if (!runId && !snapshotId) {
            this.toast('warning', '缺少 run_id / snapshot_id，无法叠加研究图层');
            return;
        }
        const symbol = String(payload.symbol || '');
        const cell = Math.max(0, Number(payload.cell) || 0);
        let id = '';
        let local = false;
        if (symbol) {
            // 实验室数据名多为本地 CSV（`test` / `pp2609_60`）；带交易所
            // 前缀（`SHFE.rb2610` / `DCE.pp2609`）才走实时图表 ✓
            local = this.localDataNames.has(symbol)
                || /_\d+$/.test(symbol)
                || !symbol.includes('.');
            id = local
                ? this.openLocalChart(symbol)
                : this.openChart(symbol, {
                    name: payload.name || undefined,
                });
        } else {
            const activeLocal = this._activeLocalPage();
            const activeChart = this._activeChartPage();
            if (activeLocal) {
                local = true;
                id = this._pageIdOf(activeLocal) || '';
            } else if (activeChart) {
                id = this._pageIdOf(activeChart) || '';
            }
        }
        const send = () => {
            this.send('research_layer', {
                action: 'apply',
                ...(snapshotId ? { snapshot_id: snapshotId } : {}),
                ...(runId ? { run_id: runId } : {}),
                ...(symbol ? { symbol } : {}),
                cell,
                ...(local ? { local: true, page: id }
                    : (id ? { page: id } : {})),
            });
        };
        const page = id ? this.pages.get(id) : null;
        if (page) {
            this._whenPageReady(page, send, 0, 40);
        } else {
            window.setTimeout(send, 160);
        }
    }

    /** 新建一个**本地图表副本**（标签「本地图表N」，从 1 开始 ✓） */
    newLocalChart(name = ''): string {
        return this._createLocalChart(name);
    }

    /**
     * 复制当前本地图表页：**同布局 + 同每格 CSV**，不带指标 / 策略 ✓
     *
     * A/B 对比用：复制一份后在新页上加另一个策略，两页各跑各的。
     */
    duplicateLocalChart(id = ''): string {
        const sourceId = id || this.activeId;
        const source = this.pages.get(sourceId);
        if (!(source instanceof LocalChartPage)) {
            this.toast('warning', '只有本地图表页可以复制');
            return '';
        }
        const names = source.cellNames;
        if (!names.some((name) => !!name)) {
            this.toast('warning', '这一页还没有选择本地数据，无法复制');
            return '';
        }
        const newId = this._createLocalChart('');
        const page = this.pages.get(newId);
        if (!(page instanceof LocalChartPage)) return newId;
        page.setLayoutSpec(source.layoutSpec, false);
        names.forEach((name, cell) => {
            if (name) this.send('local_load', { name, cell, page: newId });
            this.send('info_symbol_events', { symbol: name, page: newId });
        });
        this.toast('success', `已复制为 ${this.tabs.get(newId)?.label || ''}`);
        return newId;
    }

    /** D5：复制当前工作区（新 id / 告警留原区 / 自选全局共享 / Bot 暂停）✓ */
    copyWorkspace(): number {
        const source = this.workspacePayload().tabs;
        const stamp = Date.now().toString(36);
        const pending: Array<{kind: string; item: Record<string, unknown>}> = [];
        source.forEach((raw, index) => {
            const kind = String(raw.tabKind || raw.kind || '');
            if (kind !== 'local' && kind !== 'chart') return;
            let item: Record<string, unknown>;
            try {
                item = JSON.parse(JSON.stringify(raw)) as
                    Record<string, unknown>;
            } catch {
                return;
            }
            const oldId = String(item.tabId || item.id || '');
            const newId = `${kind}:copy:${stamp}:${index}`;
            item.id = newId;
            item.tabId = newId;
            item.copyOf = oldId;
            item.botPaused = true;
            item.botRunning = false;
            for (const key of ['alerts', 'local_alerts', 'watch',
                               'watch_groups', 'watchlist', 'watchlists']) {
                delete item[key];
            }
            pending.push({kind, item});
        });
        let created = 0;
        for (const {kind, item} of pending) {
            const before = new Set(this.tabs.keys());
            try {
                if (kind === 'local') {
                    this._restoreLocalWorkspace(item, true);
                } else {
                    this._restoreChartWorkspace(item, true);
                }
            } catch (error) {
                console.warn('[desk] 复制工作区失败', error);
                continue;
            }
            for (const [id, tab] of this.tabs) {
                if (before.has(id)) continue;
                const page = this.pages.get(id) as unknown as {
                    botPaused?: boolean; copyOf?: string;
                    element?: HTMLElement;
                } | undefined;
                if (page) {
                    page.botPaused = true;
                    page.copyOf = String(item.copyOf || '');
                    if (page.element) page.element.dataset.botPaused = '1';
                }
                created += 1;
                void tab;
            }
        }
        if (created) {
            this.toast('success',
                `已复制工作区（${created} 个图表，Bot 已暂停）`);
            this.workspacePage?.refresh();
        } else {
            this.toast('info', '没有可复制的图表页');
        }
        return created;
    }

    /** D5：回滚到上次保存的工作区（丢弃未保存修改）✓ */
    revertWorkspace(): void {
        if (!this._workspaceReady) return;
        void uiConfirm('回滚到上次保存的工作区？未保存的图表修改会被丢弃。', { danger: true })
            .then((ok) => {
                if (ok) this._revertWorkspaceNow();
            });
    }

    private _revertWorkspaceNow(): void {
        const saved = JSON.parse(JSON.stringify(
            this._workspaceSavedTabs)) as Array<Record<string, unknown>>;
        for (const [id, tab] of [...this.tabs]) {
            if (tab.kind === 'chart' || tab.kind === 'local') {
                this.closeTab(id, true);
            }
        }
        for (const item of saved) {
            const kind = String(item.tabKind || item.kind || '');
            try {
                if (kind === 'local') this._restoreLocalWorkspace(item, true);
                else if (kind === 'chart') this._restoreChartWorkspace(item, true);
            } catch (error) {
                console.warn('[desk] 回滚工作区失败', error);
            }
        }
        this._setWorkspaceBaseline(saved, this._workspaceRevision);
        this.workspacePage?.refresh();
        this.toast('success', '已回滚到上次保存的工作区');
    }

    /** 下一个可用的「本地图表N」编号（1 起；排除指标 / 策略图表页 ✓） */
    /**
     * 记住买卖盘总开关（`ticket_visible_on`）+ 通知后端按格订阅 / 退订 ✓
     *
     * 用户 2026-11-04：工具栏「买卖盘」是**唯一**开关，一次控制布局里所有格；
     * 打开时把每格的 `{cell, name}` 交给后端订阅该格合约的盘口 ✓
     */
    private _rememberTicket(visible: boolean,
                            cells: Array<{ cell: number; name: string }>,
                            pageId: string): void {
        this.ticketsOn = !!visible;
        this.send('set_setting', { key: 'ticket_visible_on', value: this.ticketsOn });
        this.send('book_watch', {
            page: pageId, visible: this.ticketsOn, cells: cells || [],
        });
    }

    private _nextLocalChartSeq(): number {
        const used = new Set<number>();
        for (const [id, tab] of this.tabs) {
            if (!id.startsWith('local:')) continue;      // 指标页是 `tv:…` ✓
            if (tab.kind !== 'local') continue;
            const page = this.pages.get(id) as unknown as {
                options?: { tvKey?: string } } | undefined;
            if (page?.options?.tvKey) continue;          // 指标 / 策略图表页 ✓
            const match = /^local:(\d+)$/.exec(id);
            if (match) used.add(Number(match[1]));
        }
        let seq = 1;
        while (used.has(seq)) seq += 1;
        return seq;
    }

    /** 已经加载了这份 CSV 的本地图表页（同一个 CSV 不重复开副本 ✓） */
    private _localPageByName(name: string): string {
        if (!name) return '';
        for (const [id, tab] of this.tabs) {
            if (tab.kind !== 'local') continue;
            const page = this.pages.get(id);
            if (page instanceof LocalChartPage
                    && page.cellNames.includes(name)) {
                return id;
            }
        }
        return '';
    }

    /** 取一个还没选 CSV 的本地图表页（避免点一次多一个空白页 ✓） */
    private _blankLocalPage(): string {
        for (const [id, tab] of this.tabs) {
            if (tab.kind !== 'local') continue;
            const page = this.pages.get(id);
            if (page instanceof LocalChartPage && !page.localDataName) return id;
        }
        return '';
    }

    /** 页面实例 → 页签 id（改标签用 ✓） */
    private _pageIdOf(page: unknown): string {
        if (!page) return '';
        for (const [id, item] of this.pages) {
            if (item === page) return id;
        }
        return '';
    }

    /** 懒加载实时图表组件是否就绪；未就绪先排队、加载完再执行 ✓ */
    private _whenChartReady(run: () => void, fallback?: () => void): void {
        if (chartConstructor()) {
            run();
            return;
        }
        ensureChartPage()
            .then(() => {
                try {
                    run();
                } catch (error) {
                    this._notifyRestoreFailure('chart', error, run, fallback);
                }
            })
            .catch((error) => {
                this.toast('error', `实时图表组件加载失败：${String(error)}`);
                this._notifyRestoreFailure('chart-load', error, run, fallback,
                    true);
            });
    }

    /** 懒加载本地图表组件是否就绪；未就绪先排队、加载完再执行 ✓ */
    private _whenLocalChartReady(run: () => void, fallback?: () => void): void {
        if (localChartConstructor()) {
            run();
            return;
        }
        ensureLocalChartPage()
            .then(() => {
                try {
                    run();
                } catch (error) {
                    this._notifyRestoreFailure('local', error, run, fallback);
                }
            })
            .catch((error) => {
                this.toast('error', `本地图表组件加载失败：${String(error)}`);
                this._notifyRestoreFailure('local-load', error, run, fallback,
                    true);
            });
    }

    /**
     * 懒加载后执行失败（如工作区恢复）：实际逻辑在 `restore-failure.ts`
     *（记录失败 + client_log + 4s 去重 + 三个按钮的 toast；可单测 ✓）
     */
    private _notifyRestoreFailure(
        kind: string,
        error: unknown,
        retry?: () => void,
        fallback?: () => void,
        quietToast = false,
    ): void {
        notifyRestoreFailure(kind, error, {
            toast: (level, text, actions, detail) => {
                this.toast(level, text, actions as ToastAction[], detail);
            },
            sendLog: (text) => {
                this.send('client_log', { text, level: 'warning' });
            },
            record: (key, name, err) => {
                recordClientFailure(key, name, err);
            },
            warn: (message) => console.warn(message),
            copy: (text) => {
                if (copyText(text)) {
                    try { this.toast('info', appT('已复制错误信息')); } catch { /* ignore */ }
                }
            },
        }, { retry, fallback, quietToast });
    }

    /** 构造本地图表页（必须先 loadLocalChart bundle ✓） */
    private _newLocalChartPage(
            options: LocalChartPageOptions): LocalChartPage {
        const ctor = localChartConstructor();
        if (!ctor) throw new Error('本地图表组件尚未加载');
        return new ctor(options);
    }

    /** 本地图表页实例（按页签 id ✓） */
    private _localPageById(id: string): LocalChartPage | null {
        if (!id) return null;
        const page = this.pages.get(id);
        return page instanceof LocalChartPage ? page : null;
    }

    /** 本地图表页实例（按补丁里的 CSV 名路由 ✓） */
    private _localPagesFor(name: string): LocalChartPage[] {
        const all = [...this.pages.values()].filter(
            (page): page is LocalChartPage => page instanceof LocalChartPage);
        const exact = all.filter((page) => name
            && page.cellNames.includes(name));
        if (exact.length) return exact;
        // 名字对不上（空白页 / 旧补丁）→ 只有一个页面时退回它 ✓
        // （多开时不乱画到别的页面上 ✗）
        return all.length === 1 ? all : [];
    }

    private _createLocalChart(name = ''): string {
        if (!localChartConstructor()) {
            this._whenLocalChartReady(() => this._createLocalChart(name));
            return '';
        }
        if (this.tabs.size >= MAX_CHART_TABS + 1) {
            this.toast('warning',
                `最多同时打开 ${MAX_CHART_TABS} 个图表，请先关掉一些`);
            return '';
        }
        // ★ 编号 = 当前真正打开的本地图表里**最小的空闲序号**（1 起）：
        //   关掉全部本地图表后再新建，还是「本地图表1」（不再是 4 号 ✗）；
        //   「指标和策略」卡片打开的图表页（`tv:` / 带 `tvKey`）**不参与编号** ✓
        const seq = this._nextLocalChartSeq();
        const id = `local:${seq}`;
        const label = `本地图表${seq}`;
        // ⚠ App/AccountDock 在**构造期间**就会发 `account` 命令；这时闭包里的
        //   `page` 还在 TDZ（`Cannot access 'page' before initialization` ✗）。
        //   用 ref + 函数取当前数据名，构造完再赋值 ✓
        let pageRef: LocalChartPage | null = null;
        const currentSymbol = () => pageRef?.symbol || name;
        const page = this._newLocalChartPage({
            symbol: name || '',
            pageId: id,                     // ★ 补丁按页路由（多开本地图表 ✓）
            theme: this._themeArg(),
            // 编辑器打开时问一次：LSP 就绪就用，否则静默降级 ✓
            lsp: () => this.lspInfo || undefined,
            cycle: 60,
            onCycleChange: () => undefined,      // 周期固定，禁用 ✓
            onChartTypeChange: (kind) => pageRef?.setChartType(kind),
            onIndicatorMenu: () => this.send('indicator_menu', {
                symbol: pageRef?.symbolForCell(pageRef.activeCellIndex)
                    || currentSymbol(), local: true,
            }),
            onCommand: (cmd, payload) => {
                // ★ 持仓 / 委托行右键（平 / 反手 / 全平 / 撤单）走的是真实
                //   交易通道的命令名（`position_action` / `order_action`）→
                //   本地图表必须转到 `local_account_action`，否则后端按
                //   真实账户处理 → 提示"交易未启用"（用户 2026-11-21 ✗）
                const localCmd = cmd === 'add_indicator'
                    ? 'local_add_indicator'
                    : (cmd === 'remove_indicator'
                        ? 'local_remove_indicator'
                        : (cmd === 'account_action'
                            || cmd === 'position_action'
                            || cmd === 'order_action'
                            ? 'local_account_action'
                            : (cmd === 'account' ? 'local_account' : cmd)));
                const body = (payload || {}) as Record<string, unknown>;
                const cell = Number(body.cell ?? pageRef?.activeCellIndex ?? 0);
                // ★ 指标命令按**格**取数据名：格 2 的 MA 不能用格 1 的 CSV 算
                //   （旧代码取 page.symbol，多布局下永远是第一格 ✗）
                const cellSymbol = pageRef?.symbolForCell(cell) || '';
                const indicatorCmd = cmd === 'add_indicator'
                    || cmd === 'remove_indicator';
                this.send(localCmd, {
                    ...body,
                    symbol: (indicatorCmd && cellSymbol)
                        ? cellSymbol : (body.symbol || currentSymbol()),
                    cell,
                    local: true,
                    // ★ 本页的页签 id：后端按「页 + 格」存指标 / 策略
                    //   （多开时两份副本加载同一份 CSV 也各自独立 ✓）
                    page: id,
                });
            },
            onAddIndicator: (key, params) => {
                const cell = pageRef?.activeCellIndex ?? 0;
                this.send('local_add_indicator', {
                    symbol: pageRef?.symbolForCell(cell) || currentSymbol(),
                    key, params: params || {},
                    cell,
                    local: true,
                    page: id,
                });
            },
            onToast: (level, text) => this.toast(level, text),
            onOpenLogin: (kind) => this.openLogin(kind as LoginKind),
            onAiAnalyze: (request) => this.analyzeChartWithPi(request),
            onOpenPiAssistant: (path, line) => this.openPiAssistantDefault(path, line),
            onOpenPiFloat: () => this.openPiFloat(),
            favorites: this.favorites,
            strategyFavorites: this.strategyFavorites,
            onStrategy: (path, mode) => this.openStrategyLab(path, mode),
            onTicketAll: (visible, cells) =>
                this._rememberTicket(visible, cells, id),
            ticketVisibleOf: () => this.ticketsOn,
        });
        pageRef = page;
        page.element.style.display = 'none';
        this.stack.appendChild(page.element);
        this.pages.set(id, page);
        if (this.watchRows.length) page.setWatchRows(this.watchRows);
        (page as unknown as {
            setChartConfig?: (values: Record<string, unknown>) => void;
        }).setChartConfig?.({ ...this.settingsValues });
        this._addTab({ id, label, kind: 'local' });
        this.activate(id);
        if (name) this.home?.recordRecent(name, name, 'local');
        page.applyTheme(this._themeArg());
        page.setSettings({ ...this.settingsValues });
        // ★ A2：跨 tab（不同周期）联动：可视时间区间变化 → 广播给其它图表 ✓
        page.onRangeChange = (from, to) => this._broadcastRange(id, from, to);
        // ★ 先要数据（K 线），其余延后（和实时图表一致 ✓ v1.3.7-67）
        this.send('local_list', {});
        this.send('local_account', { symbol: name });
        if (name) this.send('local_load', { name, cell: 0, page: id });
        this._deferCommands([
            ['layouts', { local: true }, 0],
            ['favorites', {}, 200],
            ['templates', {}, 320],
            ['info_symbol_events', { symbol: name, page: id }, 480],
        ]);
        return id;
    }

    // ------------------------------------------------------------- strategy lab
    /** 编辑器「策略回测 / 参数优化」→ 独立策略 Tab（原本地图表保留）✓ */
    openStrategyLab(path: string,
                    mode: 'backtest' | 'optimize' = 'backtest'): string {
        const file = String(path || '');
        if (!file) return '';
        for (const page of this.strategyPages.values()) {
            if (page.file === file && page.mode === mode) {
                this.activate(page.id);
                return page.id;
            }
        }
        const pendingKey = `${mode}|${file}`;
        const pendingId = this._pendingStrategyLabs.get(pendingKey);
        if (pendingId) return pendingId;
        const id = `strategy:${mode}:${++this.strategySeq}`;
        // ★ 策略回测 / 优化的「原本地图表」：优先当前本地图表页，
        //   否则取任意一个（本地图表可多开 → 不再写死 `local:new` ✗）
        const anyLocal = [...this.tabs.values()].find(
            (tab) => tab.kind === 'local');
        const source = this.activeId.startsWith('local:')
            ? this.activeId
            : (anyLocal ? anyLocal.id : this.activeId);
        const name = file.replace(/^.*[\\/]/, '').replace(/\.py$/i, '') || '策略';
        const createPage = (bundle: StrategyBundle): void => {
            const StrategyLabPageCtor = bundle.StrategyLabPage;
            const page = new StrategyLabPageCtor({
                id, file, mode, theme: this._themeArg(), sourceId: source,
                // ★ 「图表字体大小」设置已删除：字号用默认 13
                //   （整体放大靠「界面缩放」→ 所有像素一起缩放 ✓ 用户 2026-12-08）
                fontSize: 13,
                crosshairColor: String(
                    this.settingsValues.chart_color_crosshair || ''),
                onCommand: (cmd, payload) => this.send(cmd, {
                    ...(payload || {}), id,
                }),
                onExit: () => this.closeTab(id),
                onToast: (level, text) => this.toast(level, text),
                onWriteParams: (params) => {
                    const sourcePage = this.pages.get(source);
                    if (sourcePage instanceof LocalChartPage) {
                        sourcePage.openEditor();
                        sourcePage.editorPanel?.applyParams(file, params);
                    } else {
                        this.toast('warning', '找不到原本地图表编辑器');
                    }
                },
            }) as unknown as StrategyLabPage;
            page.hide();
            this.strategyPages.set(id, page);
            this.strategySources.set(id, source);
            this.pages.set(id, page);
            this.stack.appendChild(page.element);
            this._addTab({
                id,
                label: `${mode === 'optimize' ? '优化' : '回测'}: ${name}`,
                kind: 'strategy',
            });
            this.activate(id);
            this.send('strategy_start', { id, file, mode });
        };
        const cached = cachedPageBundle<StrategyBundle>('DeskStrategyBundle');
        if (cached) {
            createPage(cached);
            return id;
        }
        // 第 7 项：策略页面懒加载（首次点「回测 / 优化」才下载）
        this._pendingStrategyLabs.set(pendingKey, id);
        ensurePhase7EnDict().catch(() => null)
            .then(() => loadPageBundle<StrategyBundle>(
                'strategy', 'desk-strategy.js', 'DeskStrategyBundle'))
            .then((bundle) => {
                this._pendingStrategyLabs.delete(pendingKey);
                createPage(bundle);
            })
            .catch((error) => {
                this._pendingStrategyLabs.delete(pendingKey);
                this.toast('error', `策略页面加载失败：${String(error)}`);
            });
        return id;
    }

    closeTab(id: string, skipPrompt = false): void {
        if (id === HOME_TAB_ID) return;       // 首页固定，不可关闭 ✓
        const sourceTab = this.strategySources.get(id) || '';
        const page = this.pages.get(id);
        const closingTab = this.tabs.get(id);
        if (!skipPrompt && this._workspaceReady && closingTab
                && (closingTab.kind === 'chart'
                    || closingTab.kind === 'local')
                && this._tabWorkspaceDirty(id)) {
            const saved = this._workspaceTabSigs.has(id);
            const tabLabel = translateUiText(String(closingTab.label || ''));
            const message = saved
                ? appT('「{label}」有未保存的工作区修改。关闭后本次修改将丢失（下次恢复到上次保存版本）。继续关闭？',
                    { label: tabLabel })
                : appT('「{label}」还没有保存到工作区（下次启动不会自动恢复）。'
                    + '想保留可先右键「保存当前布局」。继续关闭？',
                    { label: tabLabel });
            void uiConfirm(message, { danger: true }).then((ok) => {
                if (ok) this.closeTab(id, true);
            });
            return;
        }
        // ★ 任何一页的销毁逻辑抛错都**不能**阻止删页签 / 摘 DOM
        //   （用户 2026-11-08：新建的左右布局图表页关不掉 ✗）
        try {
            // ★ 关页 → 后端退订这一页所有格的买卖盘（省 5 档订阅 ✓）
            if (page instanceof ChartPage || page instanceof LocalChartPage) {
                this.send('book_watch', { page: id, clear: true });
                // ★ 关图表 → 把「右侧栏开着哪一页」存下来（下次打开恢复 ✓）
                try {
                    (page as unknown as { saveSidePanel?: () => void })
                        .saveSidePanel?.();
                } catch { /* ignore */ }
            }
            if (page instanceof ChartPage) {
                // ★ 关页必须**无论 destroy 成功与否**都摘掉 DOM（用户 2026-11-08：
                //   新建的图表页关不掉，留一个空白页挡住其它页 ✗）
                try {
                    page.destroy();
                } catch (error) {
                    console.warn('[desk] 图表页销毁失败', error);
                }
                // ★ 同一合约开多页时，关掉其中一页**不能**让后端把订阅退掉
                //   （否则剩下那一页直接停更 ✗）
                const stillUsed = [...this.pages.entries()].some(
                    ([key, other]) => key !== id
                        && other instanceof ChartPage
                        && other.symbol === page.symbol);
                if (!stillUsed) {
                    this.send('close_chart', { symbol: page.symbol });
                }
            } else if (page instanceof LocalChartPage) {
                try {
                    page.destroy();
                } catch (error) {
                    console.warn('[desk] 本地图表销毁失败', error);
                }
            } else if (this.strategyPages.get(id) === page) {
                this.send('strategy_cancel', { id });
                (page as StrategyLabPage).destroy();
                this.strategyPages.delete(id);
                this.strategySources.delete(id);
                // ★ 关掉回测 / 优化页 → 编辑器里的「策略回测 / 参数优化」要能再点 ✓
                this._refreshEditors();
            } else if (this.settingsPage === page) {
                this.settingsPage = null;
                this.settingsButton?.classList.remove('on');
            } else if (id === LOG_TAB_ID) {
                this.logPage = null;          // 关掉后重新打开会带最新缓冲 ✓
            } else if (id === WORKSPACE_TAB_ID) {
                this.workspacePage = null;
            } else if (id === REPLAY_LAB_TAB_ID) {
                this.replayLabPage = null;
            } else if (id === ALERT_CENTER_TAB_ID) {
                this.alertCenter = null;
            } else if (id === WORKBENCH_TAB_ID) {
                this.workbenchPage = null;
            } else if (id === RESEARCH_TAB_ID) {
                this.researchPage = null;
            } else if (id === LAB_TAB_ID) {
                this.labPage = null;
            } else if (id === DATAHUB_TAB_ID) {
                this.datahubPage = null;
            } else if (id === OPS_TAB_ID) {
                this.opsPage = null;
            } else if (id === INFO_TAB_ID) {
                this.infoPage = null;
            } else if (id === SCREENER_TAB_ID) {
                this.screenerPage = null;
            } else if (id === SYMBOL_INFO_TAB_ID) {
                this.symbolInfoPage = null;
            } else if (this.modulePanelPages.has(id)) {
                try { this.modulePanelPages.get(id)?.destroy(); }
                catch { /* ignore */ }
                this.modulePanelPages.delete(id);
            } else if (id === QUOTE_TAB_ID) {
                this.quoteRequested = false;
                this.quotePage = null;
                this.pendingQuoteActions = [];
                this.preview?.hide();
                this.preview?.element.remove();
                this.preview = null;
            }
        } catch (error) {
            console.warn('[desk] 关页出错（已强制清理）', id, error);
        }
        for (const [url, tabId] of [...this.webTabs]) {
            if (tabId === id) this.webTabs.delete(url);
        }
        page?.element.remove();
        this.pages.delete(id);
        this.tabs.delete(id);
        this.deferredChartPatches.delete(id);
        this.modulePendingResults.delete(id);
        this.buttons.get(id)?.remove();
        this.buttons.delete(id);
        if (this.localCellsSyncedId === id) {
            // 关的是正在同步的本地图表页 → 通知后端清掉「第几格 → CSV」
            // （否则关完页后残留的格子映射会把补丁推到别的页 ✗）
            this.localCellsSyncedId = '';
            this.send('local_cells', { page: id, closed: true, cells: [] });
        }
        this.workspacePage?.refresh();          // 图表工作台列表跟着刷新 ✓
        if (this.activeId !== id) return;
        if (sourceTab && this.tabs.has(sourceTab)) {
            this.activate(sourceTab);
            return;
        }
        // ★ 关掉的是**当前页** → 跳它的「后一个」；它是最后一个就跳「前一个」
        //   （以前一律回首页，用户抱怨关一个就跑去首页 ✗）
        const order = [...this.tabs.keys()];
        const index = order.indexOf(id);
        const neighbour = order[index + 1] || order[index - 1] || '';
        if (neighbour && neighbour !== HOME_TAB_ID) {
            this.activate(neighbour);
            return;
        }
        if (this.tabs.has(HOME_TAB_ID)) {
            this.activate(HOME_TAB_ID);
            return;
        }
        const fallback = [...this.tabs.keys()].pop();
        if (fallback) this.activate(fallback);
        // ★ 所有页面都关掉了 → 回首页（没打开就直接打开 ✓）
        //   以前会再新建一个本地图表（关了图表 1 又出来图表 2 ✗）
        else this.openHome();
    }

    /** 当前已打开图表的合约（含多布局各格）—— WS scope 保底用 ✓ */
    private _openChartSymbols(): string[] {
        const symbols = new Set<string>();
        for (const page of this.pages.values()) {
            if (!(page instanceof ChartPage)) continue;
            if (page.symbol) symbols.add(page.symbol);
            const cells = (page as unknown as {
                cellSymbols?: string[];
            }).cellSymbols;
            if (Array.isArray(cells)) {
                for (const item of cells) {
                    if (item) symbols.add(String(item));
                }
            }
        }
        return [...symbols];
    }

    activate(id: string): void {
        if (!this.tabs.has(id)) return;
        closeMenu();
        if (id !== QUOTE_TAB_ID) this.preview?.hide();
        // ★ 离开报价页 → 可见范围为空 → 后端把股票订阅全退掉
        //   （富途正股额度只有 100，不退就会越滚越多 ✗）
        if (this.activeId === QUOTE_TAB_ID && id !== QUOTE_TAB_ID) {
            this._visibleKeys = [];
            this.send('visible', { keys: [], hidden: true });
        }
        this.activeId = id;
        const activatedPage = this.pages.get(id);
        if (activatedPage instanceof ChartPage) this._lastChartTabId = id;
        for (const [key, button] of this.buttons) {
            button.classList.toggle('on', key === id);
        }
        this._scrollTabIntoView(this.buttons.get(id));
        // 图表页：如果还没画过日历圆点 → 补一次（页面早开、日历后到 ✓）
        this._ensureCalendarForPage(id);
        // ★ 同一合约开多页时，后端补丁只喂**激活页**（见 `_chartPageFor`）→
        //   切过去要补一次快照，否则那一页是空的 / 停在旧数据上（用户实测 ✗）
        // ★ 不再「重开一次」兜底：同合约的行情补丁现在会**广播给每一页**
        //   （见 `_chartPagesFor`），不需要每次切页都重发 `open_chart`
        //   —— 以前那招会反复用**短帧**覆盖图表，表现为 K 线闪一下又没了 ✗
        // ★ 切到某一页（重新打开实时图表 / 本地图表）→ 它的编辑器补连 LSP
        //   （用户实测 2026-11-18：除第一个编辑器外都是「LSP 未启用」✗）
        try {
            const panel = (this.pages.get(id) as unknown as {
                editorPanel?: EditorPanelLike;
            } | undefined)?.editorPanel;
            panel?.refreshLsp?.(true);
        } catch { /* ignore */ }
        for (const [key, page] of this.pages) {
            if (key === SETTINGS_TAB_ID) {
                page.element.style.display = key === id ? 'flex' : 'none';
                continue;
            }
            try {
                const view = page as unknown as {
                    show: () => void; hide: () => void;
                };
                if (key === id) view.show();
                else view.hide();
            } catch (error) {
                // 某一页 show/hide 抛错不能连累其它页（否则会“压住”界面 ✗）
                console.warn('[desk] 页面显隐失败', key, error);
                // ★ 页面没有实现 show/hide（如筛选器）时：激活页必须恢复显示，
                //   隐藏页才设 display:none；以前激活页 catch 后仍停在 none → 空白 ✗
                page.element.style.display = key === id ? '' : 'none';
            }
        }
        // ★ 上报"哪些页面可见"：首页 / 报价页没打开时后端**不拉报价**
        //   （实盘 query_quotes 可能卡几秒，后台空转会把界面拖住 ✓）
        this._sendUiState();
        this._syncChartNotifyDnd();
        // ★ 首页可见性：不可见时后端停止刷新 home；避免离线时加载 ✓
        const homeVisible = id === HOME_TAB_ID;
        if (homeVisible !== this.homeActive) {
            this.homeActive = homeVisible;
            if (this.initialRouted) {
                this.send('home', { active: homeVisible });
            }
        }
        // ★ 用户要求（2026-11-21）：打开首页 / 从其它页面切回首页 → **刷新一次**
        //   事件日历；点右上角 ⟳ 也刷新；其它情况（后台节拍 / 补丁推送）不刷新 ✓
        if (id === HOME_TAB_ID) {
            this.send('home_calendar', {});
            // ★ 首页「布局」面板：进入首页时刷新本地 / 实时两份已保存布局 ✓
            this.send('layouts', { local: true });
            this.send('layouts', { local: false });
        }
        const page = this.pages.get(id);
        // 图表 / 本地图表 / PI 页都实现了 resize() → 切页时重新量一次 ✓
        const resizePage = (page as unknown as { resize?: () => void } | null)
            ?.resize;
        if (typeof resizePage === 'function') {
            try { resizePage.call(page); } catch { /* ignore */ }
        }
        // ★ 隐藏期间积压的 K 线 / 指标补丁 → 只在切回这一页时渲染 ✓
        this._flushDeferredChartPatches(id);
        // ★ 多开本地图表：切到某一页时把「第几格 → 哪个 CSV」报给后端，
        //   否则策略线 / 回放补丁会按上一页的格号推 ✗
        if (page instanceof LocalChartPage && this.localCellsSyncedId !== id) {
            this.localCellsSyncedId = id;
            // ★ 只是切页：页面 DOM / 图表都还在 → 后端只需更新「活动页 +
            //   格映射」，**不要重算并重发整份指标**（10000 根 × 多条线
            //   setData 会让切页卡 3~4s ✗ 用户 2026-12-26）
            this.send('local_cells', {
                page: id,
                cells: page.cellNames.filter((name) => !!name),
                activate: true,
            });
        }
    }

    /** 上报当前激活页 / 可见范围 / 窗口是否隐藏（ui_state）✓ */
    private _sendUiState(): void {
        const id = this.activeId;
        const activePage = this.pages.get(id);
        this.send('ui_state', {
            home: id === HOME_TAB_ID,
            quote: id === QUOTE_TAB_ID,
            chart: (this.tabs.get(id) || {} as { kind?: string }).kind === 'chart',
            // ★ P0-4：让后端只对激活页高频刷新，隐藏 tab 降频（2s）✓
            page: id,
            symbol: activePage instanceof ChartPage ? activePage.symbol : '',
            // ★ 第 5 项：WS 客户端订阅 scope（打开页 / 可见行情 keys / 打开合约）✓
            pages: [...this.tabs.keys()],
            keys: id === QUOTE_TAB_ID ? [...this._visibleKeys] : [],
            symbols: this._openChartSymbols(),
            // ★ 能力上报：支持 kline 补丁 `cells=[...]` 多格落位 ✓
            caps: ['kline.cells'],
            // ★ P1-5：窗口隐藏 / 最小化时后端暂停高频刷新 ✓
            hidden: this.windowHidden,
        });
    }

    // ------------------------------------------------------------- quote page
    /** 左键气泡（首页 / 报价页共用；按需创建，**不**建报价页 ✓） */
    private _ensurePreview(): void {
        if (this.preview || this.previewLoading) return;
        this.previewLoading = true;
        void loadSymbolPreviewBundle().then((bundle) => {
            this.previewLoading = false;
            if (this.preview) return;
            const SymbolPreview = bundle.SymbolPreview;
            const preview = new SymbolPreview((symbol) => {
                this.openSymbolRouted(symbol);
            });
            this.preview = preview;
            this.root.appendChild(preview.element);
            const pending = this.pendingPreviewShow;
            this.pendingPreviewShow = null;
            if (pending) {
                preview.show(pending.data, pending.x, pending.y);
            }
        }).catch(() => { this.previewLoading = false; });
    }

    /** 行情报价 / 右键「加入自选」→ 加进某个分组（自选 / 自建分组 ✓） */
    addToWatchGroup(groupId: string, symbol: string): void {
        if (!symbol || !groupId) return;
        addToGroup(groupId, symbol);
        this.home?.refreshWatch();
        // 让后端补这些合约的报价（首页自选行才有价 ✓）
        const symbols = new Set<string>();
        for (const group of writableGroups()) {
            for (const item of groupSymbols(group.id)) symbols.add(item);
        }
        this._syncHomeSymbols();
        this.toast('success', `已加入自选：${symbol}`);
    }

    /** 把后端自选行情行分发给所有图表页的右侧「自选」面板 ✓ */
    private _pushWatchRows(rows: Array<Record<string, unknown>>): void {
        if (!Array.isArray(rows) || !rows.length) return;
        const map = new Map<string, Record<string, unknown>>();
        for (const row of this.watchRows) {
            const symbol = String(row?.symbol || '');
            if (symbol) map.set(symbol, row);
        }
        for (const row of rows) {
            if (!row || typeof row !== 'object') continue;
            const symbol = String(row.symbol || '');
            if (!symbol) continue;
            map.set(symbol, { ...(map.get(symbol) || {}), ...row, symbol });
        }
        this.watchRows = [...map.values()];
        for (const page of this.pages.values()) {
            if (page instanceof ChartPage || page instanceof LocalChartPage) {
                (page as unknown as {
                    setWatchRows?: (list: Array<Record<string, unknown>>) => void;
                }).setWatchRows?.(this.watchRows);
            }
        }
    }

    /**
     * 收藏 / 各分组里**真正需要在线行情**的合约（去掉本地 CSV 裸名）✓
     *
     * 本地数据只在本地图表读取，不订阅在线报价 / 不请求迷你图。
     */
    private _onlineHomeSymbols(): string[] {
        const symbols = new Set<string>();
        const add = (value: unknown): void => {
            const text = String(value || '').trim();
            if (!text) return;
            const item = watchItemOf(text);
            if (item.source !== 'online') return;
            if (this.localDataNames.has(text)) return;
            symbols.add(text);
        };
        for (const item of watchFavorites()) add(item);
        for (const item of watchLocalFavorites()) add(item);
        for (const group of writableGroups()) {
            for (const item of groupSymbols(group.id)) add(item);
        }
        return [...symbols];
    }

    /**
     * 把「收藏 + 各分组手动加入」的合约同步给后端 ✓
     *
     * 后端会把它们并进首页自选，**每 2 秒跟着刷新**（迷你图 / 自选行实时 ✓）
     */
    private _syncHomeSymbols(): void {
        this.send('home_symbols', { symbols: this._onlineHomeSymbols() });
        this.send('watch_set', watchSnapshot());     // ★ 顺便落盘 ✓
    }

    private _createQuotePage(bundle: QuotePageBundle): QuotePageInstance {
        const QuotePage = bundle.QuotePage;
        const page = new QuotePage({
            favorites: watchFavorites(),
            onToggleFavorite: (symbol) => {
                toggleWatchFavorite(symbol);
                this.home?.refreshWatch();
                this._syncHomeSymbols();
                return watchFavorites();
            },
            onRowClick: (key, row, at) => this.send('row_click', {
                symbol: key, name: row?.name, x: at.x, y: at.y,
            }),
            onRowDoubleClick: (key, row) => {
                this.openSymbolRouted(String(key), String(row?.name || ''));
            },
            onRowContext: (key, row, event) => this.send('context_menu', {
                symbol: key, name: row?.name,
                x: Math.round(event.clientX), y: Math.round(event.clientY),
            }),
            onFilterChange: (filter) => {
                // 换交易所 / 换类型 → 旧的那批股票立刻退订 ✓
                this._visibleKeys = [];
                this.send('visible', { keys: [], hidden: true });
                this.send('filter', filter);
            },
            onVisibleChange: (keys) => {
                this._visibleKeys = Array.isArray(keys)
                    ? keys.map((item) => String(item)) : [];
                this.send('visible', { keys });
            },
            onRefresh: () => this.send('reload_contracts', {}),
            onExportEmpty: () => this.toast('warning', '当前列表没有数据'),
            onGlobalSearch: (text) => this.send('symbol_search', { text }),
            onOpenScreener: (filter) => this.openScreener({
                market: filter?.market || '',
                type: filter?.type || '',
                exchange: filter?.exchange || '',
                symbols: Array.isArray(filter?.symbols)
                    ? filter.symbols : [],
            }),
            onTickerSetting: (key, value) => this.send('set_setting', {
                key, value,
            }),
            onTickerRefresh: () => this.send('ticker_refresh', {}),
            onOpenSymbol: (symbol, name) => {
                this.openSymbolRouted(symbol, name || '');
            },
            onExportHistory: () => this.send('exports', {}),
            onOpenExport: (path, folder) => this.send('open_export', {
                path, folder: !!folder,
            }),
            onExportRemove: (path) => this.send('export_remove', { path }),
            onExportRemoveMissing: () => this.send(
                'export_remove', { missing_only: true }),
            onExportClear: () => this.send('exports_clear', {}),
            onExportCsv: (filename, text) => {
                this.send('export_csv', { name: filename, text });
                return true;
            },
            onScreenshot: (dataUrl, name) => {
                this.send('screenshot', { dataUrl, name });
            },
            onSendToPi: (text) => {
                const page = this.openPiWorkspace();
                const panel = page.editorPanel as unknown as {
                    sendPiPrompt?: (text: string) => void;
                };
                panel.sendPiPrompt?.(text);
                this.toast('info', '已把热力图内容发给 PI 助手');
            },
            onToast: (level, text) => this.toast(level, text),
            batchGroups: () => writableGroups().map((group) => ({
                id: group.id,
                label: String((group as unknown as { label?: string }).label
                    || (group as unknown as { name?: string }).name
                    || group.id),
            })),
            onBatchFavorite: (symbols) => {
                let added = 0;
                for (const symbol of symbols) {
                    if (!isFavorite(symbol)) {
                        toggleWatchFavorite(symbol);
                        added += 1;
                    }
                }
                this.home?.refreshWatch();
                this._syncHomeSymbols();
                this.quotePage?.setFavorites(watchFavorites());
                this.toast('success',
                    added ? `已加入自选 ${added} 个` : '所选标的都已在自选里');
            },
            onBatchAddGroup: (groupId, symbols) => {
                let added = 0;
                for (const symbol of symbols) {
                    if (addToGroup(groupId, symbol)) added += 1;
                }
                this.home?.refreshWatch();
                this._syncHomeSymbols();
                this.toast('success', `已加入分组 ${added} 个`);
            },
            onRerunScreener: (spec) => this.rerunScreener(spec),
            onBatchUnfavorite: (symbols) => {
                let removed = 0;
                for (const symbol of symbols) {
                    if (isFavorite(symbol)) {
                        toggleWatchFavorite(symbol);
                        removed += 1;
                    }
                }
                this.home?.refreshWatch();
                this._syncHomeSymbols();
                this.quotePage?.setFavorites(watchFavorites());
                this.toast('info',
                    removed ? `已从自选移除 ${removed} 个` : '所选标的都不在自选里');
            },
            onBatchRemoveGroup: (groupId, symbols) => {
                let removed = 0;
                for (const symbol of symbols) {
                    if (removeFromGroup(groupId, symbol)) removed += 1;
                }
                this.home?.refreshWatch();
                this._syncHomeSymbols();
                this.quotePage?.setFavorites(watchFavorites());
                this.toast('info', `已从分组移除 ${removed} 个`);
            },
            onAddAlert: (_symbol, payload) => {
                this.send('add_alert', payload);
            },
            onHeatmapStateChange: (state) => {
                this.send('set_setting', {
                    key: 'quote_heatmap_state', value: state,
                });
            },
            onHeatmapViewsChange: (views) => {
                this.send('set_setting', {
                    key: 'quote_heatmap_views', value: views,
                });
            },
            onHeatmapSettingChange: (key, value) => {
                this.send('set_setting', { key, value });
            },
            onFocusAuditLog: (record, activate) => {
                this.focusAuditLogInRail(
                    record, activate === true);
            },
            onAlertLogUpdate: (log) => {
                this.alertLogCache = log;
                this.quotePage?.setAlertLog(log);
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as unknown as {
                            setAlertLog?: (rows: Array<
                                Record<string, unknown>>) => void;
                        }).setAlertLog?.(log);
                    }
                }
            },
            onHeatmapChange: (payload) => {
                this.send('quote_heatmap', payload);
            },
            onHeatmapSourcesRefresh: (market, probe) => {
                this.send('heatmap_sources', {
                    market, probe: probe === true,
                });
            },
            onHeatmapAudit: (payload) => {
                this.send('heatmap_audit', payload);
            },
        });
        page.element.classList.add('on');
        this.stack.appendChild(page.element);
        this.pages.set(QUOTE_TAB_ID, page);
        this.quotePage = page;
        page.setSettings?.({ ...this.settingsValues });
        page.setAlertLog(this.alertLogCache);
        page.applyTheme(this._themeArg());          // ★ 报价页后建也要跟主题 ✓
        // 左键气泡（挂在 root 上：切换 tab 也保留倒计时 ✓）
        this._ensurePreview();
        if (this.quoteFirstOpenAt > 0) {
            recordClientPhase('quote_first_open',
                Date.now() - this.quoteFirstOpenAt);
            this.quoteFirstOpenAt = 0;
        }
        recordClientPhase('boot_to_quote_ready',
            Date.now() - this.bootStartedAt);
        return page;
    }

    private _rememberNames(rows: Array<Record<string, unknown>> | undefined):
        void {
        for (const row of rows || []) {
            const symbol = String(row?.symbol || '');
            const name = String(row?.name || '').trim();
            if (symbol && name) this.symbolNames.set(symbol, name);
        }
        // 已打开的实时图表也刷新一次水印（名称可能刚到 ✓）
        this.pages.forEach((page) => {
            if (page instanceof ChartPage) {
                (page as unknown as { refreshWatermark?: () => void })
                    .refreshWatermark?.();
            }
        });
    }

    // ------------------------------------------------------------- patches
    /** 本地多格布局异步建格期间的补丁队列（建完按原顺序重放 ✓） */
    private _localLayoutQueue: Array<Record<string, any>> | null = null;

    private _shouldBufferForLocalLayout(patch: Record<string, any>): boolean {
        const kind = String(patch?.type || '');
        if (kind === 'layout' || kind === 'switch_symbol') {
            return !!patch.local;
        }
        return kind === 'local_kline' || kind === 'local_indicator'
            || kind === 'local_account' || kind === 'local_alerts'
            || kind === 'local_data';
    }

    /** Single entry point used by every backend (`window.__desk.applyPatch`). */
    applyPatch(patch: Record<string, any>): void {
        if (!patch || typeof patch !== 'object') return;
        if (this._localLayoutQueue && this._shouldBufferForLocalLayout(patch)) {
            this._localLayoutQueue.push(patch);
            return;
        }
        switch (patch.type) {
            case 'boot':
                this.autoHome = !!patch.home;
                // 编辑器要的 jedi LSP：启动时就拉起来（幂等、几十毫秒 ✓）
                this.send('lsp_start', {});
                if (patch.theme) this.applyTheme(patch.theme);
                // ★ 版本号来自后端（`minibt.__version__`）：
                //   以前前端写死 `1.3.3`（实际 1.4.0 ✗，用户 2026-12-08）
                if (patch.version) {
                    this.version = String(patch.version);
                    this.settingsPage?.setVersion(this.version);
                }
                if (patch.markets) {
                    this.markets = {
                        futures: !!patch.markets.futures,
                        stocks: !!patch.markets.stocks,
                        crypto: !!patch.markets.crypto,
                        crypto_detail: patch.markets.crypto_detail || {},
                        ctp: !!patch.markets.ctp,
                        xtp: !!patch.markets.xtp,
                        offline: !!patch.markets.offline,
                        no_service: !!patch.markets.no_service,
                    };
                    this.home?.setMarkets(this.markets);
                }
                // ★ title 是**窗口 / 浏览器标题**，不再拿来改「行情报价」
                //   页签（用户要求：标题栏 = minibt桌面端，页签仍是行情报价 ✓）
                if (patch.title) this._applyDocumentTitle(String(patch.title));
                this._routeInitial();
                // ★ 上一会话的本地 / 实时图表工作区（等后端会话页建完再补状态）
                window.setTimeout(() => this._restoreWorkspace(), 900);
                // ★ 启动动画收尾：boot 补丁 = 后端已就绪 + 首页已选好 →
                //   下一帧淡出 `#desk-splash`（别关早了留白 ✗）
                this._dismissSplash();
                this._schedulePrefetch();
                break;
            case 'session':
                this._restoreSession(patch);
                break;
            case 'workspace':
                // ★ 后端已按行情源过滤（未登录的加密货币 / 股票页不注入）✓
                (window as unknown as {
                    __deskWorkspace?: Record<string, unknown>;
                }).__deskWorkspace = {
                    tabs: Array.isArray(patch.tabs) ? patch.tabs : [],
                    at: patch.at,
                    active: typeof patch.active === 'string' ? patch.active : '',
                    piOpen: patch.piOpen === true,
                };
                break;
            case 'markets': {
                // 登录成功 / 断线 → 数据源状态、首页、菜单立刻更新 ✓
                const markets = patch.markets || {};
                this.markets = {
                    futures: !!markets.futures,
                    stocks: !!markets.stocks,
                    crypto: !!markets.crypto,
                    crypto_detail: markets.crypto_detail || {},
                    ctp: !!markets.ctp,
                    xtp: !!markets.xtp,
                    offline: !!markets.offline,
                    no_service: !!markets.no_service,
                };
                this.home?.setMarkets(this.markets);
                this._setStatus();
                break;
            }
            case 'open_login': {
                // 行情源重连失败 / 缺凭据：打开对应登录 tab 并高亮错误 ✓
                const kind = ((patch.kind === 'stocks'
                    || patch.kind === 'crypto' || patch.kind === 'ctp'
                    || patch.kind === 'xtp')
                    ? patch.kind : 'futures') as LoginKind;
                this.openLogin(kind, null, {
                    kind,
                    error: backendText(patch as BackendMessagePatch, 'error',
                        '行情源连接失败，请重新连接'),
                    retry_at: Number(patch.retry_at) || undefined,
                });
                break;
            }
            case 'login': {
                // ★ 只在登录框**开着**时更新它（别被后台补丁弹出来 ✗）
                const dialog = this.login;
                if (!dialog) break;
                dialog.setTheme(this.theme);
                const kind = ((patch.kind === 'stocks'
                    || patch.kind === 'crypto' || patch.kind === 'ctp'
                    || patch.kind === 'xtp')
                    ? patch.kind : 'futures') as LoginKind;
                if (patch.saved) {
                    const saved = patch.saved as Record<string, any>;
                    if (Object.keys(saved).length) {
                        this.loginCache[kind] = { ...saved };
                    }
                    dialog.setSaved(kind, saved);
                }
                else dialog.setState({
                    ...patch,
                    text: backendText(patch as BackendMessagePatch, 'text'),
                });
                break;
            }
            case 'categories':
                // ★ 市场 chips（期货 / 股票 / 加密货币）；**不是** markets
                //   （那个是行情源连接状态，见 `patch_markets` ✓）
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                this._ensureQuoteTab();
                this.quotePage?.setCategories(patch.items || [],
                                              patch.current);
                break;
            case 'types':
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                this._ensureQuoteTab();
                this.quotePage?.setTypes(patch.items || [], patch.current);
                break;
            case 'exchanges':
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                this._ensureQuoteTab();
                this.quotePage?.setExchanges(patch.items || [], patch.current);
                break;
            case 'option_mode':
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                this.quotePage?.setOptionMode(!!patch.on);
                break;
            case 'rows_loading': {
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                this._ensureQuoteTab();
                this.quotePage?.setLoading(true,
                    backendText(patch as BackendMessagePatch, 'text'));
                break;
            }
            case 'heatmap': {
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                this._ensureQuoteTab();
                this.quotePage?.setHeatmap(patch);
                break;
            }
            case 'heatmap_alerts': {
                if (!this.quotePage) { this._queueQuote(patch); break; }
                this.quotePage?.setHeatmapAlerts(
                    Array.isArray(patch.items) ? patch.items : []);
                break;
            }
            case 'heatmap_sources': {
                if (!this.quotePage) { this._queueQuote(patch); break; }
                this.quotePage?.setHeatmapSources(
                    patch.sources, patch.recommended);
                break;
            }
            case 'market_calendar': {
                const holidays = (patch.holidays
                    && typeof patch.holidays === 'object')
                    ? patch.holidays as Record<string, string[]>
                    : undefined;
                const halfDays = (patch.half_days
                    && typeof patch.half_days === 'object')
                    ? patch.half_days as Record<string, string[]>
                    : undefined;
                setMarketHolidayData(holidays || halfDays
                    ? { holidays, half_days: halfDays } : null);
                this.settingsPage?.setCalendarStatus?.(patch as Record<string, any>);
                if (patch.action === 'calendar_refresh'
                    || patch.action === 'calendar_check') {
                    this.toast(patch.ok === false ? 'warning' : 'success',
                        backendText(patch as BackendMessagePatch, 'message',
                            '交易日历已更新'));
                }
                break;
            }
            case 'rows':
                this._rememberNames(patch.rows);
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                if (patch.rows?.length) {
                    if (patch.replace === false) {
                        // chunked streaming of the first payload
                        this.quotePage?.appendRows(patch.rows);
                    } else {
                        this.quotePage?.setRows(patch.rows);
                    }
                } else if (patch.replace) {
                    this.quotePage?.setRows([]);
                }
                break;
            case 'rows_update':
                this._rememberNames(patch.rows);
                // ★ A10：spark / 报价更新也要进图表右侧自选（不只是报价页）✓
                if (patch.rows?.length) this._pushWatchRows(patch.rows);
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                if (patch.rows?.length) this.quotePage?.updateRows(patch.rows);
                break;
            case 'ticker':
                if (!this.quoteRequested || !this.quotePage) { this._queueQuote(patch); break; }
                if (patch.items?.length) this.quotePage?.setTicker(patch.items);
                break;
            case 'home':
                this.home?.setPayload(patch as never);
                this._pushWatchRows([
                    ...((patch.watchlist || []) as Array<Record<string, unknown>>),
                    ...((patch.rows || []) as Array<Record<string, unknown>>),
                ]);
                break;
            case 'home_calendar':
                // ★ 首页「事件日历」：今天**还没发生**的财经事件（时间 / 事件 / 前值 ✓）
                this.home?.setCalendar(patch as never);
                break;
            case 'home_update':
                this.home?.setUpdate(patch as never);
                this._pushWatchRows([
                    ...((patch.watchlist || []) as Array<Record<string, unknown>>),
                    ...((patch.rows || []) as Array<Record<string, unknown>>),
                ]);
                break;
            case 'home_account':
                this.homeAccount = (patch.account || {}) as Record<string, unknown>;
                this.home?.setAccount(patch.account as never);
                break;
            case 'watch': {
                applyWatchState({
                    favorites: (patch.favorites || []) as string[],
                    groups: (patch.groups || []) as never,
                    pins: (patch.pins || {}) as never,
                    localFavorites: Array.isArray(patch.localFavorites)
                        ? (patch.localFavorites as string[]) : undefined,
                    localFav: patch.localFav && typeof patch.localFav === 'object'
                        ? (patch.localFav as never) : undefined,
                });
                this.quotePage?.setFavorites(watchFavorites());
                this.home?.refreshWatch();
                // ★ 启动时拿到「上次保存的收藏 / 分组」→ 告诉后端去拉报价
                //   （否则首页收藏行 / 迷你图一直是 `--` ✗）
                const symbols = this._onlineHomeSymbols();
                if (symbols.length) {
                    this.send('home_symbols', { symbols });
                }
                break;
            }
            case 'web_page':
                this.setWebPage(patch as never);
                break;
            case 'lsp': {
                const prevUrl = this.lspInfo?.url || '';
                this.lspInfo = patch.status === 'ready' && patch.url
                    ? {
                        url: String(patch.url),
                        root: String(patch.root || ''),
                        minibtPath: String(patch.minibt_path || ''),
                        sysPathCount: Number(patch.sys_path_count) || 0,
                    }
                    : null;
                this.lspStatus = String(patch.status || '');
                this.lspError = String(patch.error || '');
                // ★ LSP 晚到（启动时编辑器已经建好）→ 补连，否则状态栏永远
                //   「LSP 未启用」、补全 / 悬停全哑（用户实测 2026-11-18 ✗）
                if (this.lspInfo?.url) {
                    // 地址变了 = 后端 LSP 重启过 → 强制重连（旧 socket 已断 ✓）
                    const force = !!prevUrl && prevUrl !== this.lspInfo.url;
                    for (const panel of this._editorPanels()) {
                        try {
                            panel.refreshLsp?.(force);
                        } catch { /* ignore */ }
                    }
                }
                if (this.lspStatus === 'missing') {
                    this.toast('warning',
                               `编辑器智能提示不可用：${this.lspError}`,
                               [], undefined, 'top');
                }
                break;
            }
            case 'alert':            // 体检不通过 / 加到图表失败 → 弹窗提醒 ✓
                this.showAlert(patch as unknown as {
                    title?: string; message?: string; detail?: string;
                    level?: string; i18nKey?: string;
                    params?: Record<string, unknown>;
                    titleI18nKey?: string;
                    titleParams?: Record<string, unknown>;
                });
                break;
            case 'tv_list':
                this.tvPage?.setList(patch as never);
                break;
            case 'tv_snapshot':
                this.tvPage?.setSnapshot(patch as never);
                break;
            case 'tv_card_reload':
                // 单张卡片重载完成 → 换图 + 刷新列表（排序 / 计数不变 ✓）
                if (patch.ok) this.tvPage?.refresh();
                break;
            case 'tv_star': {
                const key = String(patch.key || '');
                const on = !!patch.on;
                // ★ 同步「指标和策略」图表页的 ⭐ 按钮 + 页签上的 ★ ✓
                for (const [pageId, page] of this.pages) {
                    const target = page as unknown as {
                        options?: { tvKey?: string };
                        setStarred?: (value: boolean) => void;
                    };
                    if (target?.options?.tvKey === key) {
                        target.setStarred?.(on);
                        this._setTabStar(pageId, on);
                    }
                }
                if (patch.query) break;          // 只读查询，不用刷新列表 ✓
                this.tvPage?.refresh();
                break;
            }
            case 'tv_group_add':
            case 'tv_group_remove':
                // 分组列表变了 → 下拉框 / 当前列表一起刷新 ✓
                this.tvPage?.setGroups(patch as never);
                break;
            case 'indicator_source': {
                const page = this.pages.get(String(patch.page || ''))
                    || (this.pages.get(this.activeId) as unknown);
                (page as unknown as {
                    openReadonlySource?: (name: string, text: string) => void;
                } | null)?.openReadonlySource?.(
                    String(patch.name || patch.key || ''),
                    String(patch.source || ''));
                break;
            }
            case 'tv_source': {
                // 只读原始码 → 交给「指标图表页」的只读代码视图 ✓
                const page = this.pages.get(String(patch.page || ''))
                    || (this.pages.get(this.activeId) as unknown);
                (page as unknown as {
                    openReadonlySource?: (name: string, text: string) => void;
                } | null)?.openReadonlySource?.(
                    String(patch.name || patch.key || ''),
                    String(patch.source || ''));
                break;
            }
            case 'strategy_choice':
                // 文件里有多个 Strategy → 弹窗让用户选（以前默认第一个 ✗）
                this.showStrategyChoice(patch as unknown as Record<string, any>);
                break;
            case 'strategy_manage':
                // 「策略管理」弹窗：所有图表的策略 + 两个运行开关 ✓
                this.showStrategyManage(patch);
                break;
            case 'strategy_live': {
                // 策略实盘 / 模拟盘的运行状态（**可多个**：`items` 每个文件一条 ✓）
                const items = Array.isArray(patch.items) ? patch.items : [];
                const running = items.length
                    ? items.some((item: any) => !!item.running)
                    : !!patch.running;
                const count = items.filter((item: any) => !!item.running).length;
                this._forEditors((page) => (page as never as {
                    setStrategyLive?: (p: Record<string, any>) => void;
                }).setStrategyLive?.(patch));
                // ★ 启动失败（例如缺快期账号 / 缺实盘信息）→ 具体原因由编辑器
                //   面板的 toast 弹出，这里不再报“已停止”（会误导 ✗）
                if (String(patch.error || '')) break;
                this.toast(running ? 'success' : 'info',
                    running
                        ? `策略实盘运行中：${count} 个`
                        : '策略实盘已全部停止');
                break;
            }
            case 'strategy_reload': {
                // 指标参数改了 → 后端重建了 HTML → 让页面重新装载 iframe ✓
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.reloadCharts?.();
                break;
            }
            case 'strategy_check':
                // 体检结果只有**本地图表**（回测 / 优化）用 → 显式窄化 ✓
                this._forEditors((page) => {
                    if (page instanceof LocalChartPage) {
                        page.setStrategyCheck?.(patch);
                    }
                });
                break;
            case 'editor_help':
                this._showEditorHelp(String(patch.text || ''),
                    String(patch.text_en || ''));
                break;
            case 'home_main':
                this.home?.setMainRows(patch as never);
                break;
            case 'home_preview':
                this.home?.setPreviewBars(patch as never);
                break;
            case 'home_symbols':
                this.home?.setUpdate({ rows: patch.rows || [] } as never);
                this._pushWatchRows(
                    (patch.rows || []) as Array<Record<string, unknown>>);
                break;
            case 'strategy_state': {
                const id = String(patch.id || '');
                const page = this.strategyPages.get(id);
                page?.setState(patch);
                // ★ 页签标题用**策略/指标类名**（"回测: 文件名" 不直观 ✗）
                const names = (patch.strategies || []) as Array<{ name?: string }>;
                const first = names.length ? String(names[0].name || '') : '';
                if (first) {
                    const tab = this.tabs.get(id);
                    const label = `${patch.mode === 'optimize' ? '优化' : '回测'}: ${first}`;
                    if (tab && tab.label !== label) {
                        tab.label = label;
                        const button = this.buttons.get(id);
                        const span = button?.querySelector('span');
                        if (span) span.textContent = label;
                    }
                }
                if (String(patch.status || '') === 'ready' && page
                    && this.onboardingSamplePath
                    && page.file === this.onboardingSamplePath) {
                    this.onboarding?.completeStep('backtest');
                }
                break;
            }
            case 'strategy_result': {
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.setResult(patch as never);
                break;
            }
            case 'strategy_chart': {
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.setChart(patch);
                break;
            }
            case 'strategy_chart_file': {
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.setChartFile(patch);
                break;
            }
            case 'strategy_trades': {
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.setTrades((patch.rows || []) as never);
                break;
            }
            case 'strategy_opt': {
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.setOptimization(patch);
                break;
            }
            case 'strategy_error': {
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.setError(String(patch.message || ''));
                break;
            }
            case 'strategy_progress': {
                const page = this.strategyPages.get(String(patch.id || ''));
                page?.setProgress(Number(patch.current) || 0,
                    Number(patch.total) || 0,
                    String(patch.text || ''));
                break;
            }
            case 'strategy_log': {
                // ★ 回测 / 优化后台日志不能丢：进全局日志页 + 缓冲 ✓
                const text = String(patch.line || patch.text || '');
                const ts = String(patch.ts || '');
                if (text) {
                    this.logBuffer.push({ text, level: 'info', ts });
                    if (this.logBuffer.length > LOG_BUFFER) {
                        this.logBuffer.splice(0,
                            this.logBuffer.length - LOG_BUFFER);
                    }
                    this.logPage?.append(text, 'info', ts);
                }
                break;
            }
            case 'open_tab': {
                // ★ 必须尊重 `page`：同一合约开多页时后端回的是**这一页**的 id
                //   （`chart:X~2`）。以前一律 `openChart(symbol)`（不带 forceNew）
                //   → 按 `chart:X` 去重 → 直接 `activate()` 了**第一页**
                //   ｜表现：点「＋ → 实时图表」建第二 / 第三个后，界面自动
                //   跳回第一个实时图表（用户 2026-11-20 ✗）
                const pageId = String((patch as { page?: string }).page || '');
                if (pageId && this.pages.has(pageId)) {
                    this.activate(pageId);       // 这页已经在了 → 只切过去 ✓
                    break;
                }
                const symbol = String(patch.symbol || '');
                const openTab = (): void => {
                    const id = this.openChart(symbol, {
                        name: patch.name, cycle: patch.cycle,
                        forceNew: !!pageId,      // 带 page ⇒ 一定是"另一页" ✓
                    });
                    if (pageId && id && this.pages.has(id)) {
                        const page = this.pages.get(id);
                        if (page instanceof ChartPage) page.setPageId(pageId);
                    }
                };
                if (!chartConstructor()) this._whenChartReady(openTab);
                else openTab();
                break;
            }
            case 'close_tab': {
                // ★ 同合约多页：`page` 精确关那一页（`chart:X~2`）；
                //   只给 `symbol` 时关它的**所有页**（后端 `_on_close_chart` 会
                //   逐页推 patch，这里收到就关 ✓）
                const pageId = String((patch as { page?: string }).page || '');
                if (pageId) {
                    if (this.tabs.has(pageId)) this.closeTab(pageId);
                    break;
                }
                const symbol = String(patch.symbol || '');
                if (!symbol) break;
                for (const id of [...this.tabs.keys()]) {
                    if (id === `chart:${symbol}`) this.closeTab(id);
                }
                break;
            }
            case 'compare_kline': {
                // ★ 带 page 时**必须精确匹配**：比较商品后台会周期推送，
                //   页面关掉后不能落到当前激活页（会凭空出现一条比较线 ✗）✓
                const pageId = String(patch.page || '');
                const page = pageId
                    ? this.pages.get(pageId)
                    : this.pages.get(this.activeId);
                (page as unknown as {
                    setCompare?: (payload: Record<string, unknown>) => void;
                } | null)?.setCompare?.(patch as Record<string, unknown>);
                break;
            }
            case 'kline': {
                // ★ 同一合约开多页 → **每页都要**（以前只喂激活页，
                //   另一页永远空白 / 停在旧数据 ✗）
                const bars = patch.bars || [];
                const symbol = String(patch.symbol || '');
                const cells = klinePatchCells(
                    patch as Record<string, unknown>);
                for (const page of this._pagesForPatch(patch,
                                                       String(patch.symbol || ''))) {
                    if (!(page instanceof ChartPage)) continue;
                    const pageKey = this._pageIdOf(page);
                    if (pageKey && pageKey !== this.activeId) {
                        this._deferKlinePatch(page, patch);
                        continue;
                    }
                    // ★ 能力协商后的合并补丁：一个 kline 落地多格 ✓
                    if (cells.length) {
                        for (const targetCell of cells) {
                            page.setCellBars(targetCell, bars,
                                patch.replace !== false,
                                Number(patch.cycle) || undefined);
                        }
                        continue;
                    }
                    // ★ 没带 `cell` 时按**该合约在这页布局里的格号**落位：
                    //   以前一律 `setBars()`（＝主图格 0）→ 多布局的第一页
                    //   格 0 是策略合约、又被另一页用的本合约 K 线覆盖
                    //   （用户 2026-11-20：第一页"多了一个 ad2612"，且随行情
                    //    一直存在 ✗）
                    let cell = Number(patch.cell ?? -1);
                    if (!(cell >= 0)) {
                        const at = page.cellIndexOf(symbol);
                        if (at > 0) {
                            cell = at;
                        } else if (at < 0 && page.cellCount > 1) {
                            // 多格但不含这个合约 → 这页**不显示**它，别塞进主图 ✗
                            continue;
                        }
                    }
                    if (cell >= 0) {
                        page.setCellBars(cell, bars,
                                         patch.replace !== false,
                                         Number(patch.cycle) || undefined);
                    } else {
                        page.setBars(bars, patch.replace !== false);
                    }
                }
                break;
            }
            case 'duplicate_local_chart': {
                const id = String((patch as { page?: string }).page || '');
                // 页面自己发来的（`page` = 页签 id）→ 复制那一页 ✓
                this.duplicateLocalChart(id && this.pages.has(id)
                    ? id : this.activeId);
                break;
            }
            case 'ui_action': {
                // ★ 后端（`Gui.Desk` / btplot / Bt）让前端**建页面**用的补丁：
                //   页面归前端所有，后端只能"请求"，不能自己建 ✓
                const action = String(patch.action || '');
                const name = String(patch.name || '');
                const file = String(patch.file || '');
                if (action === 'open_local_chart') {
                    // name 为空 = 空白本地图表页（Gui.Desk 策略会随后自动选 CSV）✓
                    this.openLocalChart(name);
                } else if (action === 'open_strategy_lab' && file) {
                    this.openStrategyLab(file,
                        patch.mode === 'optimize' ? 'optimize' : 'backtest');
                } else if (action === 'open_home') {
                    this.openHome();
                } else if (action === 'close_tabs') {
                    // ★ PI 工具：关闭页面 / 编辑器页签 / PI 会话 ✓
                    const kind = String(
                        (patch as { kind?: string }).kind || 'page');
                    const ids = (patch as { ids?: string[] }).ids || [];
                    const all = (patch as { all?: boolean }).all === true;
                    if (kind === 'page') {
                        const targets = all ? [...this.pages.keys()]
                            : ids;
                        for (const item of targets) this.closeTab(item);
                    } else if (kind === 'editor' || kind === 'pi') {
                        type EditorHost = {
                            editorPanel?: {
                                closeTabs?: (kind: string, ids: string[],
                                             all: boolean) => void;
                            };
                        };
                        const panel = (this.pages.get(this.activeId)
                            || null) as EditorHost | null;
                        const editor = panel?.editorPanel
                            || (this.pages.get(HOME_TAB_ID) as
                                EditorHost | null)?.editorPanel;
                        editor?.closeTabs?.(kind, ids, all);
                    }
                } else if (action === 'open_ui') {
                    // ★ PI 工具：打开日志 / 设置 / 命令面板 / 登录 … ✓
                    const target = String(
                        (patch as { target?: string }).target || 'settings');
                    if (target === 'logs') this.openLog();
                    else if (target === 'palette') this.openPalette();
                    else if (target === 'home') this.openHome();
                    else if (target === 'quote') this.openQuote();
                    else if (target === 'workspace') this.openWorkspace?.();
                    else if (target === 'research') this.openResearch();
                    else if (target === 'lab') this.openLab();
                    // ★ v1.3.7-83：四个扩展页都能从 PI 打开 ✓
                    else if (target === 'workbench') this.openWorkbench();
                    else if (target === 'datahub') this.openDataHub();
                    else if (target === 'ops') this.openOps();
                    else if (target === 'schedule') this.openSchedule();
                    else if (target === 'info') this.openInfo();
                    else if (target === 'screener') this.openScreener();
                    // ★ v1.3.8-5：PI 独立界面（对话 / 编辑代码）—— VS Code 扩展
                    //   用它把 PI 助手直接开在编辑器页签里 ✓
                    else if (target === 'pi') this.openPiWorkspace();
                    else if (target === 'login') {
                        const login = String(
                            (patch as { login?: string }).login
                            || 'futures');
                        this.openLogin(login as never);
                    } else {
                        const section = String(
                            (patch as { section?: string }).section || '');
                        this.openSettings(section || undefined);
                    }
                } else if (action === 'replay') {
                    // ★ PI 工具（desk_replay{local:true}）：本地图表进入回放 ✓
                    const pageId = String(
                        (patch as { page?: string }).page || '');
                    const local = pageId && this.pages.has(pageId)
                        ? this.pages.get(pageId)
                        : this._activeLocalPage();
                    (local as { toggleReplay?: () => void } | null)
                        ?.toggleReplay?.();
                } else if (action === 'book') {
                    // ★ PI 工具（desk_book{action:"open"}）：显示右侧二级报价面板
                    //   （以前只有后端订阅盘口，面板一直是隐藏的 → 看不到 ✗）
                    const pageId = String(
                        (patch as { page?: string }).page || '');
                    const target = pageId && this.pages.has(pageId)
                        ? this.pages.get(pageId)
                        : (this.pages.get(this.activeId) || null);
                    const on = (patch as { on?: boolean }).on;
                    const toggle = (target as {
                        toggleBook?: (visible?: boolean) => boolean;
                    } | null)?.toggleBook;
                    if (typeof toggle === 'function') {
                        const shown = toggle.call(target, on);
                        this.send('book_shown', {
                            page: pageId || this.activeId, on: shown,
                        });
                    } else {
                        this.send('book_shown', {
                            page: pageId || this.activeId, on: false,
                            error: '当前页没有二级报价面板（不是图表页）',
                        });
                    }
                } else if (action === 'draw_toolbox') {
                    // ★ PI 工具（desk_drawings{action:"toolbox"}）：等价右键「画线」
                    const pageId = String(
                        (patch as { page?: string }).page || '');
                    const target = (pageId && this.pages.has(pageId)
                        ? this.pages.get(pageId)
                        : (this._activeChartPage()
                            || this._activeLocalPage()));
                    type ToolBoxHost = {
                        setToolBox?: (on: boolean) => boolean;
                        toggleToolBox?: () => boolean;
                    };
                    const host = target as unknown as ToolBoxHost | null;
                    const want = (patch as { on?: boolean }).on;
                    try {
                        let shown = false;
                        if (typeof host?.setToolBox === 'function'
                            && want !== undefined) {
                            shown = !!host.setToolBox(!!want);
                        } else if (typeof host?.toggleToolBox === 'function') {
                            shown = !!host.toggleToolBox();
                        }
                        this.send('draw_toolbox', {
                            ok: typeof host?.toggleToolBox === 'function',
                            page: pageId || this.activeId, on: shown,
                            error: typeof host?.toggleToolBox === 'function'
                                ? '' : '当前页没有图表（先切到实时 / 本地图表）',
                        });
                    } catch (error) {
                        this.send('draw_toolbox', {
                            ok: false, page: pageId || this.activeId,
                            error: `前端切换画线工具箱失败：${String(error)}`,
                        });
                    }
                } else if (action === 'bars') {
                    // ★ PI 工具（desk_bars）：等价右键「全部K线 / 最新K线 N 根」
                    //   模型不用去改设置里的加载长度 ✓（用户 2026-11-08）
                    const pageId = String(
                        (patch as { page?: string }).page || '');
                    const wantLocal = (patch as { local?: boolean }).local
                        === true;
                    const target = (pageId && this.pages.has(pageId)
                        ? this.pages.get(pageId)
                        : (wantLocal ? this._activeLocalPage()
                            : (this._activeChartPage()
                                || this._activeLocalPage())));
                    type BarsHost = {
                        fitAllBars?: (cell?: number) => void;
                        showLastBars?: (count?: number,
                                        cell?: number) => void;
                        barsCount?: (cell?: number) => number;
                    };
                    const host = target as unknown as BarsHost | null;
                    const mode = String(
                        (patch as { mode?: string }).mode || 'last');
                    const count = Number(
                        (patch as { count?: number }).count || 300);
                    const rawCell = (patch as { cell?: number }).cell;
                    const cell = rawCell === undefined || rawCell === null
                        ? -1 : Number(rawCell);
                    try {
                        if (typeof host?.barsCount !== 'function') {
                            this.send('bars', {
                                ok: false, page: pageId || this.activeId,
                                error: '当前页没有图表（先切到实时 / 本地图表）',
                            });
                        } else {
                            if (mode === 'all') host.fitAllBars?.(cell);
                            else host.showLastBars?.(count, cell);
                            this.send('bars', {
                                ok: true,
                                page: pageId || this.activeId,
                                mode, count, cell,
                                bars: host.barsCount?.(cell) ?? 0,
                            });
                        }
                    } catch (error) {
                        this.send('bars', {
                            ok: false, page: pageId || this.activeId,
                            error: `前端缩放失败：${String(error)}`,
                        });
                    }
                } else if (action === 'screenshot') {
                    // ★ PI 工具（desk_screenshot）：让图表页截图并**把 dataURL 发回后端**
                    //   以前只调 `screenshot()`（那是「下载 PNG」）→ 后端永远等不到
                    //   → `截图超时（前端没响应）` ✗（用户 2026-11-08 实测）
                    const pageId = String(
                        (patch as { page?: string }).page || '');
                    const target = pageId && this.pages.has(pageId)
                        ? this.pages.get(pageId)
                        : (this.pages.get(this.activeId) || null);
                    const capture = (target as {
                        captureScreenshot?: (name?: string) => void;
                    } | null)?.captureScreenshot;
                    const download = (target as {
                        screenshot?: () => void;
                    } | null)?.screenshot;
                    const name = String(
                        (patch as { name?: string }).name || '');
                    try {
                        if (typeof capture === 'function') {
                            capture.call(target, name || undefined);
                        } else if (typeof download === 'function') {
                            download.call(target);
                        } else {
                            // 当前页没有图表（代码页 / 报价页）→ 立刻回空结果，
                            // 免得工具一直等到超时 ✓
                            this.send('screenshot', {
                                dataUrl: '',
                                error: '当前页没有图表（先切到实时 / 本地图表）',
                            });
                        }
                    } catch (error) {
                        this.send('screenshot', {
                            dataUrl: '',
                            error: `前端截图出错：${String(error)}`,
                        });
                    }
                }
                break;
            }
            case 'workbench':
                this.workbenchPage?.apply(patch);
                break;
            case 'pi_cleanup': {
                const removed = Number(
                    (patch as { removed?: number }).removed || 0);
                this.toast(removed ? 'success' : 'info',
                    removed ? `已清理 ${removed} 个重复 / 空会话`
                        : '没有需要清理的会话');
                break;
            }
            case 'ta_signals': {
                const pageId = String((patch as { page?: string }).page || '');
                const target = this.pages.get(pageId)
                    || this._activeChartPage() || this._activeLocalPage();
                (target as unknown as {
                    setTaSignal?: (data: Record<string, unknown>) => void;
                } | null)?.setTaSignal?.(patch as never);
                break;
            }
            case 'ta_snapshot':
            case 'ta_template':
            case 'ta_options': {
                this.symbolInfoPage?.apply(patch);
                break;
            }
            case 'info_symbol_events': {
                this.symbolInfoPage?.apply(patch);
                const pageId = String((patch as { page?: string }).page || '');
                if (pageId === 'symbol-info:app') break;
                const target = this.pages.get(pageId)
                    || this._activeChartPage() || this._activeLocalPage();
                (target as unknown as {
                    setSymbolEvents?: (rows: unknown[]) => void;
                } | null)?.setSymbolEvents?.(
                    ((patch as { items?: unknown[] }).items) || []);
                break;
            }
            case 'info_events':
            case 'info_event_detail': {
                this.symbolInfoPage?.apply(patch);
                break;
            }
            case 'info_related': {
                this.infoPage?.apply(patch);
                break;
            }
            case 'screener':
            case 'screener_progress': {
                this.screenerPage?.apply(patch as Record<string, any>);
                break;
            }
            case 'pi_open_session': {
                // ★ v1.3.8-5：`desk_pi{action:"open"}` → 打开 PI 页并切到那个会话
                const id = String((patch as { id?: string }).id || '');
                if (id) {
                    const page = this.openPiWorkspace();
                    page.editorPanel.openPiSession(id);
                }
                break;
            }
            case 'ai_summary': {
                this.infoPage?.apply(patch);
                // 有会话 → 打开 PI 页看摘要（缓存 / 新生成都可以 ✓）
                const sessionId = String(
                    (patch as { session_id?: string }).session_id || '');
                if (sessionId) {
                    const page = this.openPiWorkspace();
                    page.editorPanel.openPiSession(sessionId);
                }
                break;
            }
            case 'info_macro': {
                this.infoPage?.apply(patch);
                break;
            }
            case 'info_symbol': {
                // 两个页面都可能用：标的资料页优先看 `page` 字段 ✓
                if (String((patch as { page?: string }).page || '')
                    === 'symbol-info:app') {
                    this.symbolInfoPage?.apply(patch);
                } else {
                    this.infoPage?.apply(patch);
                }
                break;
            }
            case 'info_f10': {
                // F10 是 info_symbol 之后的**延迟补丁**（分两批 append）✓
                // 不在这里转发的话，SymbolInfoPage.apply 永远收不到 ✗
                if (String((patch as { page?: string }).page || '')
                    === 'symbol-info:app') {
                    this.symbolInfoPage?.apply(patch);
                }
                break;
            }
            case 'info_news':
            case 'info_status':
            case 'info_sources': {
                if (String((patch as { page?: string }).page || '')
                    === 'symbol-info:app') {
                    this.symbolInfoPage?.apply(patch);
                }
                this.infoPage?.apply(patch);
                // 设置页「资讯数据源」也要看到状态 / 来源开关 ✓
                if (patch.type === 'info_status'
                        || patch.type === 'info_sources') {
                    this.settingsPage?.setInfoStatus?.(patch);
                }
                break;
            }
            case 'info_calendar': {
                this.infoPage?.apply(patch);
                // ★ 首页「事件日历」用的是同一份数据（带 events 的补丁 ✓）
                const events = (patch as { events?: unknown }).events;
                if (Array.isArray(events) && events.length) {
                    this.home?.setEvents?.(events as never);
                }
                // 宏观日历**不上图**（用户 2026-11-08）：只有标的专属事件才打点 ✓
                break;
            }
            case 'research':
            case 'research_state':
            case 'research_progress':
            case 'research_result':
            case 'research_error':
                this.researchPage?.apply(patch);
                break;
            case 'lab':
                this.labPage?.apply(patch);
                break;
            case 'research_layers':
                this.labPage?.applyResearchLayers(patch as Record<string, any>);
                break;
            case 'datahub':
            case 'datahub_progress':
            case 'datahub_quality':
            case 'datahub_coverage':
            case 'datahub_governance':
            case 'datahub_estimate':
            case 'datahub_result':
            case 'datahub_query':
            case 'datahub_market':
            case 'datahub_resolve':
            case 'instruments':
                this.datahubPage?.apply(patch);
                break;
            case 'ops':
                this.opsPage?.apply(patch);
                // ★ v1.3.7-91：告警通道搬到设置页 → 它也从快照里拿一份 ✓
                this.settingsPage?.setNotify({
                    notify: (patch as { notify?: unknown }).notify || {},
                    alert_rules: (patch as { alert_rules?: unknown })
                        .alert_rules || [],
                    alert_settings: (patch as { alert_settings?: unknown })
                        .alert_settings || {},
                });
                if ((patch as { equity?: unknown }).equity) {
                    this.settingsPage?.setEquity({
                        stats: (patch as { equity?: unknown }).equity,
                    });
                }
                break;
            case 'ops_equity':
                this.settingsPage?.setEquity(patch);
                break;
            case 'ops_token':
            case 'ops_versions':
                this.opsPage?.apply(patch);
                break;
            case 'ops_notify':
                this.opsPage?.apply(patch);
                this.settingsPage?.setNotify({
                    notify: (patch as { notify?: unknown }).notify || {} });
                break;
            case 'ops_alert_log':
                this.alertLogPage?.apply(patch);
                break;
            case 'module_sdk':
                this._applyModuleSdk(patch);
                this.opsPage?.apply(patch);
                break;
            case 'external_signal_config':
            case 'external_signal_subscription':
            case 'personal_package':
            case 'personal_package_inspect':
            case 'personal_package_export':
                this.opsPage?.apply(patch);
                break;
            case 'ops_alert_rules':
                this.settingsPage?.setNotify({
                    alert_rules: (patch as { rules?: unknown }).rules || [],
                    alert_settings: (patch as { settings?: unknown }).settings
                        || {},
                });
                break;
            // ★ v1.3.7-88：定时任务独立成页 —— 它的补丁只给 SchedulePage ✓
            case 'ops_tasks':
            case 'ops_catalog':
            case 'ops_task_output':
            case 'ops_task_export':
            case 'ops_task_import_result':
            case 'ops_holidays':
                this.schedulePage?.apply(patch);
                break;
            case 'preview': {
                const data = patch.data || {};
                if (!this.preview) this._ensurePreview();
                if (patch.hide) {
                    this.pendingPreviewShow = null;
                    this.preview?.hide();
                } else if (this.preview) {
                    this.preview.show(data, Number(patch.x) || 0,
                                       Number(patch.y) || 0);
                } else {
                    this.pendingPreviewShow = {
                        data: data as PreviewData,
                        x: Number(patch.x) || 0,
                        y: Number(patch.y) || 0,
                    };
                }
                break;
            }
            case 'menu': {
                const items = (patch.items || []) as Array<Record<string, any>>;
                const symbol = String(patch.symbol || '');
                const mapped: Array<{
                    label: string; disabled?: boolean; separator?: boolean;
                    submenu?: MenuItem[];
                    run?: () => void;
                }> = items.map((item) => {
                    // ★ 支持**二级菜单**（「周期 ›」里列所有周期 ✓）
                    const sub = (item.submenu || []) as Array<
                        Record<string, any>>;
                    const entry: {
                        label: string; disabled?: boolean;
                        separator?: boolean; submenu?: MenuItem[];
                        run?: () => void;
                    } = {
                        label: String(item.label || ''),
                        disabled: !!item.disabled,
                        separator: !!item.separator,
                    };
                    if (sub.length) {
                        entry.submenu = sub.map((child) => ({
                            label: String(child.label || ''),
                            run: () => this.openSymbolRouted(
                                String(patch.symbol || ''),
                                String(patch.name || ''),
                                { cycle: child.cycle }),
                        }));
                    } else {
                        entry.run = () => this.openSymbolRouted(
                            String(patch.symbol || ''),
                            String(patch.name || ''),
                            { cycle: item.cycle });
                    }
                    return entry;
                });
                // ★ 右键「加入自选 ›」：子菜单 = 自选 + 用户自建的分组
                //   （黑色系 / 有色金属 / 股指期货 / 能源化工 已按用户要求删除 ✓）
                if (symbol) {
                    mapped.push({
                        label: isFavorite(symbol) ? '取消收藏' : '加入收藏',
                        separator: true,
                        run: () => {
                            toggleWatchFavorite(symbol);
                            this.quotePage?.setFavorites(watchFavorites());
                            this.home?.refreshWatch();
                            this._syncHomeSymbols();
                        },
                    }, {
                        label: '加入自选',
                        submenu: writableGroups().map((group) => ({
                            label: group.label,
                            run: () => this.addToWatchGroup(group.id, symbol),
                        })),
                    });
                }
                showMenu(Number(patch.x) || 0, Number(patch.y) || 0, mapped);
                break;
            }
            case 'close_menu':
                closeMenu();
                break;
            case 'onboarding_info': {
                this.onboardingSampleData = String(
                    patch.sample_data || 'sample_btc_daily');
                this.onboardingSamplePath = String(
                    patch.sample_strategy || '');
                this.onboardingGithubUrl = String(
                    patch.github_url
                    || 'https://github.com/MiniBtMaster/minibt');
                break;
            }
            case 'settings': {
                const settings = (patch.settings || {}) as Record<string, unknown>;
                // ★ 先算「哪些键真的变了」→ 图表页只处理这些（没变 → 一次重画都不做）
                const prevSettings = (this.settingsValues || {}) as
                    Record<string, unknown>;
                const changed: Record<string, unknown> = {};
                let prevBlank = !Object.keys(prevSettings).length;
                for (const key of Object.keys(settings)) {
                    if (prevBlank
                            || JSON.stringify(prevSettings[key])
                            !== JSON.stringify(settings[key])) {
                        changed[key] = settings[key];
                    }
                }
                this._settingsChanged = changed;
                this.settingsValues = settings as SettingsValues;
                setDrawingMenuLanguage(settings.drawing_menu_lang);
                try {
                    window.localStorage.setItem(
                        'minibt.desk.indicatorLegendStyle',
                        String(settings.indicator_legend_style || 'tradingview'));
                } catch { /* 存储禁用：忽略 ✓ */ }
                // ★ 悬浮球颜色（重启 / 别处改过 → 这里恢复 ✓）
                this.piFloat?.setBallColor(
                    String(settings.pi_float_color || ''));
                this._applySettings(settings);          // 缩放 / 主题色 / 图表项 ✓
                if ('auto_update' in settings) {
                    this.datahubPage?.apply({
                        type: 'datahub_governance',
                        auto_update: settings.auto_update === true,
                    });
                }
                // ★ 买卖盘**每次启动 / 新开图表都从「关」开始**（用户 2026-11-05 ✓）
                this.ticketsOn = false;
                this.settingsPage?.setValues({
                    ...this.settingsValues, theme: this._themeArg(),
                });
                // 用户刚才在输入 → setValues 只是记了「待重画」；这里补一次 ✓
                window.setTimeout(() => this.settingsPage?.repaint(), 400);
                this.quotePage?.setSettings?.(settings);
                this.pages.forEach((page) => {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage
                        || page instanceof PiPage) {
                        page.setSettings(settings);
                    }
                });
                this._syncChartNotifyDnd();
                break;
            }
            case 'ai_desk_settings': {
                // ★ PI 操控 desk 的开关（设置页）✓
                this.settingsValues = {
                    ...this.settingsValues,
                    ai_desk_allow: patch.allow !== false,
                    ai_desk_order: patch.order === true,
                } as SettingsValues;
                this.settingsPage?.setValues({
                    ...this.settingsValues, theme: this._themeArg(),
                });
                break;
            }
            case 'ai_audit': {
                // ★ 审计日志 → 设置页显示 ✓
                this.settingsPage?.setAudit(
                    (patch.items || []) as Array<Record<string, unknown>>);
                break;
            }
            case 'sim_analysis': {
                // 设置页「模拟账户」：权益曲线 / 各品种盈亏 / 统计表 ✓
                this.settingsPage?.setSim(patch as never);
                break;
            }
            case 'worker_status': {
                // ★ A6：指标进程池状态 → 设置页 / 命令面板入口 ✓
                this.settingsPage?.setWorkerStatus?.(patch as never);
                break;
            }
            case 'book': {
                // ★ 多布局：后端按「页 + 格」推（每格自己的合约盘口 ✓）
                //   以前只会找 `chart:${symbol}` 那一页、而且页内只有一个节点
                //   → 多布局买卖盘完全不出现 / 本地图表只有格 1 有 ✗
                const target = patch.page
                    ? this.pages.get(String(patch.page))
                    : this.pages.get(`chart:${patch.symbol}`);
                if (target instanceof ChartPage
                    || target instanceof LocalChartPage) {
                    target.setBook(patch as never,
                                   typeof patch.cell === 'number'
                                       ? patch.cell : undefined);
                }
                break;
            }
            case 'order_detail': {
                // 改单弹窗：交给当前页的交易账户面板（预填原委托 ✓）
                const page = this.pages.get(this.activeId) as unknown as {
                    dock?: { openModifyOrder?: Function };
                } | undefined;
                page?.dock?.openModifyOrder?.(patch as never);
                break;
            }
            case 'position': {
                try {
                    const rows: Array<{ symbol?: string; side?: string;
                        qty?: number; entry?: number; pnl?: number }> = [];
                    for (const [side, item] of [['long', patch.long],
                        ['short', patch.short]] as const) {
                        if (!item) continue;
                        const row = item as any;
                        const qty = Number(row.qty ?? row.volume
                            ?? row.position ?? row.total ?? 0);
                        if (!Number.isFinite(qty) || !qty) continue;
                        rows.push({
                            symbol: String(patch.symbol || ''),
                            side,
                            qty,
                            entry: Number(row.entry ?? row.avgPrice
                                ?? row.open_price ?? row.avg_price ?? 0),
                            pnl: Number(row.pnl ?? row.floatPnl
                                ?? row.float_pnl ?? row.profit ?? 0),
                        });
                    }
                    if (rows.length) {
                        for (const page of this.pages.values()) {
                            if (page instanceof ChartPage
                                || page instanceof LocalChartPage) {
                                (page as any).applyLivePositions?.(rows);
                            }
                        }
                    }
                } catch { /* ignore */ }
                const sides = {
                    long: (patch.long ?? null) as never,
                    short: (patch.short ?? null) as never,
                };
                const symbol = String(patch.symbol || '');
                // ★ 本地模拟账户的持仓线：本地图表（`local:true`）和
                //   看盘窗口回放都会推这个补丁 ✓
                if (patch.local) {
                    const locals = [...this.pages.values()].filter(
                        (item): item is LocalChartPage =>
                            item instanceof LocalChartPage);
                    const matched = locals.filter(
                        (item) => item.localDataName === symbol);
                    for (const page of (matched.length ? matched : locals)) {
                        // ★ 带格子号 → 画到**那一格**（多布局各自持仓线 ✓）
                        (page as unknown as {
                            setPosition: (p: unknown, cell?: number) => void;
                        }).setPosition(sides, typeof patch.cell === 'number'
                            ? patch.cell : undefined);
                    }
                    break;
                }
                const page = this.pages.get(`chart:${symbol}`)
                    || this._chartPageFor(symbol);
                if (page instanceof ChartPage) {
                    // ★ 多布局：补丁没带 `cell` 时按**合约反查格号**
                    //   （第 2..N 格推的是该格自己的合约 → 不能一律画到第 1 格 ✗）
                    page.setPosition(sides,
                                     this._cellOfPatch(page, patch, symbol),
                                     String((patch as { cell_symbol?: string })
                                         .cell_symbol || symbol));
                }
                break;
            }
            case 'orders': {
                // ★ 挂单线：天勤模拟 → 看盘窗口；本地模拟 → 本地图表 ✓
                const items = (patch.items || []) as never;
                const symbol = String(patch.symbol || '');
                if (patch.local) {
                    const locals = [...this.pages.values()].filter(
                        (item): item is LocalChartPage =>
                            item instanceof LocalChartPage);
                    const matched = locals.filter(
                        (item) => item.localDataName === symbol);
                    for (const page of (matched.length ? matched : locals)) {
                        page.setOrders(items, typeof patch.cell === 'number'
                            ? patch.cell : 0);
                    }
                    break;
                }
                const page = this._chartPageFor(symbol);
                if (page instanceof ChartPage) {
                    // ★ v1.3.8-2：`patch.symbol` 只是"路由到哪一页"；
                    //   这一格的挂单**属于** `cell_symbol` —— 拿主 tab 名去做
                    //   归属校验会永远不匹配 → 空推送被丢 → 挂单线不消失 ✗
                    page.setOrders(items,
                                   this._cellOfPatch(page, patch, symbol),
                                   String((patch as { cell_symbol?: string })
                                       .cell_symbol || symbol));
                }
                break;
            }
            case 'account_kind': {
                // ★ 统一账户目录（快期模拟 / 富途模拟 / TqAccount）
                //   用户 2026-11-05：**首页 / 每个图表页各自独立**
                //   → 带 `page` 只更新那一页；不带 `page` 只更新首页 ✓
                const kindPage = String(
                    (patch as { page?: string }).page || '');
                this.accountKind = patch as never;
                if (!kindPage) {
                    this.home?.setAccount(this._accountKindAsHome() as never);
                    break;
                }
                const kindCell = (patch as { cell?: number }).cell;
                for (const [id, page] of this.pages) {
                    const dock = (page as unknown as {
                        dock?: { setAccountCatalog?: Function; cell?: number };
                        activeCellIndex?: number;
                    }).dock;
                    if (!dock?.setAccountCatalog) continue;
                    if (id !== kindPage
                        && (page as unknown as { options?: { pageId?: string } })
                            .options?.pageId !== kindPage) continue;
                    // ★ 多布局：别的格推来的目录**不能**改当前格的下拉框 ✓
                    if (!(patch as { force?: boolean }).force
                        && typeof kindCell === 'number'
                        && (page as unknown as { activeCellIndex?: number })
                            .activeCellIndex !== kindCell) continue;
                    dock.setAccountCatalog(patch as never);
                }
                break;
            }
            case 'account': {
                if (!patch.symbol) this.home?.setAccount(patch as never);
                const symbol = String(patch.symbol || '');
                // ★ 账户数据是**全局**的（切账户 / 每秒刷新）：
                //   · 没写 symbol → 所有图表页（实时 + 本地）都刷 ✓
                //   · 写了 symbol → 只刷那一页（`_chartPageFor` 找得到就刷）
                //   以前只喂 `ChartPage`（本地图表页被丢掉 → 切账户后面板不动 ✗）
                const kindOf = String((patch as { kind?: string }).kind || '');
                // 临时诊断（`[acctdbg]` → 后端写 `desk_account_diag.log`）
                const acctDbg = (reason: string, target?: unknown,
                                 extra = ''): void => {
                    try {
                        const vals = (patch as {
                            values?: Record<string, unknown>;
                        }).values || {};
                        const bal = String(vals.balance ?? '');
                        const t = target as {
                            activeCellIndex?: number;
                            cellSymbols?: string[];
                            pageId?: string;
                        } | undefined;
                        const mark = `${reason}|${String(patch.key || '')}|${bal}`;
                        const store = (this as unknown as {
                            _acctDbg?: { at: number; mark: string };
                        })._acctDbg
                            || ((this as unknown as {
                                _acctDbg?: { at: number; mark: string };
                            })._acctDbg = { at: 0, mark: '' });
                        const now = Date.now();
                        if (store.mark === mark && now - store.at < 3000) return;
                        store.mark = mark;
                        store.at = now;
                        this.send('client_log', {
                            level: 'info',
                            text: `[acctdbg] ${reason} page=${String(
                                (patch as { page?: string }).page || '')}`
                                + ` sym=${symbol} cell=${String(
                                    (patch as { cell?: number }).cell ?? '')}`
                                + ` pageCell=${t?.activeCellIndex}`
                                + ` tgt=${String(t?.pageId || '')}`
                                + ` key=${String(patch.key || '')}`
                                + ` bal=${bal}${extra ? ' ' + extra : ''}`,
                        });
                    } catch { /* ignore */ }
                };
                const applyTo = (page: unknown): void => {
                    // ⚠ `_chartPageFor()` 可能返回 **null**（多标签 / 本地页混开）：
                    //   以前这里 `(target as {...}).activeCellIndex` 直接取属性
                    //   → 每拍抛 `Cannot read properties of null (reading
                    //   'activeCellIndex')`，整个账户面板 / 持仓表都不渲染 ✗
                    //   （用户 2026-11-05 截图：交易账户空白 + 满屏 JS 报错）
                    if (!page) {
                        acctDbg('no-page');
                        return;
                    }
                    const target = page as {
                        setAccount?: Function;
                        dock?: { setAccountCatalog?: Function };
                        symbol?: string;
                        cellSymbols?: string[];
                        activeCellIndex?: number;
                    };
                    // ★ 兜底：股票账户数据**不能**刷到期货页（反之亦然）——
                    //   连了富途后，期货图表页曾显示股票账户的资金 / 持仓 ✗
                    // ★ 多布局：`cell` 只喂**当前焦点格**（别格的账户数据丢弃 ✓）
                    const patchCell = (patch as { cell?: number }).cell;
                    const pageCell = target.activeCellIndex;
                    // 多布局：按**这一格的合约**判断品种（股票格 / 期货格混排 ✓）
                    const cellSymbols = target.cellSymbols;
                    const single = !cellSymbols || cellSymbols.length <= 1;
                    // ★ 用户**主动切换账户**推来的包带 `force` → 不看 cell，
                    //   否则"切了完全没反应"（用户实测 2026-11-18 ✗）
                    // ★ 单图（只有 1 格）：**永远不看 cell**（活跃格异常时也不能
                    //   把每拍刷新丢掉 → 账户卡片停在初始值 ✗）
                    const forced = !!(patch as { force?: boolean }).force;
                    if (!forced && !single && typeof patchCell === 'number'
                        && typeof pageCell === 'number'
                        && patchCell !== pageCell) {
                        acctDbg('drop-cell', target);
                        return;
                    }
                    // ★ 单图：直接用账户补丁自己的合约（`cellSymbols` 可能还没更新）
                    const pageSymbol = String(
                        (single
                            ? String((patch as { symbol?: string }).symbol || '')
                            : (typeof patchCell === 'number'
                                && cellSymbols?.[patchCell]))
                        || target.symbol || '');
                    if (kindOf === 'stock' && pageSymbol
                        && !/^(SH|SZ|HK|US|JP|SSE|SZSE|BSE)\./i.test(pageSymbol)) {
                        acctDbg('drop-stock', target);
                        return;
                    }
                    if (kindOf === 'futures' && pageSymbol
                        && /^(SH|SZ|HK|US|JP|SSE|SZSE|BSE)\./i.test(pageSymbol)) {
                        acctDbg('drop-futures', target);
                        return;
                    }
                    target.setAccount?.(patch as never);
                    acctDbg('applied', target);
                    // ★ 每页的账户目录跟着这一页的 key（下拉框选项才不是空 ✓）
                    const key = String((patch as { key?: string }).key || '');
                    const items = (this.accountKind as unknown as {
                        items?: unknown[] })?.items;
                    if (key && items?.length) {
                        target.dock?.setAccountCatalog?.({
                            ...(this.accountKind as object),
                            active: key,
                        });
                    }
                };
                // ★ 本地图表页**只吃本地模拟账户**（`type: 'local_account'`）：
                //   真实 / 实盘账户补丁不能盖掉它的本地资金卡（用户 2026-11-05 ✓）
                const localOk = String((patch as { type?: string }).type || '')
                    === 'local_account';
                const applyToLocal = (page: unknown): void => {
                    // ★ 双向隔离（用户 2026-11-05 截图：实时图表页显示的是
                    //   本地模拟账户的 100,000，而下拉框写着「快期模拟」✗）：
                    //   · 本地图表页只吃 `local_account`
                    //   · 实时图表页**只吃真实 / 实盘账户**（`local_account`
                    //     补丁不能再盖到实时页上）
                    if (page instanceof LocalChartPage) {
                        if (localOk) applyTo(page);
                        return;
                    }
                    if (localOk) return;
                    applyTo(page);
                };
                if (!symbol) {
                    this.pages.forEach(applyToLocal);
                    break;
                }
                // ★ 补丁带了 `page`（真实页签 id）→ **就发给那一页**：
                //   同一合约开多页（`chart:X~2`）时按 symbol 找会发错页 ✗
                const patchPage = String(
                    (patch as { page?: string }).page || '');
                let pageById = patchPage
                    ? this.pages.get(patchPage) : undefined;
                if (!pageById && patchPage) {
                    // 页注册 key 和 pageId 短暂不一致时按页面自己的 pageId 再找一遍 ✓
                    for (const item of this.pages.values()) {
                        if (this._pageIdOf(item) === patchPage) {
                            pageById = item;
                            break;
                        }
                    }
                }
                if (pageById) {
                    applyToLocal(pageById);
                } else {
                    if (patchPage) acctDbg('page-miss');
                    applyTo(this._chartPageFor(symbol));
                    applyToLocal(this._localPageFor(symbol));
                }
                console.info('[account] 补丁', {
                    symbol, page: patchPage,
                    cell: (patch as { cell?: number }).cell,
                    key: (patch as { key?: string }).key,
                    routed: pageById ? patchPage
                        : (this._pageIdOf(this._chartPageFor(symbol)) || ''),
                });
                break;
            }
            case 'log': {
                const text = String(patch.text || '');
                const level = String(patch.level || 'info');
                const ts = String(patch.ts || '');
                // ★ 所有日志：缓冲 + 独立日志页 + 底部面板（三处都有 ✓）
                this.logBuffer.push({ text, level, ts });
                if (this.logBuffer.length > LOG_BUFFER) {
                    this.logBuffer.splice(0,
                        this.logBuffer.length - LOG_BUFFER);
                }
                this.logPage?.append(text, level, ts);
                const page = this._chartPageFor(
                    String(patch.symbol || ''));
                if (page instanceof ChartPage) {
                    page.appendLog(text, level, ts);
                }
                for (const local of this.pages.values()) {
                    if (local instanceof LocalChartPage) local.appendLog(
                        text, level, ts);
                }
                break;
            }
            case 'table_rows': {
                // 表格跟随鼠标：后端按行重算后只更新 tbody ✓
                for (const page of this.pages.values()) {
                    (page as unknown as {
                        setTableRows?: (p: { key?: string;
                            rows?: string[][] }) => void;
                    }).setTableRows?.(patch as never);
                }
                break;
            }
            case 'local_replay_last': {
                // ★ 多周期回放：大周期格"正在合成那根"的指标值（后端重算 ✓）
                const pageId = String(patch.page || '');
                for (const page of this.pages.values()) {
                    if (!(page instanceof LocalChartPage)) continue;
                    if (pageId && this._pageIdOf(page) !== pageId) continue;
                    page.applyReplayLast(patch as never);
                }
                break;
            }
            case 'drawings': {
                // ★ 画线（`合约|周期` 一份）：实时 / 本地图表都可能用到 →
                //   广播给所有页面，由页面按 key 自己挑 ✓
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        page.applyDrawings(patch as never);
                    }
                }
                break;
            }
            case 'drawings_browser': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as any).applyDrawingBrowser?.(patch);
                    }
                }
                break;
            }
            case 'drawings_snapshots': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as any).applyDrawingsSnapshots?.(patch);
                    }
                }
                break;
            }
            case 'drawings_version_tree': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as any).applyDrawingsVersionTree?.(patch);
                    }
                }
                break;
            }
            case 'drawings_sync_export': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as any).applyDrawingsSyncExport?.(patch);
                    }
                }
                break;
            }
            case 'drawings_sync_import': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as any).applyDrawingsSyncImport?.(patch);
                    }
                }
                break;
            }
            case 'drawings_diff': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        page.applyDrawingsDiff?.(patch as never);
                    }
                }
                break;
            }
            case 'drawings_history': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        page.applyDrawingsHistory?.(patch as never);
                    }
                }
                break;
            }
            case 'drawings_patch': {
                // C 文档 patch 模型：按版本 + ops 增量同步 ✓
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        page.applyDrawingsPatch?.(patch as never);
                    }
                }
                break;
            }
            case 'indicator': {
                // ★ 多布局：补丁的 `symbol` 可能是**某一格的合约**（格子合约 ≠
                //   主 tab 名）→ 和 bars / positions 一样按布局反查页面，
                //   否则 `pages.get('chart:<格子合约>')` 找不到、整包丢掉 ✗
                for (const page of this._pagesForPatch(patch,
                                                       String(patch.symbol || ''))) {
                    if (!(page instanceof ChartPage)) continue;
                    const pageKey = this._pageIdOf(page);
                    if (pageKey && pageKey !== this.activeId) {
                        this._deferIndicatorPatch(page, patch);
                        continue;
                    }
                    const indCycle = Number(
                        (patch as { cycle?: unknown }).cycle) || 0;
                    if (indCycle > 0) {
                        page.adoptCellCycle(
                            Number((patch as { cell?: unknown }).cell ?? 0)
                                || 0, indCycle);
                    }
                    page.setIndicators(patch as never);
                    // ★ 页签上显示当前页面的策略（`DCE.pp2609 · test` ✓）
                    if ('strategy' in patch) {
                        const id = this._pageIdOf(page);
                        if (id) {
                            this._syncTabStrategy(id,
                                String(patch.strategy || ''));
                        }
                    }
                }
                break;
            }
            case 'indicator_jobs': {
                this._applyIndicatorJobs(patch);
                break;
            }
            case 'indicator_menu': {
                const incoming = (patch.items || []) as Array<Record<string, any>>;
                // ★ `open === false` = 后端**后台刷新**（启动时个人脚本扫完 /
                //   指标库建完的补推）→ 只缓存数据，**绝不弹菜单** ✗
                //   （用户 2026-12-09：启动后「搜索指标」面板自己弹出来）
                if (patch.open === false) {
                    this.indicatorMenuItems = incoming as never;
                    this.personalIndicators = incoming.filter(
                        (item) => String(item.key || '').startsWith('pi:')
                            || item.section === 'my_scripts'
                            || item.section === 'my_strategies') as never;
                    break;
                }
                // 编辑器保存后推的「个人指标」只是**刷新数据**，不该弹菜单 ✗
                if (patch.personal) {
                    this.personalIndicators = incoming as never;
                    break;
                }
                // 把之前存下的个人指标并进菜单（保存后不用重启就能加 ✓）
                const seen = new Set(incoming.map((item) => item.key));
                const items = incoming.concat(this.personalIndicators.filter(
                    (item) => !seen.has(item.key))) as Array<
                    Record<string, any>>;
                // 用户点「指标」拿到的那份 → 缓下来（下次点开也能秒出 ✓）
                this.indicatorMenuItems = items as never;
                const local = this._activeLocalPage();
                const page = this._activeChartPage();
                if (!local && !page) break;
                // ★「更多指标和策略」选择器开着时**别再弹下拉**（两个浮层叠着 ✗）
                //   用户 2026-12-09：有时点了 ＋ 之后「搜索指标」面板又冒出来
                if (local?.pickerVisible?.() || page?.pickerVisible?.()) break;
                const anchor = document.querySelector(
                    '.desk-chart-toolbar') as HTMLElement | null;
                const localCell = local?.activeCellIndex ?? 0;
                // ★ 实时图表也要带 `cell`：以前只给本地图表带 → 多布局下
                //   「指标」菜单永远加到第 1 格（其它格怎么点都加不进去 ✗）
                const chartCell = page?.activeCellIndex ?? 0;
                const target = local
                    ? local.symbolForCell(localCell)
                    : (patch.symbol || page?.symbol || '');
                const addCmd = local ? 'local_add_indicator' : 'add_indicator';
                const removeCmd = local ? 'local_remove_indicator'
                    : 'remove_indicator';
                void loadDeskExtrasBundle().then((bundle) => {
                    bundle.openIndicatorMenu(anchor, items as never,
                        (key, params) => this.send(addCmd, {
                            symbol: target, key, params, local: !!local,
                            cell: local ? localCell : chartCell,
                        }),
                        {
                            onImport: (kind) => this.send('pick_personal', { kind }),
                            onManage: () => this.send('personal_menu', {}),
                            onClear: () => this.send(removeCmd, {
                                symbol: target, key: '*', local: !!local,
                                cell: local ? localCell : chartCell,
                            }),
                        });
                }).catch(() => {
                    this.toast('warning', '指标菜单模块加载失败');
                });
                break;
            }
            // ---- 本地图表（静态 CSV + 本地模拟账户）----
            case 'tv_pinned': {
                // ★ 策略页固定合约 → 商品搜索框禁止切换（指标页为空 ✓）
                const pageId = String(patch.page || '');
                const pinned = ((patch.pinned || []) as unknown[])
                    .map((item) => String(item)).filter(Boolean);
                if (pageId) this.tvPinned.set(pageId, pinned);
                const target = this.pages.get(pageId);
                if (target instanceof LocalChartPage) {
                    target.setTvPinned(pinned);
                }
                break;
            }
            case 'local_data': {
                // ★ 记下**本地数据集**的名字：之后任何"打开这个名字"的入口
                //   都走本地图表（`openChart()` 里有拦截 ✓）
                const localItems = (patch.items || []) as Array<
                    Record<string, unknown>>;
                const localFolders = (patch.folders || []) as string[];
                const localTdx = (patch.tdx || {}) as Record<string, unknown>;
                this.localDataNames = new Set(
                    localItems.map((item) => String(item?.name || ''))
                        .filter(Boolean));
                this.localDataCache = {
                    items: localItems, folders: localFolders, tdx: localTdx };
                for (const page of this.pages.values()) {
                    if (page instanceof LocalChartPage) {
                        page.setLocalData(localItems as never,
                                          localFolders as never,
                                          localTdx as never);
                    }
                }
                // ★ 「指标和策略」页的「🔍 本地数据」搜索也要这份列表
                //   （含通达信 period / 条数 → 顶部市场 chips ✓）
                this.tvPage?.setLocalItems(localItems, localTdx);
                // ★ 离线启动：自动加载第一个内置 CSV（有数据才有意义 ✓）
                if (this.pendingLocalAutoLoad) {
                    this.pendingLocalAutoLoad = false;
                    const items = (patch.items || []) as Array<Record<string, any>>;
                    const first = items.find((item) => item.source === '内置')
                        || items[0];
                    const active = this._activeLocalPage();
                    if (first?.name && active) {
                        // 走页面自己的 `loadLocal` → 同一份数据只发一次
                        // local_load（避免和随后 ui_action name 重复加载 ✓）
                        active.loadLocal(String(first.name));
                    }
                }
                break;
            }
            case 'local_tdx': {
                for (const page of this.pages.values()) {
                    if (page instanceof LocalChartPage) {
                        page.setTdxList(patch as never);
                    }
                }
                // ★ 「指标和策略」页的默认数据搜索也能翻通达信 ✓
                this.tvPage?.setTdxList(patch as Record<string, unknown>);
                break;
            }
            case 'local_kline': {
                const name = String(patch.name || '');
                // ★ 本地图表可多开：优先按补丁里的 `page`（= 发起加载的那一页，
                //   这时它还没加载过这份 CSV，按名字是找不到的 ✗）；
                //   没带 `page` 才按 CSV 名路由到所有正在显示它的页 ✓
                const target = this._localPageById(String(patch.page || ''));
                let pages = target ? [target] : this._localPagesFor(name);
                // ★ 虚拟数据名（多周期派生：`<CSV>#<周期>`）没有任何页"正在显示"
                //   它 → 按名字找不到页面，补丁会被丢掉 ✗ → 兜底给当前页 ✓
                if (!pages.length && !target) {
                    const active = this.pages.get(this.activeId);
                    if (active instanceof LocalChartPage) pages = [active];
                }
                const cells = Array.isArray(patch.cells)
                    ? patch.cells.map((cell: unknown) => Number(cell) || 0)
                    : [Number(patch.cell) || 0];
                for (const page of pages) {
                    for (const cell of cells) {
                        page.setLocalBars({ ...patch, cell } as never);
                    }
                }
                if (name && pages.length) {
                    this.home?.recordRecent(name, name, 'local');
                }
                break;
            }
            case 'local_indicator': {
                const symbol = String(patch.symbol || '');
                const target = this._localPageById(String(patch.page || ''));
                let pages = target ? [target] : this._localPagesFor(symbol);
                // ★ 同上：虚拟多周期数据名找不到页面时兜底给当前页 ✓
                if (!pages.length && !target) {
                    const active = this.pages.get(this.activeId);
                    if (active instanceof LocalChartPage) pages = [active];
                }
                for (const page of pages) {
                    page.setCellLocalIndicators(
                        Number(patch.cell) || 0, patch as never);
                }
                // ★ 页签上显示这一页的策略（`本地图表1 · test` ✓）
                const strategy = patch.strategy as unknown;
                if (strategy !== undefined) {
                    const name = typeof strategy === 'string' ? strategy
                        : String((strategy as { name?: string } | null)?.name
                            || '');
                    for (const page of pages) {
                        this._syncTabStrategy(page.pageId, name);
                    }
                }
                break;
            }
            case 'local_account': {
                for (const page of this.pages.values()) {
                    if (page instanceof LocalChartPage) {
                        page.setLocalAccount(patch as never);
                    }
                }
                break;
            }
            case 'personal_menu':
                void loadDeskExtrasBundle().then((bundle) => {
                    bundle.showPersonalManager(
                        (patch.items || []) as Array<{ category: string;
                            path: string; kind: string }>,
                        (category) => this.send('drop_personal', { category }));
                }).catch(() => {
                    this.toast('warning', '个人指标策略管理加载失败');
                });
                break;
            case 'symbol_search': {
                // 报价页搜索框也能用（「其他市场」列表 ✓）
                // 报价页搜索框的「其他市场」列表（不管当前在哪个 tab ✓）
                this.quotePage?.setGlobalResults((patch.items || []) as never);
                const page = this._activeChartPage();
                if (page) {
                    page.setSearchResults(
                        (patch.items || []) as never,
                        (patch.markets || []) as never,
                        String(patch.market || ''),
                        Number(patch.total || 0),
                        !!patch.loading);
                }
                break;
            }
            case 'fs_list':
                // ★ 「另存为」对话框的目录列表（任意目录 ✓）
                {
                    const page = (this.pages.get(this.activeId) || null) as
                        | ChartPage | LocalChartPage | null;
                    const owner = page?.editorPanel
                        || this._editorPanels()[0];
                    (owner as unknown as {
                        setSaveList?: (payload: unknown) => void;
                    } | undefined)?.setSaveList?.(patch);
                }
                break;
            case 'editor_files':
            case 'editor_file':
            case 'editor_saved':
            case 'editor_check':
            case 'explorer':
            case 'explorer_op':
            case 'explorer_personal':
            case 'editor_formatted':
            case 'editor_formatted_range':
            case 'checkpoints':
            case 'checkpoint_diff':
            case 'checkpoint_restored':
            case 'editor_drafts':
            case 'editor_conflict':
            case 'dev_tool':
            case 'debug_state':
            case 'terminal_output':
            case 'terminal_data':
            case 'terminal_mode':
            case 'terminal_paste':
            case 'repl_result':
            case 'editor_external':
            case 'editor_edits_applied':
            case 'editor_deleted':
            {
                // 看盘窗口 / 本地图表 / **PI 独立界面**都有编辑器 ✓
                const page = (this.pages.get(this.activeId) || null) as
                    | ChartPage | LocalChartPage | null;
                // ★ 图表右侧栏 PI 会话页点文件链接 → 本页只读预览消费，不打开编辑器 ✓
                if (patch.type === 'editor_file') {
                    const side = page as unknown as {
                        previewEditorFile?: (file: Record<string, unknown>) => boolean;
                    };
                    if (side?.previewEditorFile?.(
                            (patch.file || {}) as Record<string, unknown>)) break;
                }
                const panel = page?.editorPanel
                    || this._editorPanels()[0];
                if (!panel) break;
                if (patch.type === 'editor_files') {
                    // 老补丁（个人指标 / 策略两栏）已被资源管理器取代 → 忽略 ✓
                    break;
                } else if (patch.type === 'editor_file') {
                    panel.setFile?.((patch.file || {}) as never);
                } else if (patch.type === 'editor_saved') {
                    // ★ 「另存」：临时页签换成真实路径（之后就是普通覆盖保存 ✓）
                    const from = String((patch as { from?: string }).from || '');
                    const to = String(patch.path || '');
                    if (from && to && from !== to) {
                        panel.adoptPath?.(from, to,
                                          String(patch.text || ''));
                    }
                    panel.markSaved?.(to, undefined,
                        Number((patch as { mtime?: number }).mtime || 0));
                    if (typeof patch.text === 'string') {
                        panel.setFormatted?.(String(patch.path || ''),
                                           String(patch.text), 'save');
                    }
                } else if (patch.type === 'editor_check') {
                    panel.setCheck?.(String(patch.path || ''),
                                   (patch.result || {}) as never);
                } else if (patch.type === 'explorer') {
                    panel.setExplorer?.(patch as never);
                } else if (patch.type === 'explorer_personal') {
                    panel.setPersonalKind?.((patch.kind || '') as never);
                } else if (patch.type === 'editor_formatted') {
                    panel.setFormatted?.(String(patch.path || ''),
                                       String(patch.text || ''),
                                       String(patch.tool || 'basic'));
                } else if (patch.type === 'editor_formatted_range') {
                    panel.setFormattedRange?.(String(patch.path || ''),
                                            String(patch.text || ''));
                } else if (patch.type === 'checkpoints') {
                    panel.setCheckpoints?.(patch as Record<string, unknown>);
                } else if (patch.type === 'checkpoint_diff') {
                    panel.applyCheckpointDiff?.(patch as Record<string, unknown>);
                } else if (patch.type === 'checkpoint_restored') {
                    panel.applyCheckpointRestored?.(patch as Record<string, unknown>);
                } else if (patch.type === 'editor_drafts') {
                    panel.setDrafts?.(patch as Record<string, unknown>);
                } else if (patch.type === 'editor_conflict') {
                    panel.applyConflict?.(patch as Record<string, unknown>);
                } else if (patch.type === 'dev_tool') {
                    panel.setDevTool?.(patch as Record<string, unknown>);
                } else if (patch.type === 'debug_state') {
                    panel.setDebugState?.(patch as never);
                } else if (patch.type === 'terminal_output') {
                    panel.setTerminalOutput?.(String(patch.text || ''));
                } else if (patch.type === 'terminal_data') {
                    // ★ 真终端（xterm.js）：base64 的原始字节 ✓
                    panel.setTerminalData?.(String(
                        (patch as { b64?: string }).b64 || ''));
                } else if (patch.type === 'terminal_mode') {
                    panel.setTerminalMode?.(patch as never);
                } else if (patch.type === 'terminal_paste') {
                    panel.setTerminalPaste?.(String(
                        (patch as { text?: string }).text || ''));
                } else if (patch.type === 'terminal_cwd') {
                    // ★ 用户 2026-11：`cd ..` 之后输入框前面的目录要跟着变 ✓
                    panel.setTerminalCwd?.(String(patch.cwd || ''));
                } else if (patch.type === 'repl_result') {
                    panel.setReplResult?.(String(patch.output || ''),
                                        patch.ok === false ? 'error' : '');
                } else if (patch.type === 'editor_deleted') {
                    panel.remove?.(String(patch.path || ''));
                } else if (patch.type === 'editor_external') {
                    panel.setExternalResult?.(patch as Record<string, unknown>);
                } else if (patch.type === 'editor_edits_applied') {
                    (panel as unknown as {
                        setEditsApplied?: (p: Record<string, unknown>) => void;
                    }).setEditsApplied?.(patch as Record<string, unknown>);
                }
            }
            case 'pi_status':
                this._piVersion = String(
                    (patch as { piVersion?: string }).piVersion || '');
                // ★ PI 安装状态 / 版本也发给编辑器和悬浮窗 / 右侧栏会话页 ✓
                for (const panel of this._piTargets()) {
                    panel.piOnPatch?.(patch);
                }
                this.piFloat?.piOnPatch(patch);
                break;
            case 'pi_confirm': {
                void this._handlePiConfirm(patch as Record<string, unknown>);
                break;
            }
            case 'ai_files':
            case 'pi_sessions':
            case 'pi_session':
            case 'pi_history':
            case 'pi_attach_uploaded':
            case 'pi_attach_result':
            case 'pi_event':
            case 'pi_options':
            case 'pi_undo':
            case 'pi_usage':
            case 'pi_context':
            case 'pi_proposal':
            case 'pi_proposal_closed':
            case 'pi_models':
            case 'pi_skills':
            case 'pi_skills_search':
            case 'pi_skills_install':
            case 'pi_deleted':
            case 'pi_imported':
            case 'pi_paste':
            // ★ PI 右键菜单的「剪贴板有没有内容」（用户 2026-12-26）✓
            case 'clipboard_state': {
                // ★ PI 助手：所有带编辑器的页面都收（图表页 + PI 独立界面 + 右侧栏 PI 会话页 ✓）
                for (const panel of this._piTargets()) {
                    panel.piOnPatch?.(patch);
                }
                this.piFloat?.piOnPatch(patch);
                // ★ 任务完成 → 右上角全局提醒（用户在看盘 / 改策略时也看得到 ✓）
                this._notifyPiTask(patch as Record<string, unknown>);
                break;
            }
            case 'ai_ping': {
                // 模型对话框里的「测试连接」用 ✓
                for (const panel of this._editorPanels()) {
                    panel.piPingResult?.(patch);
                }
                if (patch.ok) {
                    this.toast('success',
                        `PI 连接正常（${String(patch.model || '')} · `
                        + `${Number(patch.ms || 0)} ms）`);
                } else {
                    this.toast('warning',
                        `PI 连接失败：${String(patch.error || '')}`);
                }
                break;
            }
            case 'ai_insert_code': {
                const page = (this.pages.get(this.activeId) || null) as
                    | ChartPage | LocalChartPage | null;
                page?.editorPanel?.insertAtCursor(String(patch.code || ''));
                break;
            }
            case 'ask_folder': {
                // ★ 选择目录一律走**系统**对话框（后端 `choose_directory`）：
                //   这里只在极端情况下（没 GUI / 没 tkinter）提示，不再让用户
                //   手输路径（用户要求 ✓）
                this.toast('warning',
                    '当前环境没有系统文件夹对话框：请用桌面版，'
                    + '或把目录放到默认位置（设置 → 本地文件）');
                break;
            }
            case 'history_bars': {
                const page = this._activeChartPage();
                page?.prependHistory((patch.bars || []) as never,
                                     !!patch.exhausted,
                                     Number(patch.cell || 0) || 0);
                break;
            }
            case 'sprite': {
                // 键盘精灵的搜索结果（空格键 → 指标 / 策略 / 合约 / 股票 ✓）
                const page = this._activeChartPage();
                const local = this._activeLocalPage();
                const hint = String(patch.text || '')
                    ? `共 ${Number(patch.total || 0)} 项 · `
                      + '↑↓ 选择 · Enter 确认 · Esc 关闭'
                    : '↑↓ 选择 · Enter 确认 · Esc 关闭';
                const queryText = String(patch.text || '');
                if (local) {
                    local.setSpriteResults((patch.items || []) as never, hint,
                                           queryText);
                } else if (page) {
                    page.setSpriteResults((patch.items || []) as never, hint,
                                          queryText);
                }
                break;
            }
            case 'default_realtime': {
                // 「＋ → 实时图表」：天勤连接后默认打开主力 / 上期所第一个合约；
                // 未连接时后端返回空 symbol → 空白图表 + 商品搜索 ✓
                if (!this.pendingRealtime) break;
                this.pendingRealtime = false;
                const symbol = String(patch.symbol || '');
                if (symbol) {
                    this.openChart(symbol, {
                        name: String(patch.name || '实时图表'),
                        forceNew: this.pendingRealtimeNew,
                    });
                } else {
                    this._openBlankChartFallback(this.pendingRealtimeNew);
                }
                break;
            }
            case 'symbol_index': {
                // 全市场索引建好了 → 让搜索框显示 chips（几万个合约 ✓）
                const page = this._activeChartPage();
                if (page) {
                    page.setSearchMarkets((patch.markets || []) as never,
                                          Number(patch.count || 0));
                }
                break;
            }
            case 'switch_symbol': {
                // ★ 本地图表切换合约会额外推一条 `switch_symbol{local:true}`
                //   → 不能拿它去改实时图表页（会把同合约实时页的指标清掉 ✗）
                if (patch.local) break;
                // ★ 多布局：只换**某一格**的合约（商品搜索 / 键盘精灵 ✓）
                if (typeof patch.cell === 'number') {
                    const page = this._chartPageFor(String(patch.old || ''));

                    if (page instanceof ChartPage) {
                        page.setCellSymbol(Number(patch.cell),
                                           String(patch.new || ''),
                                           String(patch.name || ''));
                    }
                    break;
                }
                this._renameChart(String(patch.old || ''),
                                  String(patch.new || ''),
                                  String(patch.name || ''));
                break;
            }
            case 'favorites': {
                if (patch.kind === 'strategy') {
                    this.strategyFavorites = (patch.items || []) as never;
                } else {
                    this.favorites = (patch.items || []) as never;
                }
                const strategies = (patch.strategies || []) as never;
                void strategies;
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage ||
                        page instanceof LocalChartPage) {
                        page.setFavorites(this.favorites,
                                          this.strategyFavorites);
                    }
                }
                break;
            }
            case 'indicator_picker': {
                const page = this._activeChartPage();
                const local = this._activeLocalPage();
                if (local) local.setPicker(patch as never);
                else if (page) page.setPicker(patch as never);
                break;
            }
            case 'templates': {
                // ★ 右键「我的模板」在**任意**图表页都要能列出模板 →
                //   下发给所有图表 / 本地图表页（列表很小，无压力 ✓）
                const rows = (patch.items || []) as never;
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                            || page instanceof LocalChartPage) {
                        page.setTemplates(rows);
                    }
                }
                break;
            }
            case 'layout': {
                if (patch.local) {
                    const local = this._activeLocalPage();
                    if (local) {
                        if (!this._localLayoutQueue) this._localLayoutQueue = [];
                        try {
                            (local as any).applyLayout(patch as never, () => {
                                const pending = this._localLayoutQueue || [];
                                this._localLayoutQueue = null;
                                for (const item of pending) {
                                    try { this.applyPatch(item as never); }
                                    catch (error) {
                                        console.warn(
                                            '[desk] 本地布局补丁重放失败', error);
                                    }
                                }
                                // ★ 布局应用完 → 恢复这份布局那会儿的右侧栏状态 ✓
                                try {
                                    (local as any).restoreSidePanel?.();
                                } catch { /* ignore */ }
                            });
                        } catch (error) {
                            this._localLayoutQueue = null;
                            throw error;
                        }
                    }
                    break;
                }
                for (const page of this._pagesForPatch(patch,
                                                       String(patch.symbol || ''))) {
                    if (page instanceof ChartPage) {
                        page.applyLayout(patch as never);
                        // ★ 布局应用完 → 恢复这份布局那会儿的右侧栏状态 ✓
                        try {
                            (page as unknown as {
                                restoreSidePanel?: () => void })
                                .restoreSidePanel?.();
                        } catch { /* ignore */ }
                    }
                }
                break;
            }
            case 'layout_named': {
                const local = !!patch.local;
                const pageId = String(patch.page || '');
                let page: unknown = pageId ? this.pages.get(pageId) : undefined;
                if (!page) {
                    page = local ? this._activeLocalPage()
                        : this._chartPageFor(String(patch.symbol || ''));
                }
                const targetId = page
                    ? (this._pageIdOf(page as never) || pageId) : pageId;
                const name = String(patch.name || '');
                const key = String(patch.key || name);
                if (page) {
                    (page as unknown as {
                        setBoundLayout?: (k: string, n?: string) => void;
                    }).setBoundLayout?.(key, name);
                }
                if (targetId) this._setLayoutTabName(targetId, name);
                // ★ 用户 2026-12-25：保存（或应用）了**命名布局** → 这一页的状态
                //   已经存进布局里了 → 关它时别再弹「还没有保存到工作区，
                //   关闭后将被删除」✗（工作区 = 页签集合快照，只在退出时存）
                if (targetId) this._markTabLayoutSaved(targetId);
                break;
            }
            case 'layouts': {
                // ★ 本地 / 实时布局分开：按 patch.local 路由（不能用"当前激活
                //   页"判断 —— 切换 tab 时会把另一边的列表写进来 ✗）
                // ★ 2026-12-24：**广播给所有同类页面**。以前只喂
                //   `_activeChartPage()` / `_activeLocalPage()`（= 当前激活页）→
                //   补丁到达那一刻激活页不是图表页（刚切过页 / 弹窗）就整条丢掉 →
                //   「保存了布局，可布局管理里看不到」✗（用户实测）
                const wantLocal = !!patch.local;
                const layoutItems = (patch.items || []) as never;
                const layoutText = String(patch.exportText || '');
                for (const item of this.pages.values()) {
                    const match = wantLocal
                        ? item instanceof LocalChartPage
                        : item instanceof ChartPage;
                    if (!match) continue;
                    try {
                        (item as unknown as {
                            setLayouts?: (rows: never, text: string) => void;
                        }).setLayouts?.(layoutItems, layoutText);
                    } catch (error) {
                        console.warn('[desk] 布局列表补丁失败', error);
                    }
                }
                // ★ 首页「布局」面板也要收到（本地 / 实时靠 patch.local 区分 ✓）
                this.home?.setLayouts(patch as never);
                break;
            }
            case 'replay': {
                const page = this._chartPageFor(String(patch.symbol || ''));
                if (page instanceof ChartPage) page.setReplay(patch as never);
                break;
            }
            case 'cycle': {
                // ★ 后端拒绝换周期时（有策略 / 取不到数据）推这个补丁 →
                //   工具栏**退回原周期**（用 `adoptCellCycle`：只改显示、不回传 ✗）
                const symbol = String(patch.symbol || '');
                const cycle = Number(patch.cycle) || 0;
                const cell = Number(patch.cell ?? 0) || 0;
                if (cycle > 0) {
                    for (const page of this._chartPagesFor(symbol)) {
                        page.adoptCellCycle(cell, cycle);
                    }
                }
                break;
            }
            case 'chart_type': {
                const symbol = String(patch.symbol || '');
                for (const page of this._chartPagesFor(symbol)) {
                    page.setChartType(String(patch.kind || 'candle'));
                }
                break;
            }
            case 'footprint': {
                const symbol = String(patch.symbol || '');
                for (const page of this._chartPagesFor(symbol)) {
                    page.applyFootprint(patch as Record<string, any>);
                }
                break;
            }
            case 'volume_profile_intrabar': {
                const pageId = String((patch as Record<string, any>).page || '');
                const targets = pageId && this.pages.has(pageId)
                    ? [this.pages.get(pageId)]
                    : [...this.pages.values()];
                for (const page of targets) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as unknown as {
                            applyVolumeProfileIntrabar?: (
                                item: Record<string, any>) => void;
                        }).applyVolumeProfileIntrabar?.(
                            patch as Record<string, any>);
                    }
                }
                break;
            }
            case 'external_signal': {
                this.opsPage?.apply(patch);
                const item = (patch.item || {}) as Record<string, any>;
                const symbol = String(item.symbol || '');
                if (symbol) {
                    for (const page of this._chartPagesFor(symbol)) {
                        page.addExternalSignalMarker(item);
                    }
                    const side = String(item.side || '').toLowerCase();
                    const sideText = side === 'buy' || side === 'long'
                        ? '买/多' : (side === 'sell' || side === 'short'
                            ? '卖/空' : (side || '信号'));
                    const price = item.price === null || item.price === undefined
                        ? '' : ` @ ${item.price}`;
                    this.toast('info', `外部信号：${symbol} ${sideText}${price}`
                        + (item.label ? `（${item.label}）` : ''));
                }
                break;
            }
            case 'alerts': {
                const items = (patch.items || []) as never;
                const alertLog = (patch.log || []) as never;
                this.alertLogCache = Array.isArray(alertLog)
                    ? alertLog as Array<Record<string, unknown>> : [];
                this.quotePage?.setAlertLog(this.alertLogCache);
                const templates = Array.isArray(patch.templates)
                    ? patch.templates as Array<Record<string, unknown>> : [];
                this.alertCenter?.setAlerts(items,
                    patch.can_undo_batch === true,
                    Number(patch.undo_batch_count || 0),
                    patch.can_redo_batch === true,
                    Number(patch.redo_batch_count || 0));
                const symbol = String(patch.symbol || '');
                const page = this._chartPageFor(symbol);
                if (page instanceof ChartPage) page.setAlerts(items, alertLog);
                for (const item of this.pages.values()) {
                    if (item instanceof ChartPage && item !== page) {
                        item.setAlerts(items, alertLog);
                    }
                    if (templates.length) {
                        (item as unknown as {
                            sideRail?: { setAlertTemplates?: (
                                rows: Array<Record<string, unknown>>) => void };
                        }).sideRail?.setAlertTemplates?.(templates);
                    }
                }
                // ★ 本地图表的预警是**页面自己管**的（本地数据没有行情源，
                //   触发也在前端判定）→ 不再把实时页的预警灌进去 ✗
                //   （以前会把别的页的预警显示到本地图表上，点删除还会删错 ✓）
                break;
            }
            case 'alert_templates': {
                const templates = Array.isArray(patch.items)
                    ? patch.items as Array<Record<string, unknown>> : [];
                for (const item of this.pages.values()) {
                    (item as unknown as {
                        sideRail?: { setAlertTemplates?: (
                            rows: Array<Record<string, unknown>>) => void };
                    }).sideRail?.setAlertTemplates?.(templates);
                }
                break;
            }
            case 'local_alerts': {
                // ★ 本地预警按 CSV 保存；只交给拥有该 CSV 的本地图表页 ✓
                const symbol = String(patch.symbol || '');
                const items = (patch.items || []) as Array<Record<string, unknown>>;
                for (const page of this.pages.values()) {
                    if (page instanceof LocalChartPage) {
                        page.setLocalAlerts(symbol, items);
                    }
                }
                break;
            }
            case 'chart_adjust': {
                const mode = String(patch.mode || 'none');
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage || page instanceof LocalChartPage) {
                        (page as unknown as {
                            setChartAdjust?: (value: string) => void;
                        }).setChartAdjust?.(mode);
                    }
                }
                if (!patch.ok && patch.error) {
                    this.toast('warning', String(patch.error));
                }
                break;
            }
            case 'alert_prefs': {
                const prefs = {
                    sound: patch.alert_sound !== false,
                    desktop: patch.alert_desktop !== false,
                };
                setAlertSoundEnabled(prefs.sound);
                this.quotePage?.setAlertPrefs?.(prefs);
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage || page instanceof LocalChartPage) {
                        (page as unknown as {
                            setAlertPrefs?: (value: typeof prefs) => void;
                        }).setAlertPrefs?.(prefs);
                    }
                }
                break;
            }
            case 'alert_order_result': {
                for (const page of this.pages.values()) {
                    if (page instanceof LocalChartPage) {
                        (page as unknown as {
                            setLocalAlertOrderResult?: (
                                value: Record<string, unknown>) => void;
                        }).setLocalAlertOrderResult?.(
                            patch as Record<string, unknown>);
                    }
                }
                break;
            }
            case 'alert_fired': {
                if (!this._alertDndActive()) playAlertBeep();
                for (const page of this.pages.values()) {
                    try {
                        if (page instanceof ChartPage
                                || page instanceof LocalChartPage) {
                            (page as any).flashAlertLines?.(
                                String(patch.symbol || ''));
                        }
                    } catch { /* ignore */ }
                }
                const firedMessage = String(patch.message || '').trim();
                const firedCombo = String(patch.condition_summary || '').trim();
                // ★ 指标线 / 无操作预警只提示，不弹下单确认 ✓
                const firedAction = String(patch.action || 'none').toLowerCase();
                if (firedAction === 'none' || firedAction === '') {
                    const info = appT('{symbol} 预警已触发（{price}）', {
                        symbol: patch.symbol,
                        price: fmtPrice(patch.price, patch.decimals),
                    })
                        + (firedCombo
                            ? ' · ' + appT('组合条件：{condition}', { condition: firedCombo })
                            : '')
                        + (firedMessage ? ` · ${firedMessage}` : '')
                        + (patch.repeat ? ' · ' + appT('重复触发') : '');
                    this.toast('info', info);
                    break;
                }
                // ★ 价格按**合约小数位**显示（`decimals` 由后端 price_tick 推 ✓）
                const account = String(patch.account || '');
                const where = translateUiText(String(patch.account_label || ''))
                    || appT('当前账户');
                const lines = [
                    appT('{symbol} 触发预警 {price}（最新 {last}）', {
                        symbol: patch.symbol,
                        price: fmtPrice(patch.price, patch.decimals),
                        last: fmtPrice(patch.last, patch.decimals),
                    }),
                    ...(firedCombo
                        ? [appT('组合条件：{condition}', { condition: firedCombo })] : []),
                    ...(firedMessage
                        ? [appT('提醒：{message}', { message: firedMessage })] : []),
                    ...(patch.repeat
                        ? [appT('重复触发（冷却 {minutes} 分钟）', {
                            minutes: Math.max(1, Math.round(Number(patch.repeat_interval || 60) / 60)),
                        })] : []),
                    ...(patch.oco_group
                        ? [appT('OCO 组：{group}（其它括号腿自动暂停）', {
                            group: String(patch.oco_group),
                        })] : []),
                    ...(patch.auto_order
                        ? [appT('自动下单计划：已启用（需二次确认）')] : []),
                    appT('触发账户：{account}', { account: where }),
                    appT('→ 下单？'),
                ];
                const alertText = lines.join('\n');
                void uiConfirm(alertText, {
                    title: appT('预警触发'),
                    danger: true,
                }).then((ok) => {
                    if (ok) this._executeAlertOrder(patch, account);
                });
                break;
            }
            case 'theme':
                if (patch.theme) this.applyTheme(patch.theme);
                break;
            case 'trading': {
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage) {
                        page.setTrading(!!patch.enabled, !!patch.real);
                    }
                }
                break;
            }
            case 'toast': {
                const toastPatch = patch as BackendMessagePatch;
                const actionItems = Array.isArray(patch.actions)
                    ? (patch.actions as ToastAction[]).map((item) => ({
                        ...item,
                        label: backendTranslateText(item.label),
                    }))
                    : undefined;
                this.toast(String(patch.level || 'info'),
                           backendText(toastPatch, 'text'),
                           actionItems,
                           patch.detail
                               ? backendTranslateText(patch.detail) : undefined,
                           patch.placement === 'top' ? 'top' : 'bottom');
                break;
            }
            case 'exports': {
                const items = (patch.items || []) as ExportItem[];
                this.exportHistory = items;
                this.quotePage?.setExports(items);
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                        (page as unknown as {
                            setExports?: (rows: ExportItem[]) => void;
                        }).setExports?.(items);
                    }
                }
                // ★ 「查看最近导出」按钮点了 → 列表回来了，弹菜单 ✓
                if (this.exportsAnchor) {
                    const anchor = this.exportsAnchor;
                    this.exportsAnchor = null;
                    this._renderExportsMenu(anchor);
                }
                break;
            }
            case 'status':
                this._applyServerStatusPatch(patch as BackendMessagePatch);
                break;
            case 'market_status': {
                // ★ A8 前半：行情状态 / 失败原因 / 重试（只给匹配的图表页）✓
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                            || page instanceof LocalChartPage) {
                        (page as unknown as {
                            setMarketStatus?: (payload: unknown) => void;
                        }).setMarketStatus?.(patch);
                    }
                }
                break;
            }
            case 'market_sources': {
                // 行情源状态快照 → 右侧「行情源状态」面板 / 状态条 Sources ✓
                for (const page of this.pages.values()) {
                    if (page instanceof ChartPage
                            || page instanceof LocalChartPage) {
                        (page as unknown as {
                            setMarketSources?: (payload: unknown) => void;
                        }).setMarketSources?.(patch);
                    }
                }
                break;
            }
            default:
                // unknown patches are ignored on purpose (forward compatible)
                break;
        }
        this._setStatus();
    }

    /** 「最近导出」菜单的锚点（等 `exports` 补丁回来再弹 ✓） */
    private exportsAnchor: HTMLElement | null = null;

    /**
     * 设置页「查看最近导出」→ 弹一份**可操作的**菜单 ✓
     *
     * 用户 2026-12-08：这个按钮以前只发 `exports` 命令，后端把列表推回来
     * 却没有任何界面用它 → 点了"没反应" ✗。现在先拉一次最新列表，补丁回来
     * 后在按钮下方弹出：每个文件「打开」/「打开文件夹」+ 清空记录。
     */
    openExportsMenu(anchor: HTMLElement): void {
        this.exportsAnchor = anchor;
        this.send('exports', {});
    }

    /** `exports` 补丁到了 → 把菜单画出来（`openExportsMenu()` 触发的）✓ */
    private _renderExportsMenu(anchor: HTMLElement): void {
        const items = this.exportHistory || [];
        const rows: MenuItem[] = [];
        if (!items.length) {
            rows.push({ label: '还没有导出过文件', disabled: true });
        } else {
            rows.push({ label: '最近导出（点一条打开）', disabled: true,
                        separator: true });
            for (const item of items.slice(0, 12)) {
                const path = String(item.path || '');
                const name = String(item.name || path.split(/[\/]/).pop()
                    || path);
                const meta = [
                    item.format ? String(item.format).toUpperCase() : '',
                    item.rows ? `${Number(item.rows)} 行` : '',
                    item.at ? String(item.at) : '',
                ].filter(Boolean).join(' · ');
                rows.push({
                    label: meta ? `${name}  · ${meta}` : name,
                    run: () => this.send('open_export', { path }),
                });
            }
            rows.push({ label: '打开导出文件夹', separator: true,
                        run: () => this.send('open_export', {
                            path: String(items[0].path || ''), folder: true }) });
            rows.push({ label: '清空导出历史（文件保留）',
                        run: () => this.send('exports_clear', {}) });
        }
        showMenuBelow(anchor, rows);
    }

    /** 最近导出的文件（后端 `exports` 补丁；供外部 SDK 读 ✓） */
    get exports(): ExportItem[] {
        return this.exportHistory;
    }

    /**
     * PI 助手**完成任务** → 右上角全局提醒（用户 2026-12-17 要求 ✓）
     *
     * 以前「跑完了」只体现在 PI 页面 / 悬浮窗里 → 用户在看盘、改策略、
     * 看图时根本不知道对话已经结束。现在任何页面都能看到这张卡片，
     * 点一下直接跳到那个会话 ✓
     */
    /** PI 危险工具确认卡 → desk 自有模态（拒绝 / 超时都不执行）✓ */
    private async _handlePiConfirm(patch: Record<string, unknown>): Promise<void> {
        const id = String(patch.confirm_id || patch.proposal_id || '');
        if (!id) return;
        const tool = String(patch.tool || 'desk 工具');
        const risk = String(patch.risk || '').trim();
        const summary = String(patch.summary || '').trim();
        const detail = String(patch.detail || '').trim();
        const message = [
            `操作：${tool}${risk ? `（${risk}）` : ''}`,
            summary ? `参数：${summary}` : '',
            detail,
            '确认后才会执行；拒绝或关闭确认框不会产生任何操作。',
        ].filter(Boolean).join('\n');
        let accept = false;
        try {
            accept = await uiConfirm(message, {
                title: 'PI 危险操作确认',
                danger: true,
                confirmText: '确认执行',
                cancelText: '拒绝',
            });
        } catch { accept = false; }
        try {
            this.send('pi_proposal_resolve', { proposal_id: id, accept });
        } catch { /* ignore */ }
    }

    private _notifyPiTask(patch: Record<string, unknown>): void {
        void loadDeskExtrasBundle().then((bundle) => {
            const notice = bundle.piTaskNotice(patch);
            if (!notice) return;
            // ★ 用户 2026-12-26：**程序内一律提醒** —— 以前「PI 页面 / 悬浮窗在眼前
            //   就不弹」（`_piInFront()`），现在无论当前在哪个页面，只要这一轮和
            //   大模型交互结束了（done / stopped / error）就弹右上角提醒 ✓
            //   ⚠ 程序外（窗口不在前台）仍由后端桌面卡片 + 任务栏闪烁负责 → 保持不变 ✓
            // ★ 用户 2026-12-18：desk 不在前台（最小化 / 在用别的软件）→ 交给后端的
            //   **桌面右上角提醒 + 任务栏闪烁**，应用内不再弹（避免两处都冒出来 ✓）
            if (!this._windowInFront()) return;
            // 同一次结束不弹两次（`stopped` + `done{cancelled}` 会挨着来 ✓）
            const key = `${notice.sessionId}|${notice.event}`;
            const now = Date.now();
            if (key === this.piNoticeKey && now - this.piNoticeAt < 4000) return;
            this.piNoticeKey = key;
            this.piNoticeAt = now;
            this.showPiNotice(notice);
        }).catch(() => { /* 提醒模块加载失败不打断 PI */ });
    }

    /**
     * desk 窗口**在不在前台**（没最小化、也没切到别的软件）✓
     *
     * 用户 2026-12-18：不在前台时由后端弹**桌面右上角提醒**（参考 Zed）所以
     * 应用内这张卡片就不再出现（不然回来时会看到两张 ✓）。
     */
    private _windowInFront(): boolean {
        try {
            if (document.visibilityState === 'hidden') return false;
            return document.hasFocus();
        } catch {
            return true;
        }
    }

    /** 右上角「PI 助手 · 任务已完成」卡片（点一下跳到那个会话 ✓） */
    showPiNotice(notice: PiTaskNotice): void {
        if (!this.root) return;
        this._closePiNotice();
        const box = document.createElement('div');
        box.className = `desk-pi-notice${notice.failed ? ' failed' : ''}`;
        box.title = notice.text;
        const body = document.createElement('div');
        body.className = 'desk-pi-notice-body';
        const title = document.createElement('div');
        title.className = 'desk-pi-notice-title';
        title.textContent = notice.title;
        const text = document.createElement('div');
        text.className = 'desk-pi-notice-text';
        text.textContent = notice.text;
        body.append(title, text);
        const close = document.createElement('button');
        close.className = 'desk-pi-notice-close';
        close.textContent = '×';
        close.title = '关闭提醒';
        close.addEventListener('click', (event) => {
            event.stopPropagation();
            this._closePiNotice();
        });
        box.append(body, close);
        box.addEventListener('click', () => {
            this._closePiNotice();
            try {
                const page = this.openPiWorkspace();
                if (notice.sessionId) {
                    page.editorPanel.openPiSession(notice.sessionId);
                }
            } catch { /* ignore */ }
        });
        this.root.appendChild(box);
        this.piNoticeEl = box;
        window.setTimeout(() => box.classList.add('on'), 10);
        // 停留久一点（12s / 出错 15s）：用户可能正在看盘，别一闪就没了 ✓
        this.piNoticeTimer = window.setTimeout(
            () => this._closePiNotice(), notice.failed ? 15000 : 12000);
    }

    private _closePiNotice(): void {
        if (this.piNoticeTimer) {
            window.clearTimeout(this.piNoticeTimer);
            this.piNoticeTimer = 0;
        }
        const box = this.piNoticeEl;
        this.piNoticeEl = null;
        if (!box) return;
        box.classList.remove('on');
        window.setTimeout(() => box.remove(), 250);
    }

    /** 预警是否处于通知中心的免打扰时段（前端 beep 用 ✓） */
    private _alertDndActive(now = Date.now()): boolean {
        return notifyDndActive(
            (this.settingsValues as Record<string, unknown>)
                .quote_heatmap_notify_dnd,
            'alert', now);
    }

    /** 同步图表侧栏 / 报价页工具栏的通知免打扰徽标 ✓ */
    private _syncChartNotifyDnd(now = Date.now()): void {
        const cfg = (this.settingsValues as Record<string, unknown>)
            .quote_heatmap_notify_dnd;
        const probe = notifyDndActive(cfg, 'probe', now);
        const alert = notifyDndActive(cfg, 'alert', now);
        const active = probe || alert;
        const label = active ? '免打扰'
            + (alert ? ' · 预警' : '') + (probe ? ' · 探测' : '') : '';
        for (const page of this.pages.values()) {
            const rail = (page as unknown as {
                sideRail?: { setNotifyDnd?: (
                    active: boolean, label?: string) => void };
            }).sideRail;
            rail?.setNotifyDnd?.(active, label);
        }
        this.quotePage?.setNotifyDndBadge?.(active, probe, alert);
    }

    toast(level: string, text: string, actions?: ToastAction[],
          detail?: string, placement: 'bottom' | 'top' = 'bottom'): void {
        const box = document.createElement('div');
        // `top` = 顶部中间（体检 / 校验类提示用 ✓）
        box.className = `desk-toast ${level}${placement === 'top' ? ' top' : ''}`;
        const line = document.createElement('div');
        line.className = 'desk-toast-text';
        line.textContent = backendTranslateText(text);
        if (detail) {
            line.title = detail;                 // 完整路径（小字 / 悬浮 ✓）
            box.title = detail;
        }
        box.appendChild(line);
        // ★ 有按钮 → 整块可点（容器默认 `pointer-events: none` 不挡图表 ✓）
        if (actions && actions.length) box.classList.add('actionable');
        for (const action of actions || []) {
            const button = document.createElement('button');
            button.className = 'desk-toast-action';
            const label = backendTranslateText(action.label);
            button.textContent = label;
            button.title = action.payload?.path
                ? String(action.payload.path) : label;
            button.addEventListener('click', () => {
                box.remove();
                runToastAction(action, (cmd, payload) => {
                    this.send(cmd, payload);
                });
            });
            box.appendChild(button);
        }
        this.root.appendChild(box);
        window.setTimeout(() => box.classList.add('on'), 10);
        // 有按钮 → 多留一会（够点 ✓）
        const ttl = actions && actions.length ? 9000 : 4000;
        window.setTimeout(() => {
            box.classList.remove('on');
            window.setTimeout(() => box.remove(), 250);
        }, ttl);
    }

    toggleTheme(): void {
        // 顶栏按钮：按主题列表循环切换（含新主题；「跟随系统」在设置页选 ✓）
        const order = THEME_IDS.slice();
        const at = order.indexOf(this.themeSetting as never);
        const next = order[(at + 1) % order.length] || DEFAULT_THEME;
        this.applyTheme(next);
        this.send('set_theme', { theme: this.theme });
    }

    /** 启动动画（`desk.html` 内联脚本）已经判定出来的主题 ✓ */
    private _splashTheme(): 'light' | 'dark' | null {
        try {
            const value = document.documentElement.getAttribute(
                'data-splash-theme');
            return value === 'light' || value === 'dark' ? value : null;
        } catch {
            return null;
        }
    }

    private _readTheme(): ThemeSetting | null {
        try {
            const value = String(window.localStorage.getItem(THEME_KEY) || '');
            return value === 'system' || isThemeId(value) ? value : null;
        } catch {
            return null;
        }
    }

    /** 代理页里点链接：`postMessage` 回来 → 用同一个 tab 继续代理 ✓ */
    private _installWebNav(): void {
        window.addEventListener('message', (event) => {
            const data = (event.data || {}) as Record<string, unknown>;
            const target = String(data.__deskWebNav || '');
            if (!target) return;
            // ★ 只接受 desk 自己网页 tab 里的 iframe —— 外部页面 / 任意
            //   `window.postMessage` 不能借这里让后端抓任意 URL ✓
            const frames = Array.from(this.root.querySelectorAll(
                'iframe.desk-web-frame')) as HTMLIFrameElement[];
            if (!frames.some((frame) => frame.contentWindow === event.source)) {
                return;
            }
            this.openWebPage(target);
        });
    }

    /** 网页页签：`url → tab id`（同一个网址只开一个 ✓） */
    private readonly webTabs = new Map<string, string>();
    private webSeq = 0;
    /** 官网固定用这一个 tab（点几次都只有一个 ✓） */
    private static readonly SITE_TAB_ID = 'web:site';
    private static readonly SITE_HOSTS = ['minibt.cn', 'www.minibt.cn'];

    /**
     * 拦截页面里所有 `http(s)` 链接（**悬停文档里的网址**也在内 ✓）：
     * 直接 `preventDefault`，改成在顶栏开一个新 tab 用 iframe 打开。
     *
     * 不拦的话 webview 会**整个导航走**，再也回不到 desk 界面 ✗
     */
    private _installLinkGuard(): void {
        const open = (url: string) => this.openWebPage(url);
        document.addEventListener('click', (event) => {
            const target = event.target as HTMLElement | null;
            const anchor = target?.closest?.('a[href]') as HTMLAnchorElement
                | null;
            if (!anchor) return;
            const href = String(anchor.getAttribute('href') || '');
            if (!/^https?:\/\//i.test(href)) return;   // 站内锚点 / 自定义协议放过
            event.preventDefault();
            event.stopPropagation();
            open(href);
        }, true);
        // 中键 / Ctrl+点击 / 拖拽 也不会把页面导航走 ✓
        document.addEventListener('mousedown', (event) => {
            const anchor = (event.target as HTMLElement | null)
                ?.closest?.('a[href]') as HTMLAnchorElement | null;
            if (!anchor) return;
            const href = String(anchor.getAttribute('href') || '');
            if (!/^https?:\/\//i.test(href)) return;
            if (event.button === 1 || event.ctrlKey || event.metaKey) {
                event.preventDefault();
                open(href);
            }
        }, true);
    }

    /** 在顶栏开一个网页 tab（iframe 加载；加载不了可以用「系统浏览器」兜底 ✓） */
    /**
     * 在**顶栏**开一个网页 tab（iframe）；同一个网址只开一个，官网固定一个 ✓
     *
     * 内容由**后端抓取**（`web_page` 命令）后塞进 `srcdoc` —— 直接
     * `<iframe src>` 会被站点的 `X-Frame-Options` / CDN 的「禁止嵌入」拦掉 ✗
     */
    openWebPage(rawUrl: string): string {
        const url = String(rawUrl || '').trim();
        if (!/^https?:\/\//i.test(url)) return '';
        let host = '';
        try {
            host = new URL(url).host.toLowerCase();
        } catch {
            host = '';
        }
        const bare = host.replace(/^www\./, '');
        const isSite = DeskApp.SITE_HOSTS.includes(host) || bare === 'minibt.cn';
        let id: string;
        if (isSite) {
            // ★ 官网：**有且只有一个 tab**，再点只是把地址换过去 ✓
            id = DeskApp.SITE_TAB_ID;
            if (!this.tabs.has(id)) this._createWebTab(url, host, id);
        } else {
            const existing = this.webTabs.get(url);
            if (existing && this.tabs.has(existing)) {
                this.activate(existing);
                return existing;
            }
            id = `web:${++this.webSeq}`;
            this._createWebTab(url, host, id);
        }
        this.webTabs.set(url, id);
        // Qt 壳有 `deskweb://` 代理（剥掉 X-Frame-Options）→ **直接加载整页** ✓
        const proxy = (window as unknown as { __deskWebProxy?: boolean })
            .__deskWebProxy;
        if (proxy) {
            const page = (this.pages.get(id) as unknown as
                { element: HTMLElement } | undefined)?.element;
            if (page) {
                page.dataset.webUrl = url;
                const hint = page.querySelector('.desk-web-hint') as
                    HTMLElement | null;
                if (hint) hint.style.display = 'none';
                let local = url;
                try {
                    const parsed = new URL(url);
                    local = `deskweb://${parsed.host}${parsed.pathname}`
                        + `${parsed.search}`;
                } catch {
                    local = url;
                }
                const frame = page.querySelector('iframe') as
                    HTMLIFrameElement | null;
                if (frame) {
                    frame.removeAttribute('srcdoc');
                    frame.style.display = '';
                    frame.src = local;
                }
                const label = page.querySelector('.desk-web-url') as
                    HTMLElement | null;
                if (label) {
                    label.textContent = url;
                    label.title = url;
                }
            }
            this.activate(id);
            return id;
        }
        this._loadWebPage(id, url);
        this.activate(id);
        return id;
    }

    /** 真正建一个网页 tab 的骨架（内容稍后由 `_loadWebPage` 填 ✓） */
    private _createWebTab(url: string, host: string, id: string): string {
        this.webTabs.set(url, id);
        const isSite = DeskApp.SITE_HOSTS.includes(host)
            || host.replace(/^www\./, '') === 'minibt.cn';
        const label = isSite ? '官网' : (host || url);
        const page = document.createElement('div');
        page.className = 'desk-web-page';
        page.dataset.webUrl = url;
        const safeUrl = escapeHtml(url);
        const safeLabel = escapeHtml(label);
        page.innerHTML = `
            <div class="desk-web-bar">
                <span class="desk-web-title" title="${safeUrl}">${safeLabel}</span>
                <span class="desk-web-url" title="${safeUrl}">正在加载…</span>
                <button class="desk-btn desk-btn-sm" data-web-reload
                    title="重新加载">重新加载</button>
                <button class="desk-btn desk-btn-sm" data-web-external
                    title="用系统浏览器打开（网页禁止被嵌入时用 ✓）">系统浏览器</button>
            </div>
            <div class="desk-web-body">
                <div class="desk-web-hint">正在抓取页面…</div>
                <iframe class="desk-web-frame" style="display:none"></iframe>
            </div>`;
        page.querySelector('[data-web-reload]')?.addEventListener('click', () => {
            const target = String(page.dataset.webUrl || url);
            const proxy = (window as unknown as { __deskWebProxy?: boolean })
                .__deskWebProxy;
            const frame = page.querySelector('iframe') as
                HTMLIFrameElement | null;
            if (proxy && frame) {
                frame.src = frame.src;               // 直接 reload ✓
                return;
            }
            this._loadWebPage(id, target);
        });
        page.querySelector('[data-web-external]')
            ?.addEventListener('click', () => this.send('open_url', {
                url: String(page.dataset.webUrl || url),
            }));
        page.style.display = 'none';
        this.stack.appendChild(page);
        // `activate()` 调的是 `page.show()/hide()` → 包一层最小页面对象 ✓
        const wrapper = {
            element: page,
            show: () => { page.style.display = 'flex'; },
            hide: () => { page.style.display = 'none'; },
        };
        this.pages.set(id, wrapper as never);
        this._addTab({ id, label, kind: 'web' });
        return id;
    }

    /** 让后端抓 HTML → `srcdoc` 显示（不再被 `X-Frame-Options` 拦 ✓） */
    private _loadWebPage(id: string, url: string): void {
        const page = (this.pages.get(id) as unknown as
            { element: HTMLElement } | undefined)?.element;
        if (!page) return;
        page.dataset.webUrl = url;
        const frame = page.querySelector('iframe') as HTMLIFrameElement | null;
        const hint = page.querySelector('.desk-web-hint') as HTMLElement | null;
        const urlLabel = page.querySelector('.desk-web-url') as HTMLElement
            | null;
        if (urlLabel) {
            urlLabel.textContent = url;
            urlLabel.title = url;
        }
        if (frame) {
            frame.style.display = 'none';
            frame.removeAttribute('srcdoc');
            frame.removeAttribute('src');
        }
        if (hint) {
            hint.style.display = '';
            hint.textContent = '正在抓取页面…';
        }
        this.send('web_page', { url, id });
    }

    /** 后端抓好了：塞进 iframe（失败就去掉提示，让用户点「系统浏览器」） */
    setWebPage(patch: Record<string, any>): void {
        const id = String(patch.id || '');
        const page = (this.pages.get(id) as unknown as
            { element: HTMLElement } | undefined)?.element;
        if (!page) return;
        const frame = page.querySelector('iframe') as HTMLIFrameElement | null;
        const hint = page.querySelector('.desk-web-hint') as HTMLElement | null;
        const urlLabel = page.querySelector('.desk-web-url') as HTMLElement
            | null;
        const finalUrl = String(patch.final || patch.url || '');
        if (urlLabel && finalUrl) {
            urlLabel.textContent = finalUrl;
            urlLabel.title = finalUrl;
        }
        if (patch.ok && frame) {
            page.dataset.webUrl = finalUrl || page.dataset.webUrl || '';
            if (hint) hint.style.display = 'none';
            frame.style.display = '';
            frame.srcdoc = String(patch.html || '');
            return;
        }
        const reason = String(patch.error || '抓取失败');
        if (hint) {
            hint.style.display = '';
            hint.textContent = `这个页面抓不下来（${reason}）—— 点右上角「系统浏览器」打开`;
        }
        this.toast('warning', `网页加载失败：${reason}`, [], undefined, 'top');
    }

    private _installShortcuts(): void {
        document.addEventListener('keydown', (event) => {
            if (event.key === 'Escape') {
                closeMenu();
                this.preview?.hide();
                return;
            }
            const mod = event.ctrlKey || event.metaKey;
            // ★ 全局命令面板：`Ctrl/⌘ + P`
            //   以前是 `Ctrl+K`，而编辑器的「注释」是 VS Code 同款的
            //   `Ctrl+K Ctrl+C` 两段式 → 第一段就被命令面板吃掉了
            //   （在编辑器里按注释会弹出面板 ✗）。`preventDefault()` 同时
            //   抵掉浏览器的 `Ctrl+P` 打印对话框 ✓
            if (mod && !event.altKey && !event.shiftKey
                && (event.key === 'p' || event.key === 'P')) {
                event.preventDefault();
                this.openPalette();
                return;
            }
            if (mod && (event.key === 'w' || event.key === 'W')) {
                if (this.activeId !== HOME_TAB_ID) {
                    event.preventDefault();
                    this.closeTab(this.activeId);
                }
                return;
            }
            if (event.altKey && !mod && (event.key === 'g'
                    || event.key === 'G')) {
                const page = this._activeLocalPage()
                    || this._activeChartPage();
                if (page) {
                    event.preventDefault();
                    (page as any).promptGotoTime?.();
                }
                return;
            }
            if (event.altKey && !mod && (event.key === 'l'
                    || event.key === 'L')) {
                const page = this._activeLocalPage()
                    || this._activeChartPage();
                if (page) {
                    event.preventDefault();
                    (page as any).jumpLatest?.();
                }
                return;
            }
            if (event.key === 'F10') {
                // ★ 用户 2026-11-08：F10 = 当前图表的**标的资讯**（同 A 股软件 ✓）
                // ★ 用户 2026-11-25：本地图表用不到「资讯 / 财务」→ F10 在本地
                //   图表页**不可用**（实时图表保持正常 ✓）
                if (this._activeLocalPage()) return;
                event.preventDefault();
                this._openSymbolInfoFromChart();
                return;
            }
            if (event.key === 'F1') {
                // ★ AI 悬浮窗：**F1**（用户 2026-11-08 —— `Ctrl+Alt+A` 被微信
                //   截图快捷键抢走了，按了没反应 ✗）
                event.preventDefault();
                if (this.piFloat) this.piFloat.toggle();
                else this.openPiFloat();
                return;
            }
            if (mod && event.key === 'Tab') {
                const ids = [...this.tabs.keys()];
                if (ids.length < 2) return;
                event.preventDefault();
                const index = ids.indexOf(this.activeId);
                this.activate(ids[(index + 1) % ids.length]);
            }
        });
    }

    /** 给仍声明旧版 `'light' | 'dark'` 参数的组件传当前主题 ID（运行时值保留完整 ID）✓ */
    private _themeArg(): 'light' | 'dark' {
        return this.theme as unknown as 'light' | 'dark';
    }

    applyTheme(theme: 'light' | 'dark' | ThemeSetting): void {
        const requested = theme;
        const setting = normalizeThemeSetting(requested);
        const effective = resolveTheme(setting, isSystemDark());
        this.themeSetting = setting;
        this.theme = effective;
        // ★ 覆盖（底色 / 对比度 / 强调色）交给派生引擎（无覆盖 = 预设逐字节不变）✓
        setThemeOverrideState({
            contrast: this.themeContrast,
            background: this.themeBg || null,
            accent: this.accent || null,
            polarity: this.themeBg ? surfacePolarity(this.themeBg) : '',
        });
        // 运行时保留完整主题 ID（graphite / nord / solarized-light ...）；
        // 类型上沿用旧的 `'light' | 'dark'` 是为了兼容大量旧组件签名 ✓
        theme = effective as unknown as 'light' | 'dark';
        const mode = themeMode(effective);
        const light = mode === 'light';
        // ★ 主题 CSS 变量（html + body；body 覆盖 body.theme-light 的旧变量）✓
        const vars = themeCssVars(effective);
        // 上一轮写过、这一轮没有的变量（如点了「恢复默认」）→ 清掉 ✓
        for (const name of this.appliedThemeVars) {
            if (name in vars) continue;
            for (const node of [document.documentElement, document.body]) {
                node.style.removeProperty(name);
            }
        }
        this.appliedThemeVars = Object.keys(vars);
        for (const node of [document.documentElement, document.body]) {
            for (const [name, value] of Object.entries(vars)) {
                node.style.setProperty(name, value);
            }
            node.setAttribute('data-desk-theme', effective);
            node.setAttribute('data-desk-theme-setting', setting);
        }
        this.root.setAttribute('data-desk-theme', effective);
        this.logo.innerHTML = deskLogo(theme);
        this.home?.applyTheme(theme);
        this.quotePage?.applyTheme(theme);
        this.logPage?.setTheme(theme);
        this.settingsPage?.setTheme?.(theme);
        this.palette?.applyTheme(theme);
        // ★ 不要再写页面白名单了：以前漏了 `PiPage`（PI 独立界面的代码页）
        //   → 切浅色主题时那边的 CodeMirror 还是黑的（用户 2026-11-08 实测 ✗）。
        //   现在按「有没有 applyTheme」鸭子类型统一调用，以后新页面自动跟随 ✓
        for (const page of this.pages.values()) {
            const apply = (page as unknown as {
                applyTheme?: (value: 'light' | 'dark') => void;
            }).applyTheme;
            if (typeof apply !== 'function') continue;
            try {
                apply.call(page, theme);
            } catch (error) {
                // 单个页面出错不影响其它页面切主题 ✓
                console.warn('applyTheme failed', error);
            }
        }
        if (this.tvPage) this.tvPage.applyTheme(theme);
        this.piFloat?.setTheme(theme);
        this.root.classList.toggle('theme-light', light);
        this.root.classList.toggle('theme-dark', !light);
        document.body.classList.toggle('theme-light', light);
        document.body.classList.toggle('theme-dark', !light);
        // 切主题后 body 的 CSS 变量会重新生效 → 把用户主题色再压回去 ✓
        this._applyAccent(this.accent);
        // ★ 启动动画有**深色 / 浅色两套**：主题一确定就同步过去
        //   （Qt 壳的 `__deskConfig` 是页面加载后才注入 → 这里兜住 ✓）
        try {
            (globalThis as unknown as {
                __deskSplashTheme?: (theme: string, background?: string)
                    => void,
            }).__deskSplashTheme?.(theme, String(vars['--desk-bg'] || ''));
        } catch {
            /* 启动动画已经收场 → 忽略 */
        }
        // ★ 设置页「应用主题」下拉**就地**同步（不重画整页）：
        //   以前只在 `settings` 补丁里同步，而下拉有焦点时那次重画会被跳过 →
        //   下拉显示旧值，再选同一个值浏览器不触发 change → "没反应" ✗
        //   （用户 2026-12-08）
        try {
            this.settingsValues = {
                ...this.settingsValues, app_theme: setting, theme: effective,
            };
            this.settingsPage?.syncTheme(setting);
        } catch {
            /* 设置页还没建好 / 已销毁 → 忽略 ✓ */
        }
        try {
            window.localStorage.setItem(THEME_KEY, requested);
        } catch {
            /* 隐私模式忽略 */
        }
    }

    /** 看盘 tab 换合约：tab / page / button 的 key 一起换 ✓ */
    private _renameChart(oldSymbol: string, newSymbol: string,
                         name = ''): void {
        if (!oldSymbol || !newSymbol || oldSymbol === newSymbol) return;
        const page = this._chartPageFor(oldSymbol);
        if (!(page instanceof ChartPage)) return;
        const oldId = this._pageIdOf(page) || `chart:${oldSymbol}`;
        // ★ 重复页（`chart:X~2`）切合约后也要**唯一**的 key（别撞主页 ✗）
        const newId = this._uniqueChartId(`chart:${newSymbol}`);
        // 切换合约：先把旧指标的线 / 副图 / 图例清干净，
        // 后端随后推的 indicator 补丁按新合约重建（否则旧的线会留在图上 ✗）
        page.resetIndicators();
        page.resetForSymbol();
        // ★ 页签 id 必须**先**定好再改合约：
        //   `setSymbol()` 里会 `setCellSymbol()` / `resetForSymbol()` 等，
        //   某些分支会 `_syncLayoutToBackend()` —— 那时 pageId 若还是
        //   `chart:<新合约>`（不带 `~N`）就会把**这一页的布局**写进第一页，
        //   于是第一页格 2 变成了这一页的合约（用户 2026-11-20 实测 ✗）
        page.setPageId(newId);
        page.setSymbol(newSymbol, name);
        // ★ 格 1 的合约也要一起换（`cellSymbols` / 交易标的 / 画线键）：
        //   以前只调 `setSymbol()`（只改标题）→ 键盘精灵切合约后
        //   **交易账户的交易页 / 画线** 还挂在旧合约上 ✗（用户实测 2026-11-03）
        page.setCellSymbol(0, newSymbol, name);

        this.pages.delete(oldId);
        this.pages.set(newId, page);
        const tab = this.tabs.get(oldId);
        if (tab) {
            this.tabs.delete(oldId);
            tab.id = newId;
            tab.symbol = newSymbol;
            tab.label = newSymbol;
            // ★ `baseLabel` 也要换：策略名后缀 / 主题刷新时是
            //   `baseLabel + 后缀` 拼回去的 → 不改的话标签会被拼回旧合约 ✗
            tab.baseLabel = newSymbol;
            this.tabs.set(newId, tab);
        }
        const button = this.buttons.get(oldId);
        if (button) {
            button.dataset.id = newId;
            const label = button.firstElementChild;
            if (label) label.textContent = newSymbol;
            this.buttons.delete(oldId);
            this.buttons.set(newId, button);
        }
        if (this.activeId === oldId) {
            this.activeId = newId;
            for (const [key, item] of this.buttons) {
                item.classList.toggle('on', key === newId);
            }
        }
        // ★ 换合约后**必须重新上报 ui_state**：WS 合帧层按客户端 scope
        //   （激活页 + 合约）过滤 kline / indicator / book 等高频补丁；
        //   以前这里没上报 → 后端还按旧合约过滤 → 新合约 K 线全部被丢掉，
        //   图只剩水印（用户 2026-12-23 实测：初始化正常，切合约后空白）✗
        this._sendUiState();
        this.send('focus_chart', { symbol: newSymbol, page: newId });
        this._setStatus();
    }

    /** 把时间区间广播给其它图表 tab（不同周期也对得上 ✓） */
    private _broadcastRange(sourceId: string, from: number, to: number): void {
        if (this._rangeLock) return;
        this._rangeLock = true;
        try {
            for (const [id, page] of this.pages) {
                if (id === sourceId) continue;
                if (page instanceof ChartPage
                        || page instanceof LocalChartPage) {
                    page.applyTimeRange(from, to);
                }
            }
        } finally {
            this._rangeLock = false;
        }
    }

    private _rangeLock = false;

    private _activeChartPage(): ChartPage | null {
        const page = this.pages.get(this.activeId);
        return page instanceof ChartPage ? page : null;
    }

    /** 按补丁里的 symbol 找**精确**图页；旧合约的迟到补丁绝不落到新合约 ✓ */
    /**
     * 补丁对应哪一格：优先用后端给的 `cell`，没有就按**合约反查** ✓
     *
     * 多布局里第 2..N 格的持仓 / 挂单补丁带的是**该格自己的合约**（和主 tab
     * 不同），没带 `cell` 时以前一律画到第 1 格 → 右图永远看不到自己的持仓线 ✗
     */
    private _cellOfPatch(page: ChartPage, patch: Record<string, unknown>,
                         symbol: string): number {
        if (typeof patch.cell === 'number') {
            return Math.max(0, Number(patch.cell));
        }
        return Math.max(0, page.cellIndexOf(symbol));
    }

    /**
     * 「按合约」找**所有**实时图表页（同一合约可以开多页 ✓）
     *
     * 后端行情补丁（kline / book / position / trading_state / …）只带 `symbol`
     * → 以前只喂「激活页」，同合约的**另一页**永远收不到（表现为：切过去是
     * 空的 / 停在旧数据 / 只有 2 根 K 线 ✗）。现在广播给每一页 ✓
     */
    /** 在图表侧栏「触发记录」里定位审计记录（可在当前页不切页） ✓ */
    private focusAuditLogInRail(record: Record<string, unknown>,
                                activate = false): boolean {
        if (!record || typeof record !== 'object') return false;
        const candidates: Array<[string, unknown]> = [];
        const active = this.pages.get(this.activeId);
        if (active) candidates.push([this.activeId, active]);
        for (const [id, page] of this.pages.entries()) {
            if (id !== this.activeId) candidates.push([id, page]);
        }
        for (const [id, page] of candidates) {
            if (!(page instanceof ChartPage)
                && !(page instanceof LocalChartPage)) continue;
            const rail = (page as unknown as {
                sideRail?: { focusAuditLog?: (
                    record: Record<string, unknown>) => boolean };
            }).sideRail;
            if (!rail || typeof rail.focusAuditLog !== 'function') continue;
            if (rail.focusAuditLog(record)) {
                if (activate) this.activate(id);
                return true;
            }
        }
        if (activate) {
            this.toast('warning', '请先打开一个图表页，侧栏才有触发记录');
        }
        return false;
    }

    private _chartPagesFor(symbol: string): ChartPage[] {
        const text = String(symbol || '');
        const out: ChartPage[] = [];
        for (const page of this.pages.values()) {
            if (!(page instanceof ChartPage)) continue;
            if (!text || page.symbol === text
                || page.cellIndexOf(text) >= 0) {
                out.push(page);
            }
        }
        return out;
    }

    /** 补丁按 `page`（页签 id）精确路由；没有 `page` 才按合约广播 ✓ */
    private _deferBucket(pageId: string): {
        kline: Map<number, Record<string, any>>;
        indicator: Array<Record<string, any>>;
    } {
        let bucket = this.deferredChartPatches.get(pageId);
        if (!bucket) {
            bucket = { kline: new Map(), indicator: [] };
            this.deferredChartPatches.set(pageId, bucket);
        }
        return bucket;
    }

    private _deferKlinePatch(page: ChartPage,
                             patch: Record<string, any>): void {
        const pageId = this._pageIdOf(page);
        if (!pageId) return;
        const bucket = this._deferBucket(pageId);
        const symbol = String(patch.symbol || '');
        const cells = klinePatchCells(patch);
        let targets = cells.length ? cells : [Number(patch.cell ?? -1)];
        if (!cells.length && !(targets[0] >= 0)) {
            const at = page.cellIndexOf(symbol);
            if (at > 0) targets = [at];
            else if (at < 0 && page.cellCount > 1) return;
            else targets = [0];
        }
        for (const cell of targets) {
            const normalized: Record<string, any> = {
                ...patch, cell,
            };
            delete normalized.cells;
            const prev = bucket.kline.get(cell);
            const replace = patch.replace !== false;
            if (prev && !replace) {
                const mergedBars = [
                    ...(Array.isArray(prev.bars) ? prev.bars : []),
                    ...(Array.isArray(patch.bars) ? patch.bars : []),
                ];
                const trimmed = mergedBars.length > 5000
                    ? mergedBars.slice(-5000) : mergedBars;
                bucket.kline.set(cell, {
                    ...prev, ...normalized, cell,
                    bars: trimmed,
                    replace: prev.replace !== false,
                });
            } else {
                bucket.kline.set(cell, normalized);
            }
        }
    }

    private _deferIndicatorPatch(page: ChartPage,
                                 patch: Record<string, any>): void {
        const pageId = this._pageIdOf(page);
        if (!pageId) return;
        const bucket = this._deferBucket(pageId);
        bucket.indicator.push({ ...patch });
        if (bucket.indicator.length > 40) bucket.indicator.shift();
    }

    /** 切回隐藏页时补渲染期间积压的 K 线 / 指标补丁 ✓ */
    private _flushDeferredChartPatches(pageId: string): void {
        const bucket = this.deferredChartPatches.get(pageId);
        if (!bucket) return;
        this.deferredChartPatches.delete(pageId);
        const page = this.pages.get(pageId);
        if (!(page instanceof ChartPage)) return;
        for (const [cell, patch] of bucket.kline) {
            page.setCellBars(cell,
                (Array.isArray(patch.bars) ? patch.bars : []) as never,
                patch.replace !== false,
                Number(patch.cycle) || undefined);
        }
        for (const patch of bucket.indicator) {
            const indCycle = Number(patch.cycle) || 0;
            if (indCycle > 0) {
                page.adoptCellCycle(Number(patch.cell ?? 0) || 0, indCycle);
            }
            page.setIndicators(patch as never);
            if ('strategy' in patch) {
                const id = this._pageIdOf(page);
                if (id) {
                    this._syncTabStrategy(id,
                        String(patch.strategy || ''));
                }
            }
        }
    }

    private _executeAlertOrder(patch: Record<string, any>, account: string): void {
        if (account === 'local') {
            // 本地图表 = 本地模拟账户（`local_sim` 记账，不动真账户 ✓）
            const side = String(patch.action || 'buy');
            this.send('local_order', {
                symbol: patch.symbol,
                side: side === 'close' ? 'sell' : side,
                offset: side === 'close' ? 'close' : 'open',
                volume: patch.qty || 1, qty: patch.qty || 1,
                price: patch.price,
                alert_id: patch.id,
                label: '预警触发',
            });
            return;
        }
        this.send('place_order', {
            symbol: patch.symbol, side: patch.action || 'buy',
            volume: patch.qty || 1, price: patch.price,
            alert_id: patch.id,
            // ★ 必须带上「创建预警那一页 / 那一格」的账户 ✓
            account, page: patch.page || '',
            cell: patch.cell,
            offset: String(patch.action || '') === 'close'
                ? 'close' : 'open',
        });
    }

    private _pagesForPatch(patch: Record<string, unknown>,
                           symbol: string): ChartPage[] {
        const pageId = String(patch.page || '');
        if (pageId) {
            const page = this.pages.get(pageId);
            if (page instanceof ChartPage) return [page];
            // ★ 兜底：页注册的 key 和 `pageId` 短暂不一致时（`open_tab`
            //   刚建页 / `setPageId()` 刚落）按页面自己的 `pageId` 再找一遍，
            //   否则补丁被**静默丢弃**（图表一片空白，很难排查 ✗）
            for (const item of this.pages.values()) {
                if (item instanceof ChartPage && item.pageId === pageId) {
                    return [item];
                }
            }
            return [];
        }
        return this._chartPagesFor(symbol);
    }

    /** 同一合约可以开多页：`chart:X` / `chart:X~2` / `chart:X~3`… ✓ */
    private _uniqueChartId(base: string): string {
        if (!this.tabs.has(base)) return base;
        for (let seq = 2; seq < 100; seq += 1) {
            const id = `${base}~${seq}`;
            if (!this.tabs.has(id)) return id;
        }
        return `${base}~${Date.now()}`;
    }

    private _chartPageFor(symbol: string): ChartPage | null {
        const active = this._activeChartPage();
        // ★ 同一合约开多页（`chart:X` / `chart:X~2`）→ 补丁优先给**激活页**
        if (active && (!symbol || active.symbol === symbol)) return active;
        const exact = this.pages.get(`chart:${symbol}`);
        if (exact instanceof ChartPage) return exact;
        if (!symbol) return active;
        // 再按 `symbol` 找一遍（重复页的 key 带 `~N`，exact 查不到 ✓）
        const sameSymbol = [...this.pages.values()].filter(
            (page): page is ChartPage => page instanceof ChartPage
                && page.symbol === symbol);
        if (sameSymbol.length) return sameSymbol[0];
        // ★ 多布局：第 2..N 格的补丁带的是**该格自己的合约**，而页面 key 是
        //   主 tab 合约 → 以前这里返回 null，整个补丁被丢掉（右图没有持仓线 ✗）。
        //   再按「哪一页的布局里有这个合约」找一遍（优先当前页 ✓）
        const matched = [...this.pages.values()].filter(
            (page): page is ChartPage => page instanceof ChartPage
                && page.cellIndexOf(symbol) >= 0);
        return matched.find((page) => page === active) || matched[0] || null;
    }

    /** 按「格数据名 / 页签 symbol」找本地图表页（账户补丁路由用 ✓） */
    private _localPageFor(symbol: string): LocalChartPage | null {
        const text = String(symbol || '');
        if (!text) return this._activeLocalPage();
        const direct = this.pages.get(`local:${text}`);
        if (direct instanceof LocalChartPage) return direct;
        for (const page of this.pages.values()) {
            if (!(page instanceof LocalChartPage)) continue;
            if (page.symbol === text) return page;
            if (page.cellNames.some((name) => name === text)) return page;
        }
        return null;
    }

    private _activeLocalPage(): LocalChartPage | null {
        const page = this.pages.get(this.activeId);
        return page instanceof LocalChartPage ? page : null;
    }

    get activePageId(): string { return this.activeId; }

    /** 渲染后端 status 补丁（保留原文以便切换语言时重算 ✓） */
    private _applyServerStatusPatch(patch: BackendMessagePatch): void {
        this.serverStatusPatch = patch;
        this.serverStatus = backendText(patch, 'text');
        this.status.textContent = this.serverStatus;
        for (const page of this.pages.values()) {
            if (page instanceof ChartPage || page instanceof LocalChartPage) {
                (page as unknown as {
                    setChartStatusFromServer?: (text: string) => void;
                }).setChartStatusFromServer?.(this.serverStatus);
            }
        }
    }

    private _setStatus(): void {
        const page = this.pages.get(this.activeId);
        const transport = this.transport;
        const detail = page instanceof ChartPage ? ` · ${page.symbol}` : '';
        const base = this.serverStatus
            ? `${this.serverStatus} · ${transport.kind}`
            : transport.kind;
        this.status.textContent = `${base}${detail}`;
    }
}

/**
 * 价格 → 文本：按合约小数位 + 千分位（预警弹窗 / 日志用 ✓）
 */
export function fmtPrice(value: unknown, decimals?: unknown): string {
    const number = Number(value);
    if (value === null || value === undefined || !Number.isFinite(number)) {
        return '--';
    }
    const places = Number(decimals);
    const digits = Number.isFinite(places)
        ? Math.max(0, Math.min(6, Math.round(places))) : 2;
    return number.toLocaleString('en-US', {
        minimumFractionDigits: digits, maximumFractionDigits: digits,
    });
}

/** Register the app for the backend: `window.__desk.applyPatch(...)`. */
export function registerDesk(app: DeskApp): DeskApp {
    (window as any).__desk = app;
    installPopupDismiss();
    return app;
}

export { MockTransport };
