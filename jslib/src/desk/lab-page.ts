/**
 * 策略实验室页（`minibt.lab` → desk 可视化，M3）。
 *
 * 后端：`minibt/desk/lab_api.py`。这里**只收集参数 + 显示结果**：
 * IC / DSR / PBO / 平原判定这些统计逻辑全在 Python 里，前端不重算 ✓
 *
 * 四个 Tab：
 *
 * * 过拟合检验 —— 收益率 + 试参次数 / 扫描表 / 矩阵 → DSR + PBO + bootstrap
 * * 参数扫描   —— 扫描结果 CSV → 平原 / 尖峰 + 热力图
 * * 流水线     —— research → live 五阶段状态 / 是否可进入下一步
 * * 台账       —— `runs.jsonl` 列表 + 数据清单（sha256）
 */
import { themeMode, type DeskTheme } from './theme-mode';
import { esc, num, shell, table, type PageOptions } from './suite-pages';
// ★ 指标 / 合约选择器改走懒加载代理（desk-chart-dialogs.js，与图表页共享 ✓）
//   策略实验室包因此少了 ~50KB（渲染体积）→ 不再贴着 route-budget 上限 ✓
import {
    IndicatorPicker, SymbolSearch, chartDialogsLoaded, ensureChartDialogs,
    openIndicatorParamsLazy, prefetchChartDialogs,
} from './chart-dialogs-lazy';
import type { SearchItem } from '../panels/symbol-search';
import { bindPickerBackend, bindPickerState } from './picker-state';
import { attachBackToTop } from './back-to-top';
import { showWaitMask, type WaitMaskHandle } from './wait-mask';
import { p7T } from './i18n/phase7-i18n';

type LabTab = 'factor' | 'signal' | 'overfit' | 'scan' | 'walkforward'
    | 'portfolio' | 'allocation' | 'queue' | 'notebook' | 'experiments'
    | 'workflow' | 'pipeline' | 'wizard' | 'ledger';

/** 因子页选中的一个「指标 + Line」✓ */
interface FactorSelection {
    key: string;
    label: string;
    line?: string;
    params: Record<string, unknown>;
    paramMeta: Record<string, { type?: string; min?: number; max?: number;
        step?: number }>;
    kind: 'series' | 'frame' | 'expression';
    expression?: string;
    /** 指标目录里的默认参数（还原用） */
    defaultParams?: Record<string, unknown>;
    /** 该因子自己的参数优化设置（未设置 = 不优化） */
    optimizeRows?: OptimizeParamRow[];
}

/** 参数优化设置的一行（指标 / 因子参数）✓ */
interface OptimizeParamRow {
    key: string;
    kind: 'int' | 'float' | 'values' | 'bool';
    type: string;
    value: unknown;
    enabled: boolean;
    start: string;
    end: string;
    step: string;
    values: string;
    note: string;
}

/** 因子图表选中的一个本地合约 ✓ */
interface LabContract {
    name: string;
    label?: string;
    path: string;
    source?: string;
    rows?: number;
    margin_rate?: number;
    price_tick?: number;
    volume_multiple?: number;
    fixed_commission?: number;
    percent_commission?: number;
    tick_commission?: number;
}

const LAB_TABS: Array<{ id: LabTab; label: string }> = [
    { id: 'factor', label: '因子评估' },
    { id: 'signal', label: 'Signal 研究' },
    { id: 'queue', label: '任务队列' },
    { id: 'notebook', label: 'Notebook' },
    { id: 'overfit', label: '过拟合检验' },
    { id: 'scan', label: '参数扫描' },
    { id: 'walkforward', label: '稳健性（WF）' },
    { id: 'portfolio', label: '组合与执行' },
    { id: 'allocation', label: '资产配置' },
    { id: 'experiments', label: '实验与发布' },
];

/** 风险徽标颜色（低 / 中 / 高 / 未知） */
const LAB_RISK_CLASS: Record<string, string> = {
    低: 'good', 中: 'live', 高: 'bad', 未知: 'muted',
};

export interface LabOptions extends PageOptions {
    /** 「最近数据」下拉用的名字（`LocalDatas` 名） */
    dataNames?: string[];
    /** 在本地图表打开生成策略：切页 + 编辑器打开 .py ✓ */
    onOpenStrategy?: (path: string, dataName: string) => void;
    /** 研究图层一键叠到图表：打开匹配合约并发送 research_layer ✓ */
    onResearchLayer?: (payload: {
        runId?: string;
        snapshotId?: string;
        symbol?: string;
        name?: string;
        cell?: number;
    }) => void;
    /** 方向重置动画结束回调（可选） */
    onArrowAnimationEnd?: (detail: {
        px: number; direction: 'left' | 'right';
        source: string;
    }) => void;
    /** 方向按钮焦点环动画结束（可选） */
    onFocusRingAnimationEnd?: (detail: {
        direction: string; button: HTMLElement; index: number;
    }) => void;
}

export class LabPage {
    public readonly element: HTMLDivElement;
    private readonly options: LabOptions;
    private theme: DeskTheme;
    private tab: LabTab = 'factor';
    private data: Record<string, any> = {
        overfit: null, scan: null, pipeline: null, ledger: null,
        factor: null, factorCorr: null, signalStudy: null, walkforward: null,
        queue: null, applied: null, notebookList: [] , notebookExtract: null,
        analysis: null, summaryChart: null, strategyResult: null,
        strategyOptimize: null, verdict: null,
        portfolio: null, allocation: null, workflow: null, wizard: null,
        risk: null, columns: null,
        endpoints: [], dataNames: [], accountHistory: [],
        snapshots: [],
        researchLayers: {symbol: '', local: false, page: '', cell: 0, items: []},
    };
    /** 因子页：用户选中的指标 / Line（单因子 / 多因子都靠它 ✓） */
    private factors: FactorSelection[] = [];
    /** 指标选择器里的「待添加因子」暂存区，点确认才批量加到 factors ✓ */
    private pendingFactors: FactorSelection[] = [];
    /** 上次自动读取列的数据源（避免 focusout 重复请求） */
    private columnsSource = '';
    private factorPicker: IndicatorPicker | null = null;
    private factorItems: unknown[] = [];
    private factorGroups: unknown[] = [];
    private factorCatalogLoaded = false;
    private factorPickerPending = false;
    private pendingFactor: Record<string, any> | null = null;
    /** 因子图表：多合约选择器（复用本地图表的 SymbolSearch ✓） */
    private contracts: LabContract[] = [];
    private contractInfoCache: Record<string, any> = {};
    private pendingContractIndex = -1;
    private strategyConfig = {
        value: 1000000,
        margin_rate: 0.05,
        slip_point: 0,
        min_start_length: 0,
        print_account: true,
        isplot: true,
    };
    private contractPicker: SymbolSearch | null = null;
    private contractItems: Array<Record<string, any>> = [];
    private contractFilter = '';
    private contractLoaded = false;
    private contractPendingOpen = false;
    /** 通达信日线 / 5 分钟 / 1 分钟（分页 ✓） */
    private contractTdx: Record<string, any> = {};
    private contractTdxRows: Array<Record<string, any>> = [];
    private contractTdxLoaded = 0;
    private contractTdxHasMore = false;
    private contractTdxText = '';
    /** 下一次 lab_analyze 结果是否与旧结果合并（只重算勾选的分组） */
    private mergeAnalysisNext = false;
    /** 上一次生成策略的 spec（优化按钮复用 ✓） */
    private lastStrategySpec: Record<string, any> | null = null;
    /** 「参数优化设置」保存的行（按参数名；null = 没设置过） */
    private optimizeRows: OptimizeParamRow[] | null = null;
    /** 策略级额外参数（horizon / n_groups / topk / ...）的优化设置 */
    private strategyOptimizeRows: OptimizeParamRow[] | null = null;
    /** op_config 除 params 外的策略级设置 */
    private optimizeOptions = {
        target: 'sharpe',
        method: 'optuna' as 'grid' | 'optuna',
        weights: '',
        n_trials: 100,
        sampler: 'NSGAIISampler',
        pruner: 'HyperbandPruner',
        n_jobs: 1,
    };
    /** OPTTargetType / sampler / pruner 候选（后端给，避免前端漂移） */
    private optimizeCatalog: Record<string, any> | null = null;
    private pendingOptimizeOptions = false;
    /** 库净值曲线对齐：date = 日期交集；session = 夜盘/日盘时段 ✓ */
    private libraryCurveMode: 'date' | 'session' = 'date';
    /** 账户权益趋势筛选账户（空 = 全部） */
    private accountFilter = '';
    private accountFrom = '';
    private accountTo = '';
    private gpgKeys: Array<Record<string, any>> = [];
    private gpgKey = '';
    private gpgProgressTimer: number | null = null;
    private gpgBackups: Array<Record<string, any>> = [];
    private gpgLog = '';
    private gpgHighlightKey = '';
    private gpgLogLevel = 'all';
    private gpgLogSearch = '';
    private gpgHighlightFading = false;
    private gpgSearchHit = 0;
    private gpgHighlightMs = 7000;
    private gpgHighlightUnit: 'ms' | 's' = 'ms';
    private gpgArrowPx = 3;
    private gpgFilterUndo: {search: string; level: string} | null = null;
    private gpgUndoTimer: number | null = null;
    private gpgHighlightCursor = 0;
    private gpgHighlightDirection: 'forward' | 'backward' | 'none' = 'none';
    private gpgHighlightRangeStart = 0;
    private gpgHighlightRangeEnd = 0;
    private gpgHighlightAnchor = 0;
    private gpgHighlightFocus = 0;
    private gpgArrowDirection: 'left' | 'right' = 'right';
    private gpgUndoPaused = false;
    private gpgUndoDeadline = 0;
    private gpgUndoPausedMs = 0;
    private gpgHistoryDragIndex = -1;
    private gpgHistoryDragAfter = false;
    private gpgHistoryDropIndex = -1;
    private gpgArrowFlash = false;
    private gpgArrowFlashPx = 0;
    private gpgHighlightSelections: Record<string, {
        anchor: number; focus: number;
        rangeStart: number; rangeEnd: number;
        direction: 'forward' | 'backward' | 'none';
    }> = {};
    private gpgUndoTotalMs = 15000;
    private gpgUndoWarn = 0.5;
    private gpgUndoDanger = 0.25;
    private gpgMigrated = false;
    private gpgSelectionVersion = 2;
    private gpgThemeFlashTimer: number | null = null;
    private gpgThemeDirection: 'to-light' | 'to-dark' = 'to-dark';
    private gpgMigrationLog: Array<Record<string, any>> = [];
    private gpgMigrationFilter = 'all';
    private gpgMigrationFrom = '';
    private gpgMigrationTo = '';
    private gpgThemeFlashModes: Record<'light' | 'dark',
        'auto' | 'to-light' | 'to-dark'> = {
        light: 'auto', dark: 'auto',
    };
    private gpgArrowAnimationSource = 'reset';
    private gpgMigrationPage = 0;
    private gpgMigrationPageSize = 5;
    private gpgErrorScroll = true;
    private gpgFlashConfigVersion = 2;
    private gpgScrollConfigVersion = 1;
    private gpgRequestSeq = 0;
    private gpgAbortControllers = new Map<string, AbortController>();
    private gpgRequestStarted = new Map<string, number>();
    private gpgFlashDirectionOverride: 'auto' | 'left' | 'right' = 'auto';
    private gpgMigrationKind = 'all';
    private gpgCancelLogLevel: 'INFO' | 'WARN' | 'ERROR' = 'WARN';
    private gpgEscConfirmSkips: Record<'template' | 'log', boolean> = {
        template: false, log: false,
    };
    private gpgMigrationSort: 'asc' | 'desc' = 'desc';
    private gpgResetConfirmSkip = false;
    private gpgShortcutOpen = true;
    private gpgFocusWarned = new Set<string>();
    private gpgShortcutPolicy: 'auto' | 'open' | 'closed' = 'auto';
    private gpgShortcutTabs: Record<string, boolean> = {};
    private gpgShortcutPolicies: Record<string, 'auto' | 'open' | 'closed'> = {};
    private gpgFocusWarnCounts = new Map<string, number>();
    private gpgShortcutConfigVersion = 1;
    private gpgFocusWarnLast = new Map<string, string>();
    private gpgFocusWarnRequest = new Map<string, string>();
    private gpgFocusWarnIndex = new Map<string, number>();
    private gpgCurrentRequestId = '';
    private gpgToastShortcut = 'alt+t';
    private gpgResetRotateDeg = 5;
    private gpgFocusInvalidOnly = false;
    private gpgShortcutConflicts: string[] = [
        'Ctrl+Shift+T：浏览器恢复标签页',
    ];
    private gpgRangeSeed = Math.floor(Math.random() * 1e9);
    private gpgConflictDragIndex = -1;
    private gpgConflictDragAfter = false;
    private gpgConflictDropIndex = -1;
    private gpgSeedUndoTimer: number | null = null;
    private gpgSeedUndoLeft = 0;
    private gpgSeedUndoPaused = false;
    private gpgShakeDirection: 'left' | 'right' = 'right';
    private gpgConflictGrid = 4;
    private gpgShakeDirectionOverride: 'auto' | 'left' | 'right' = 'auto';
    private gpgSeedUndoMs = 0;
    private gpgGridDirection: 'left' | 'right' = 'right';
    private gpgPrefixUndoTemplates: string[] | null = null;
    private gpgPrefixUndoTimer: number | null = null;
    private gpgPrefixUndoLeft = 0;
    private gpgPrefixUndoInterval: number | null = null;
    private gpgPrefixUndoPaused = false;
    private gpgSeedUndoDeadline = 0;
    private gpgFocusRingMs = 280;
    private gpgBoundaryPx = 4;
    private gpgPrefixUndoDeadline = 0;
    private gpgUndoStateVersion = 2;
    private gpgFocusBeep = true;
    private gpgBeepVolume = 0.02;
    private gpgBeepFreq = 880;
    private undoSignatureCache = new Map<string, string>();
    private gpgBeepWave: OscillatorType = 'sine';
    private gpgUndoSignatureFallback = false;
    private gpgBeepDouble = true;
    private gpgUndoLogPage = 0;
    private gpgUndoLogPageSize = 5;
    private gpgPageFlipDirection: 'left' | 'right' = 'right';
    private gpgBeepGapMs = 120;
    private gpgCacheKeyVersion = 2;
    private gpgSignatureAlgorithm = 'sha256';
    private gpgBeepFreq2 = 1320;
    private gpgUndoLogPageTimer: number | null = null;
    private gpgUndoReSigned = false;
    private gpgDisabledCacheKeys: number[] = [];
    private gpgBeepVolume2 = 0.02;
    private gpgSignaturePreference: 'auto' | 'sha256' | 'fnv1a' = 'auto';
    private gpgBeepWave2: OscillatorType = 'sine';
    private gpgForceSignatureCheck = false;
    private gpgLegacySignatureWarning = false;
    private gpgShowDisabledCacheKeys = false;
    private gpgCacheKeyOrder: number[] = [];
    private gpgUndoMigrationLog: Array<Record<string, any>> = [];
    private gpgSeedUndoInterval: number | null = null;
    private gpgPrefixTemplates: string[] = [
        'gpg_focus_warnings', 'focus', 'warnings',
    ];
    private gpgShakePx = 3;
    private gpgPreviousSeed: number | null = null;
    private gpgFocusExportPrefix = 'gpg_focus_warnings';
    private gpgShortcutHistoryFrom = '';
    private gpgShortcutHistoryTo = '';
    private gpgUseEnvLevel = false;
    private gpgEnvLevel = '';
    private gpgEnvLevelFromEnv = false;
    private gpgFlashEnabled = true;
    private gpgFlashDurationMs = 300;
    private gpgErrorScrollModes: Record<'light' | 'dark',
        'smooth' | 'auto'> = { light: 'smooth', dark: 'smooth' };
    private gpgMigrationPageTimer: number | null = null;
    private gpgArrowDirections: Record<string, 'left' | 'right'> = {};
    private gpgSearchHistory: string[] = [];
    private gpgUndoLeft = 0;
    private gpgUndoInterval: number | null = null;
    private gpgHighlightTimer: number | null = null;
    private favCountFrames: number[] = [];
    private sessionMonths = 12;
    private sessionMonthFocus = '';
    private sessionFrom = '';
    private sessionTo = '';
    private pdfLogoData = '';
    /** 模板管理筛选 */
    private templateSearch = '';
    private templateKind = '';
    private templateSort = 'created';
    private templateFavoriteOnly = false;
    private favoritePreviewStatus = '';
    private favoriteSelected: string[] = [];
    private sessionPresets: Array<{
        name: string; months: number; from: string;
        to: string; focus: string;
    }> = [];
    private sessionDefaultPreset = '';
    private dragPresetIndex = -1;
    private dragPresetAfter = false;
    private dragDropIndex = -1;
    private favoritePreview: {
        ids: string[];
        rows: Array<{id: string; name: string; kind: string; status: string}>;
    } | null = null;
    /** 生成策略 / 参数优化时的等待遮罩 */
    private waitMask: HTMLElement | null = null;
    /** 共享等待遮罩句柄（`wait-mask.ts` ✓） */
    private wait: WaitMaskHandle | null = null;
    /** 一键跑后续：仍在等待的 lab 命令数 */
    private downstreamPending = 0;
    private jobId = '';
    private jobName = '';
    private jobTimer: number | null = null;
    private queueTimer: number | null = null;
    private scanCellIndex = -1;
    private notebookDraft: Record<string, any> | null = null;
    private notebookRun: Record<string, any> | null = null;
    private librarySort = 'sharpe';
    /** 汇总图显示前 N 条（0 = 全部） */
    private summaryTopN = 0;
    /** 汇总图使用的持有期（默认 h=1） */
    private summaryHorizon = 1;
    /** 本地持久化：合约参数 / 因子参数与优化设置 */
    private prefs: {
        contracts: Record<string, any>;
        factors: Record<string, any>;
    } = { contracts: {}, factors: {} };

    constructor(options: LabOptions) {
        this.options = options;
        this.theme = options.theme;
        this.data.dataNames = options.dataNames || [];
        // ★ 选择器 chunk（desk-chart-dialogs.js）先挂 prefetch：首次点开不卡 ✓
        try { prefetchChartDialogs(); } catch { /* ignore */ }
        this.loadPrefs();
        this.loadSessionView();
        this.loadSessionPresets();
        try {
            this.loadSignatureCache();
            this.gpgBeepDouble = window.localStorage.getItem(
                'minibt.lab.gpg_beep_double') !== '0';
            const beepWave = window.localStorage.getItem(
                'minibt.lab.gpg_beep_wave');
            if (beepWave === 'sine' || beepWave === 'square'
                || beepWave === 'sawtooth' || beepWave === 'triangle') {
                this.gpgBeepWave = beepWave;
            }
            const ms = Number(window.localStorage.getItem(
                'minibt.lab.gpg_highlight_ms'));
            if (Number.isFinite(ms) && ms >= 500) this.gpgHighlightMs = ms;
            const errorScroll = window.localStorage.getItem(
                'minibt.lab.gpg_error_scroll');
            if (errorScroll === '0') this.gpgErrorScroll = false;
            const errorModes = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_error_scroll_modes') || '{}');
            for (const key of ['light', 'dark'] as const) {
                if (errorModes[key] === 'auto'
                    || errorModes[key] === 'smooth') {
                    this.gpgErrorScrollModes[key] = errorModes[key];
                }
            }
            const legacyMode = window.localStorage.getItem(
                'minibt.lab.gpg_error_scroll_mode');
            if (!errorModes.light && !errorModes.dark
                && (legacyMode === 'auto' || legacyMode === 'smooth')) {
                this.gpgErrorScrollModes.light = legacyMode;
                this.gpgErrorScrollModes.dark = legacyMode;
            }
            const flashEnabled = window.localStorage.getItem(
                'minibt.lab.gpg_flash_enabled');
            if (flashEnabled === '0') this.gpgFlashEnabled = false;
            for (const scope of ['template', 'log'] as const) {
                this.gpgEscConfirmSkips[scope] =
                    window.sessionStorage.getItem(
                        `minibt.lab.gpg_esc_skip_${scope}`) === '1';
            }
            this.gpgUseEnvLevel = window.localStorage.getItem(
                'minibt.lab.gpg_use_env_level') === '1';
            this.gpgFocusInvalidOnly = window.localStorage.getItem(
                'minibt.lab.gpg_focus_invalid_only') === '1';
            const conflicts = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_shortcut_conflicts') || 'null');
            if (Array.isArray(conflicts)) {
                this.gpgShortcutConflicts = conflicts.map(String);
            }
            const rangeSeed = Number(window.localStorage.getItem(
                'minibt.lab.gpg_range_seed'));
            if (Number.isFinite(rangeSeed)) this.gpgRangeSeed = rangeSeed;
            else {
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_range_seed',
                        String(this.gpgRangeSeed));
                } catch { /* ignore */ }
            }
            const seedState = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_seed_undo_state') || 'null');
            const seedPayload = seedState ? {...seedState} : null;
            if (seedPayload) delete seedPayload.signature;
            const seedUnsignedLegacy = !seedState?.signature
                && Number(seedState?.version || 1)
                    < this.gpgUndoStateVersion;
            const seedValid = (!seedState?.signature
                && (!this.gpgForceSignatureCheck || seedUnsignedLegacy))
                || (seedPayload
                    && (seedState.signature
                        === this.undoSignature(seedPayload)
                        || seedState.signature
                        === this.legacyUndoSignature(seedPayload)));
            if (seedUnsignedLegacy) this.gpgLegacySignatureWarning = true;
            const seedLegacy = Boolean(seedState?.signature
                && seedPayload
                && seedState.signature !== this.undoSignature(seedPayload));
            if (seedState?.signature_alg) {
                this.gpgSignatureAlgorithm = String(
                    seedState.signature_alg);
            }
            if (seedState && seedValid
                && Number.isInteger(seedState.previousSeed)
                && Number(seedState.version || 1) <= this.gpgUndoStateVersion) {
                this.gpgPreviousSeed = seedState.previousSeed;
                this.gpgSeedUndoDeadline = Number(
                    seedState.deadline) || 0;
                this.gpgSeedUndoMs = Number(seedState.ms) || 0;
                this.gpgSeedUndoPaused = Boolean(seedState.paused);
                this.gpgSeedUndoLeft = Math.ceil(
                    this.gpgSeedUndoMs / 1000);
                if (!this.gpgSeedUndoPaused
                    && this.gpgSeedUndoDeadline <= Date.now()) {
                    this.gpgPreviousSeed = null;
                    try {
                        window.localStorage.removeItem(
                            'minibt.lab.gpg_seed_undo_state');
                    } catch { /* ignore */ }
                }
                if ((Number(seedState.version || 1)
                    < this.gpgUndoStateVersion || seedLegacy
                    || seedUnsignedLegacy)
                    && this.gpgPreviousSeed !== null) {
                    if (!this.saveSeedUndoState()) {
                        this.gpgUndoSignatureFallback = true;
                        console.warn('[lab] seed undo re-sign failed');
                    } else {
                        this.gpgUndoReSigned = true;
                    }
                    this.logUndoMigration('seed',
                        Number(seedState.version || 1),
                        this.gpgUndoStateVersion);
                }
            }
            const prefix = window.localStorage.getItem(
                'minibt.lab.gpg_focus_export_prefix');
            if (prefix) this.gpgFocusExportPrefix = prefix;
            const templates = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_prefix_templates') || 'null');
            if (Array.isArray(templates) && templates.length) {
                this.gpgPrefixTemplates = templates.map(String);
            }
            if (!seedState) {
                this.gpgSeedUndoPaused = window.localStorage.getItem(
                    'minibt.lab.gpg_seed_undo_paused') === '1';
            }
            this.gpgFocusBeep = window.localStorage.getItem(
                'minibt.lab.gpg_focus_beep') !== '0';
            this.gpgShowDisabledCacheKeys = window.localStorage.getItem(
                'minibt.lab.gpg_show_disabled_cache') === '1';
            const keyOrder = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_cache_key_order') || '[]');
            if (Array.isArray(keyOrder)) {
                this.gpgCacheKeyOrder = keyOrder.map(Number)
                    .filter((value) => Number.isFinite(value));
            }
            const disabledKeys = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_disabled_cache_keys') || '[]');
            if (Array.isArray(disabledKeys)) {
                this.gpgDisabledCacheKeys = disabledKeys.map(Number)
                    .filter((value) => Number.isFinite(value));
            }
            const volume2 = Number(window.localStorage.getItem(
                'minibt.lab.gpg_beep_volume2'));
            if (Number.isFinite(volume2) && volume2 > 0) {
                this.gpgBeepVolume2 = Math.min(0.2, volume2);
            }
            const signaturePref = window.localStorage.getItem(
                'minibt.lab.gpg_signature_preference');
            if (signaturePref === 'sha256' || signaturePref === 'fnv1a'
                || signaturePref === 'auto') {
                this.gpgSignaturePreference = signaturePref;
            }
            const cacheVersion = Number(window.localStorage.getItem(
                'minibt.lab.gpg_cache_key_version'));
            if (Number.isFinite(cacheVersion) && cacheVersion >= 1) {
                this.gpgCacheKeyVersion = Math.min(99, cacheVersion);
            }
            const beepGap = Number(window.localStorage.getItem(
                'minibt.lab.gpg_beep_gap_ms'));
            if (Number.isFinite(beepGap) && beepGap >= 0) {
                this.gpgBeepGapMs = Math.min(1000, beepGap);
            }
            const beepVolume = Number(window.localStorage.getItem(
                'minibt.lab.gpg_beep_volume'));
            const beepWave2 = window.localStorage.getItem(
                'minibt.lab.gpg_beep_wave2');
            if (beepWave2 === 'sine' || beepWave2 === 'square'
                || beepWave2 === 'sawtooth' || beepWave2 === 'triangle') {
                this.gpgBeepWave2 = beepWave2;
            }
            this.gpgForceSignatureCheck = window.localStorage.getItem(
                'minibt.lab.gpg_force_signature_check') === '1';
            const beepFreq2 = Number(window.localStorage.getItem(
                'minibt.lab.gpg_beep_freq2'));
            if (Number.isFinite(beepFreq2) && beepFreq2 >= 100) {
                this.gpgBeepFreq2 = Math.min(2000, beepFreq2);
            }
            const beepFreq = Number(window.localStorage.getItem(
                'minibt.lab.gpg_beep_freq'));
            if (Number.isFinite(beepVolume) && beepVolume > 0) {
                this.gpgBeepVolume = Math.min(0.2, beepVolume);
            }
            if (Number.isFinite(beepFreq) && beepFreq >= 100) {
                this.gpgBeepFreq = Math.min(2000, beepFreq);
            }
            try {
                this.gpgUndoMigrationLog = JSON.parse(
                    window.localStorage.getItem(
                        'minibt.lab.gpg_undo_migration_log') || '[]');
            } catch { this.gpgUndoMigrationLog = []; }
            const boundaryPx = Number(window.localStorage.getItem(
                'minibt.lab.gpg_boundary_px'));
            if (Number.isFinite(boundaryPx) && boundaryPx > 0) {
                this.gpgBoundaryPx = Math.min(20, boundaryPx);
            }
            const focusRingMs = Number(window.localStorage.getItem(
                'minibt.lab.gpg_focus_ring_ms'));
            if (Number.isFinite(focusRingMs) && focusRingMs >= 50) {
                this.gpgFocusRingMs = Math.min(2000, focusRingMs);
            }
            const grid = Number(window.localStorage.getItem(
                'minibt.lab.gpg_conflict_grid'));
            if (Number.isFinite(grid) && grid >= 1) {
                this.gpgConflictGrid = Math.min(20, Math.round(grid));
            }
            const shakeDirection = window.localStorage.getItem(
                'minibt.lab.gpg_shake_direction');
            if (shakeDirection === 'left' || shakeDirection === 'right') {
                this.gpgShakeDirectionOverride = shakeDirection;
            }
            const shakePx = Number(window.localStorage.getItem(
                'minibt.lab.gpg_shake_px'));
            if (Number.isFinite(shakePx) && shakePx > 0) {
                this.gpgShakePx = Math.min(20, shakePx);
            }
            const rotateDeg = Number(window.localStorage.getItem(
                'minibt.lab.gpg_reset_rotate_deg'));
            if (Number.isFinite(rotateDeg) && rotateDeg >= 0) {
                this.gpgResetRotateDeg = Math.min(30, rotateDeg);
            }
            const toastShortcut = window.localStorage.getItem(
                'minibt.lab.gpg_toast_shortcut');
            if (toastShortcut === 'alt+t' || toastShortcut === 'ctrl+shift+t'
                || toastShortcut === 'none') {
                this.gpgToastShortcut = toastShortcut;
            }
            this.gpgResetConfirmSkip = window.sessionStorage.getItem(
                'minibt.lab.gpg_reset_confirm_skip') === '1';
            const shortcutPolicy = window.localStorage.getItem(
                'minibt.lab.gpg_shortcut_policy');
            if (shortcutPolicy === 'open' || shortcutPolicy === 'closed'
                || shortcutPolicy === 'auto') {
                this.gpgShortcutPolicy = shortcutPolicy;
            }
            const shortcutSaved = window.localStorage.getItem(
                'minibt.lab.gpg_shortcut_open');
            this.gpgShortcutOpen = shortcutSaved === null
                ? (this.gpgShortcutPolicy === 'open'
                    || (this.gpgShortcutPolicy === 'auto'
                        && window.innerWidth >= 1200))
                : shortcutSaved !== '0';
            const shortcutTabs = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_shortcut_tabs') || '{}');
            if (shortcutTabs && typeof shortcutTabs === 'object') {
                this.gpgShortcutTabs = shortcutTabs;
            }
            const shortcutPolicies = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_shortcut_policies') || '{}');
            if (shortcutPolicies && typeof shortcutPolicies === 'object') {
                this.gpgShortcutPolicies = shortcutPolicies;
            }
            const migrationSort = window.localStorage.getItem(
                'minibt.lab.gpg_migration_sort');
            if (migrationSort === 'asc' || migrationSort === 'desc') {
                this.gpgMigrationSort = migrationSort;
            }
            const cancelLevel = window.localStorage.getItem(
                'minibt.lab.gpg_cancel_log_level');
            if (cancelLevel === 'INFO' || cancelLevel === 'WARN'
                || cancelLevel === 'ERROR') {
                this.gpgCancelLogLevel = cancelLevel;
            }
            const flashDirection = window.localStorage.getItem(
                'minibt.lab.gpg_flash_direction');
            if (flashDirection === 'left' || flashDirection === 'right') {
                this.gpgFlashDirectionOverride = flashDirection;
            }
            const flashDuration = Number(window.localStorage.getItem(
                'minibt.lab.gpg_flash_duration_ms'));
            if (Number.isFinite(flashDuration) && flashDuration >= 50) {
                this.gpgFlashDurationMs = flashDuration;
            }
            const flashModes = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_theme_flash_modes') || '{}');
            for (const key of ['light', 'dark'] as const) {
                const value = flashModes[key];
                if (value === 'auto' || value === 'to-light'
                    || value === 'to-dark') {
                    this.gpgThemeFlashModes[key] = value;
                }
            }
            const legacyFlash = window.localStorage.getItem(
                'minibt.lab.gpg_theme_flash_mode');
            if (!flashModes.light && !flashModes.dark
                && (legacyFlash === 'auto' || legacyFlash === 'to-light'
                    || legacyFlash === 'to-dark')) {
                this.gpgThemeFlashModes.light = legacyFlash;
                this.gpgThemeFlashModes.dark = legacyFlash;
            }
            const warn = Number(window.localStorage.getItem(
                'minibt.lab.gpg_undo_warn'));
            const danger = Number(window.localStorage.getItem(
                'minibt.lab.gpg_undo_danger'));
            if (Number.isFinite(warn) && warn > 0 && warn < 1) {
                this.gpgUndoWarn = warn;
            }
            if (Number.isFinite(danger) && danger > 0
                && danger < this.gpgUndoWarn) {
                this.gpgUndoDanger = danger;
            }
            const unit = window.localStorage.getItem(
                'minibt.lab.gpg_highlight_unit');
            if (unit === 's' || unit === 'ms') this.gpgHighlightUnit = unit;
            const arrow = Number(window.localStorage.getItem(
                'minibt.lab.gpg_arrow_px'));
            if (Number.isFinite(arrow) && arrow > 0) this.gpgArrowPx = arrow;
            const arrowDirection = window.localStorage.getItem(
                'minibt.lab.gpg_arrow_direction');
            if (arrowDirection === 'left' || arrowDirection === 'right') {
                this.gpgArrowDirection = arrowDirection;
            }
            const directions = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_arrow_directions') || '{}');
            if (directions && typeof directions === 'object') {
                this.gpgArrowDirections = directions;
            }
            this.gpgArrowDirection =
                this.gpgArrowDirections[String(this.gpgArrowPx)]
                || this.gpgArrowDirection;
            const selection = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_highlight_selection') || '{}');
            if (selection && typeof selection === 'object') {
                const version = Number(selection.version) || 1;
                const raw = selection.selections || selection;
                if (raw.ms || raw.s) {
                    this.gpgHighlightSelections = raw;
                } else {
                    this.gpgHighlightSelections[this.gpgHighlightUnit] = raw;
                    this.gpgMigrated = true;
                }
                if (version < this.gpgSelectionVersion) {
                    this.gpgMigrated = true;
                }
                for (const item of Object.values(
                    this.gpgHighlightSelections)) {
                    if (item.rangeStart === undefined
                        || item.rangeEnd === undefined) {
                        item.rangeStart = Math.min(
                            item.anchor || 0, item.focus || 0);
                        item.rangeEnd = Math.max(
                            item.anchor || 0, item.focus || 0);
                        this.gpgMigrated = true;
                    }
                }
                const current = this.gpgHighlightSelections[
                    this.gpgHighlightUnit] || raw;
                this.gpgHighlightAnchor = Number(current.anchor) || 0;
                this.gpgHighlightFocus = Number(current.focus) || 0;
                this.gpgHighlightRangeStart = Number(
                    current.rangeStart) || 0;
                this.gpgHighlightRangeEnd = Number(
                    current.rangeEnd) || 0;
                if (current.direction === 'forward'
                    || current.direction === 'backward') {
                    this.gpgHighlightDirection = current.direction;
                }
                this.saveGpgHighlightSelection();
            }
            const stage = window.localStorage.getItem(
                'minibt.lab.gpg_stage_filter');
            if (stage !== null) this.gpgLogSearch = stage;
            const history = JSON.parse(window.localStorage.getItem(
                'minibt.lab.gpg_search_history') || '[]');
            if (Array.isArray(history)) {
                this.gpgSearchHistory = history.map((item) =>
                    String(item)).slice(0, 10);
            }
        } catch { /* ignore */ }
        const prefixState = JSON.parse(window.localStorage.getItem(
            'minibt.lab.gpg_prefix_undo_state') || 'null');
        const prefixPayload = prefixState ? {...prefixState} : null;
        if (prefixPayload) delete prefixPayload.signature;
        const prefixUnsignedLegacy = !prefixState?.signature
            && Number(prefixState?.version || 1)
                < this.gpgUndoStateVersion;
        const prefixValid = (!prefixState?.signature
            && (!this.gpgForceSignatureCheck || prefixUnsignedLegacy))
            || (prefixPayload
                && (prefixState.signature
                    === this.undoSignature(prefixPayload)
                    || prefixState.signature
                    === this.legacyUndoSignature(prefixPayload)));
        if (prefixUnsignedLegacy) this.gpgLegacySignatureWarning = true;
        const prefixLegacy = Boolean(prefixState?.signature
            && prefixPayload
            && prefixState.signature !== this.undoSignature(prefixPayload));
        if (prefixState?.signature_alg) {
            this.gpgSignatureAlgorithm = String(prefixState.signature_alg);
        }
        if (prefixState && prefixValid
            && Array.isArray(prefixState.templates)
            && Number(prefixState.version || 1) <= this.gpgUndoStateVersion) {
            this.gpgPrefixUndoTemplates = prefixState.templates.map(String);
            this.gpgPrefixUndoPaused = Boolean(prefixState.paused);
            this.gpgPrefixUndoDeadline = Number(
                prefixState.deadline) || 0;
            if (this.gpgPrefixUndoPaused) {
                this.gpgPrefixUndoLeft = Number(prefixState.left) || 0;
            } else {
                const remaining = this.gpgPrefixUndoDeadline - Date.now();
                this.gpgPrefixUndoLeft = Math.max(0,
                    Math.ceil(remaining / 1000));
            }
            if (this.gpgPrefixUndoLeft <= 0) {
                this.gpgPrefixUndoTemplates = null;
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_prefix_undo_state');
                } catch { /* ignore */ }
            }
            if ((Number(prefixState.version || 1)
                < this.gpgUndoStateVersion || prefixLegacy
                || prefixUnsignedLegacy)
                && this.gpgPrefixUndoTemplates) {
                if (!this.savePrefixUndoState()) {
                    this.gpgUndoSignatureFallback = true;
                    console.warn('[lab] prefix undo re-sign failed');
                } else {
                    this.gpgUndoReSigned = true;
                }
                this.logUndoMigration('prefix',
                    Number(prefixState.version || 1),
                    this.gpgUndoStateVersion);
            }
        }
        this.applyArrowSetting();
        this.applyRotateAmplitude();
        this.applyShakeSetting();
        this.applyFocusRingSetting();
        this.applyBoundarySetting();
        this.options.onCommand?.('lab_templates', { action: 'list' });
        this.element = shell('lab', this.theme, '策略实验室',
            '因子有没有用、参数是不是运气、能不能进下一步 —— 由 minibt.lab 给结论。',
            this.skeleton());
        if (this.gpgPreviousSeed !== null) {
            this.startSeedUndoCountdown();
        }
        if (this.gpgPrefixUndoTemplates !== null) {
            this.startPrefixUndoCountdown();
        }
        if (this.gpgLegacySignatureWarning) {
            window.setTimeout(() => this.setStatus('lab-pf-status',
                '旧版无签名撤销状态已迁移并重新签名'), 0);
        }
        if (this.gpgUndoReSigned) {
            window.setTimeout(() => this.setStatus('lab-pf-status',
                '撤销签名已自动升级为 SHA-256'), 0);
        }
        if (this.gpgUndoSignatureFallback) {
            window.setTimeout(() => this.setStatus('lab-pf-status',
                '撤销状态重签失败，已保留旧签名'), 0);
        }
        if (this.gpgMigrated) {
            let notified = false;
            try {
                notified = window.localStorage.getItem(
                    'minibt.lab.gpg_migration_notified') === '1';
                window.localStorage.setItem(
                    'minibt.lab.gpg_migration_notified', '1');
            } catch { /* ignore */ }
            try {
                const log = JSON.parse(window.localStorage.getItem(
                    'minibt.lab.gpg_migration_log') || '[]');
                log.push({at: new Date().toISOString(),
                    from: 1, to: this.gpgSelectionVersion});
                window.localStorage.setItem(
                    'minibt.lab.gpg_migration_log',
                    JSON.stringify(log.slice(-20)));
            } catch { /* ignore */ }
            console.info('[lab] migrated gpg selection schema to v2');
            try {
                this.gpgMigrationLog = JSON.parse(
                    window.localStorage.getItem(
                        'minibt.lab.gpg_migration_log') || '[]');
            } catch { this.gpgMigrationLog = []; }
            if (!notified) {
                window.setTimeout(() => this.setStatus('lab-pf-status',
                    '已迁移旧版高亮选区格式'), 0);
            }
        } else {
            try {
                this.gpgMigrationLog = JSON.parse(
                    window.localStorage.getItem(
                        'minibt.lab.gpg_migration_log') || '[]');
            } catch { this.gpgMigrationLog = []; }
        }
        this.element.addEventListener('click', (event) => {
            this.onClick(event);
        });
        this.element.addEventListener('input', (event) => {
            const target = event.target as HTMLElement;
            if (target.matches('[data-nb-cell-source]')) {
                const id = String(target.dataset.nbCellSource || '');
                const cells = (this.notebookDraft?.cells || []) as Array<
                    Record<string, any>>;
                const cell = cells.find((item) =>
                    String(item.id) === id);
                if (cell) {
                    cell.source = (target as HTMLTextAreaElement).value;
                }
                return;
            }
            if (!this.notebookDraft) return;
            const field = target.dataset?.lab || '';
            const value = (target as HTMLInputElement).value;
            if (field === 'nb-name') this.notebookDraft.name = value;
            else if (field === 'nb-desc') {
                this.notebookDraft.description = value;
            } else if (field === 'nb-run-id') {
                this.notebookDraft.bound_run_id = value;
            } else if (field === 'nb-version-id') {
                this.notebookDraft.bound_version_id = value;
            }
        });
        this.element.addEventListener('change', (event) => {
            const target = event.target as HTMLElement;
            if (target.matches('[data-lab="library-sort"]')) {
                this.librarySort = (target as HTMLSelectElement).value;
                this.renderExperiments();
            } else if (target.matches('[data-lab="library-curve-mode"]')) {
                this.libraryCurveMode = (target as HTMLSelectElement).value
                    === 'session' ? 'session' : 'date';
                this.renderExperiments();
            } else if (target.matches('[data-lab="pdf-logo-width"]')
                || target.matches('[data-lab="pdf-logo-height"]')
                || target.matches('[data-lab="pdf-logo-fit"]')
                || target.matches('[data-lab="pdf-logo-align"]')
                || target.matches('[data-lab="pdf-logo"]')) {
                this.updatePdfLogoPreview();
            } else if (target.matches('[data-lab="pdf-logo-file"]')) {
                const file = (target as HTMLInputElement).files?.[0];
                if (!file) return;
                const reader = new FileReader();
                reader.onload = () => {
                    this.pdfLogoData = String(reader.result || '');
                    this.updatePdfLogoPreview();
                };
                reader.readAsDataURL(file);
            } else if (target.matches('[data-lab="template-fav-file"]')) {
                const file = (target as HTMLInputElement).files?.[0];
                if (!file) return;
                file.text().then((text) => {
                    const data = JSON.parse(text);
                    const ids = (Array.isArray(data) ? data
                        : (data.ids || (data.favorites || []).map(
                            (item: Record<string, any>) => item.id)))
                        .map((item: unknown) => String(item));
                    const templates = (this.data.templates || []) as Array<
                        Record<string, any>>;
                    const existing = new Set(templates
                        .filter((item) => item.favorite)
                        .map((item) => String(item.id)));
                    const incoming = new Set(ids);
                    const rows = templates.filter((item) =>
                        incoming.has(String(item.id)) || item.favorite)
                        .map((item) => {
                            const id = String(item.id);
                            let status = '已收藏';
                            if (incoming.has(id) && !existing.has(id)) {
                                status = '新增';
                            } else if (!incoming.has(id)) {
                                status = '本地独有（冲突）';
                            }
                            return {id, name: String(item.name || ''),
                                kind: String(item.kind || ''), status};
                        });
                    for (const id of ids) {
                        if (!templates.some((item) =>
                            String(item.id) === id)) {
                            rows.push({id, name: '(本地无此模板)',
                                kind: '', status: '未找到'});
                        }
                    }
                    this.favoritePreview = {ids, rows};
                    this.favoriteSelected = [...ids];
                    this.renderFavoritePreview();
                }).catch(() => {
                    window.alert(p7T('收藏 JSON 解析失败'));
                });
            } else if (target.matches('[data-lab="gpg-key"]')) {
                this.gpgKey = (target as HTMLSelectElement).value;
            } else if (target.matches('[data-lab="account-filter"]')) {
                this.accountFilter = (target as HTMLSelectElement).value;
                this.renderPortfolio();
            } else if (target.matches('[data-lab="account-from"]')) {
                this.accountFrom = (target as HTMLInputElement).value;
                this.renderPortfolio();
            } else if (target.matches('[data-lab="account-to"]')) {
                this.accountTo = (target as HTMLInputElement).value;
                this.renderPortfolio();
            } else if (target.matches('[data-lab="session-preset"]')) {
                const index = Number((target as HTMLSelectElement).value);
                const preset = this.sessionPresets[index];
                if (!preset) return;
                this.sessionMonths = preset.months;
                this.sessionFrom = preset.from;
                this.sessionTo = preset.to;
                this.sessionMonthFocus = preset.focus;
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-lab="session-from"]')) {
                this.sessionFrom = (target as HTMLInputElement).value;
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-lab="session-to"]')) {
                this.sessionTo = (target as HTMLInputElement).value;
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-lab="session-months"]')) {
                this.sessionMonths = Number(
                    (target as HTMLSelectElement).value);
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-lab="template-sort"]')) {
                this.templateSort = (target as HTMLSelectElement).value;
                this.renderTemplateList();
            } else if (target.matches('[data-fav-select]')) {
                const checkbox = target as HTMLInputElement;
                const id = checkbox.dataset.favSelect || '';
                if (checkbox.checked) {
                    if (!this.favoriteSelected.includes(id)) {
                        this.favoriteSelected.push(id);
                    }
                } else {
                    this.favoriteSelected = this.favoriteSelected.filter(
                        (item) => item !== id);
                }
                this.renderFavoritePreview();
            } else if (target.matches('[data-lab="favorite-preview-filter"]')) {
                this.favoritePreviewStatus =
                    (target as HTMLSelectElement).value;
                this.renderFavoritePreview();
            } else if (target.matches('[data-lab="gpg-use-env-level"]')) {
                this.gpgUseEnvLevel =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_use_env_level',
                        this.gpgUseEnvLevel ? '1' : '0');
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-shake-direction"]')) {
                this.setShakeDirection(
                    (target as HTMLSelectElement).value);
            } else if (target.matches('[data-lab="gpg-boundary-px"]')) {
                this.gpgBoundaryPx = Math.min(20, Math.max(1,
                    Number((target as HTMLInputElement).value) || 4));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_boundary_px',
                        String(this.gpgBoundaryPx));
                } catch { /* ignore */ }
                this.applyBoundarySetting();
            } else if (target.matches('[data-lab="gpg-beep-volume"]')) {
                this.gpgBeepVolume = Math.min(0.2, Math.max(0.001,
                    Number((target as HTMLInputElement).value) || 0.02));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_volume',
                        String(this.gpgBeepVolume));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-beep-double"]')) {
                this.gpgBeepDouble =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_double',
                        this.gpgBeepDouble ? '1' : '0');
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-undo-log-page"]')) {
                this.scheduleUndoLogPage(
                    Number((target as HTMLInputElement).value));
            } else if (target.matches('[data-lab="gpg-beep-gap"]')) {
                this.gpgBeepGapMs = Math.min(1000, Math.max(0,
                    Number((target as HTMLInputElement).value) || 0));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_gap_ms',
                        String(this.gpgBeepGapMs));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-beep-wave"]')) {
                this.gpgBeepWave = (target as HTMLSelectElement)
                    .value as OscillatorType;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_wave',
                        this.gpgBeepWave);
                } catch { /* ignore */ }
            } else if (target.matches(
                '[data-lab="gpg-show-disabled-cache"]')) {
                this.gpgShowDisabledCacheKeys =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_show_disabled_cache',
                        this.gpgShowDisabledCacheKeys ? '1' : '0');
                } catch { /* ignore */ }
                this.renderPortfolio();
            } else if (target.matches('[data-lab="gpg-beep-wave2"]')) {
                this.gpgBeepWave2 = (target as HTMLSelectElement)
                    .value as OscillatorType;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_wave2',
                        this.gpgBeepWave2);
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-force-signature"]')) {
                this.gpgForceSignatureCheck =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_force_signature_check',
                        this.gpgForceSignatureCheck ? '1' : '0');
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-signature-preference"]')) {
                this.gpgSignaturePreference = (target as HTMLSelectElement)
                    .value as 'auto' | 'sha256' | 'fnv1a';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_signature_preference',
                        this.gpgSignaturePreference);
                } catch { /* ignore */ }
                this.renderPortfolio();
            } else if (target.matches('[data-lab="gpg-beep-volume2"]')) {
                this.gpgBeepVolume2 = Math.min(0.2, Math.max(0.001,
                    Number((target as HTMLInputElement).value) || 0.02));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_volume2',
                        String(this.gpgBeepVolume2));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-beep-freq2"]')) {
                this.gpgBeepFreq2 = Math.min(2000, Math.max(100,
                    Number((target as HTMLInputElement).value) || 1320));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_freq2',
                        String(this.gpgBeepFreq2));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-beep-freq"]')) {
                this.gpgBeepFreq = Math.min(2000, Math.max(100,
                    Number((target as HTMLInputElement).value) || 880));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_freq',
                        String(this.gpgBeepFreq));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-focus-beep"]')) {
                this.gpgFocusBeep =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_focus_beep',
                        this.gpgFocusBeep ? '1' : '0');
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-focus-ring-ms"]')) {
                this.gpgFocusRingMs = Math.min(2000, Math.max(50,
                    Number((target as HTMLInputElement).value) || 280));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_focus_ring_ms',
                        String(this.gpgFocusRingMs));
                } catch { /* ignore */ }
                this.applyFocusRingSetting();
            } else if (target.matches('[data-lab="gpg-conflict-grid"]')) {
                this.gpgConflictGrid = Math.min(20, Math.max(1,
                    Math.round(Number(
                        (target as HTMLInputElement).value) || 4)));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_conflict_grid',
                        String(this.gpgConflictGrid));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-focus-prefix"]')) {
                this.gpgFocusExportPrefix =
                    (target as HTMLInputElement).value
                        || 'gpg_focus_warnings';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_focus_export_prefix',
                        this.gpgFocusExportPrefix);
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-shake-px"]')) {
                this.setShakePx(Number(
                    (target as HTMLInputElement).value));
            } else if (target.matches('[data-lab="gpg-reset-rotate"]')) {
                this.setResetRotate(
                    Number((target as HTMLInputElement).value));
            } else if (target.matches('[data-lab="gpg-focus-invalid"]')) {
                this.gpgFocusInvalidOnly =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_focus_invalid_only',
                        this.gpgFocusInvalidOnly ? '1' : '0');
                } catch { /* ignore */ }
                this.refreshFocusWarnStats();
                const hint = this.element.querySelector<HTMLElement>(
                    '[data-gpg-invalid-hint]');
                if (hint) hint.textContent = this.gpgFocusInvalidOnly
                    ? 'CSV 仅导出无效索引方向' : '';
            } else if (target.matches('[data-lab="gpg-toast-shortcut"]')) {
                const select = target as HTMLSelectElement;
                const value = select.value;
                if (value === 'ctrl+shift+t'
                    && !window.confirm(
                        p7T('Ctrl+Shift+T 常被浏览器用于恢复标签页，仍使用？'))) {
                    select.value = this.gpgToastShortcut;
                    return;
                }
                this.gpgToastShortcut = value;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_toast_shortcut',
                        this.gpgToastShortcut);
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-cancel-log-level"]')) {
                this.gpgCancelLogLevel = (target as HTMLSelectElement)
                    .value as 'INFO' | 'WARN' | 'ERROR';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_cancel_log_level',
                        this.gpgCancelLogLevel);
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-undo-warn"]')) {
                const input = target as HTMLInputElement;
                const value = Number(input.value);
                if (!Number.isFinite(value) || value <= 0 || value >= 1) {
                    input.value = String(this.gpgUndoWarn);
                    this.setStatus('lab-pf-status',
                        '警告阈值无效，已恢复原值');
                    return;
                }
                this.gpgUndoWarn = Math.min(0.95, Math.max(0.05, value));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_undo_warn',
                        String(this.gpgUndoWarn));
                } catch { /* ignore */ }
                if (this.gpgUndoDanger >= this.gpgUndoWarn) {
                    this.gpgUndoDanger = Math.max(0.01,
                        this.gpgUndoWarn - 0.01);
                    const danger = this.input('gpg-undo-danger') as
                        HTMLInputElement | null;
                    if (danger) danger.value = String(this.gpgUndoDanger);
                    this.setStatus('lab-pf-status',
                        '危险阈值已自动调低到警告阈值以下');
                }
                this.refreshThresholdHint();
                this.updateUndoBar(this.gpgUndoPaused
                    ? this.gpgUndoPausedMs : this.gpgUndoLeft * 1000);
            } else if (target.matches('[data-lab="gpg-undo-danger"]')) {
                const input = target as HTMLInputElement;
                const value = Number(input.value);
                if (!Number.isFinite(value) || value <= 0 || value >= 1) {
                    input.value = String(this.gpgUndoDanger);
                    this.setStatus('lab-pf-status',
                        '危险阈值无效，已恢复原值');
                    return;
                }
                this.gpgUndoDanger = Math.min(this.gpgUndoWarn - 0.01,
                    Math.max(0.01, value));
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_undo_danger',
                        String(this.gpgUndoDanger));
                } catch { /* ignore */ }
                if (this.gpgUndoDanger >= this.gpgUndoWarn) {
                    this.gpgUndoDanger = Math.max(0.01,
                        this.gpgUndoWarn - 0.01);
                    const danger = this.input('gpg-undo-danger') as
                        HTMLInputElement | null;
                    if (danger) danger.value = String(this.gpgUndoDanger);
                    this.setStatus('lab-pf-status',
                        '危险阈值必须小于警告阈值');
                }
                this.refreshThresholdHint();
                this.updateUndoBar(this.gpgUndoPaused
                    ? this.gpgUndoPausedMs : this.gpgUndoLeft * 1000);
            } else if (target.matches('[data-lab="gpg-highlight-ms"]')) {
                const value = Number((target as HTMLInputElement).value);
                const ms = this.gpgHighlightUnit === 's'
                    ? value * 1000 : value;
                this.gpgHighlightMs = Math.max(500, ms || 7000);
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_highlight_ms',
                        String(this.gpgHighlightMs));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-highlight-unit"]')) {
                this.saveGpgHighlightSelection();
                this.gpgHighlightUnit =
                    (target as HTMLSelectElement).value === 's' ? 's' : 'ms';
                const saved = this.gpgHighlightSelections[
                    this.gpgHighlightUnit];
                if (saved) {
                    this.gpgHighlightAnchor = saved.anchor;
                    this.gpgHighlightFocus = saved.focus;
                    this.gpgHighlightRangeStart = saved.rangeStart ?? 0;
                    this.gpgHighlightRangeEnd = saved.rangeEnd ?? 0;
                    this.gpgHighlightDirection = saved.direction;
                }
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_highlight_unit',
                        this.gpgHighlightUnit);
                } catch { /* ignore */ }
                const input = this.input('gpg-highlight-ms') as
                    HTMLInputElement | null;
                if (input) {
                    const direction = input.selectionDirection
                        || this.gpgHighlightDirection;
                    const anchor = input.selectionDirection
                        ? (direction === 'backward'
                            ? input.selectionEnd : input.selectionStart)
                        : this.gpgHighlightAnchor;
                    const focus = input.selectionDirection
                        ? (direction === 'backward'
                            ? input.selectionStart : input.selectionEnd)
                        : this.gpgHighlightFocus;
                    input.value = String(this.gpgHighlightUnit === 's'
                        ? this.gpgHighlightMs / 1000
                        : this.gpgHighlightMs);
                    try {
                        const max = input.value.length;
                        const a = Math.min(anchor ?? 0, max);
                        const f = Math.min(focus ?? a, max);
                        input.setSelectionRange(Math.min(a, f),
                            Math.max(a, f), a > f ? 'backward' : 'forward');
                    } catch { /* number input 不支持选区 */ }
                    input.focus();
                }
                this.setStatus('lab-pf-status',
                    `高亮时长：${this.gpgHighlightUnit === 's'
                        ? this.gpgHighlightMs / 1000 : this.gpgHighlightMs} ${
                        this.gpgHighlightUnit}`);
            } else if (target.matches('[data-lab="gpg-arrow-px"]')) {
                this.gpgArrowPx = Math.max(1,
                    Number((target as HTMLInputElement).value) || 3);
                try {
                    window.localStorage.setItem('minibt.lab.gpg_arrow_px',
                        String(this.gpgArrowPx));
                } catch { /* ignore */ }
                this.applyArrowSetting();
            } else if (target.matches('[data-lab="gpg-shortcut-file"]')) {
                const file = (target as HTMLInputElement).files?.[0];
                if (!file) return;
                file.text().then((text) => {
                    const data = JSON.parse(text);
                    const version = Number(data.version) || 0;
                    if (version > this.gpgShortcutConfigVersion) {
                        window.alert(p7T('快捷键配置版本过新，无法导入'));
                        return;
                    }
                    if (data.policies && typeof data.policies === 'object') {
                        this.gpgShortcutPolicies = data.policies;
                    }
                    if (data.tabs && typeof data.tabs === 'object') {
                        this.gpgShortcutTabs = data.tabs;
                    }
                    if (version < this.gpgShortcutConfigVersion) {
                        this.logGpgMigration(version,
                            this.gpgShortcutConfigVersion, 'shortcut');
                    }
                    try {
                        window.localStorage.setItem(
                            'minibt.lab.gpg_shortcut_policies',
                            JSON.stringify(this.gpgShortcutPolicies));
                        window.localStorage.setItem(
                            'minibt.lab.gpg_shortcut_tabs',
                            JSON.stringify(this.gpgShortcutTabs));
                    } catch { /* ignore */ }
                    this.renderPortfolio();
                    this.setStatus('lab-pf-status', '快捷键配置已导入');
                }).catch(() => window.alert(p7T('快捷键配置 JSON 解析失败')));
            } else if (target.matches('[data-lab="gpg-scroll-file"]')) {
                const file = (target as HTMLInputElement).files?.[0];
                if (!file) return;
                file.text().then((text) => {
                    const data = JSON.parse(text);
                    const version = Number(data.version) || 0;
                    if (version > this.gpgScrollConfigVersion) {
                        window.alert(p7T('滚动配置版本过新，无法导入'));
                        return;
                    }
                    const modes = data.modes || data;
                    for (const key of ['light', 'dark'] as const) {
                        if (modes[key] === 'auto' || modes[key] === 'smooth') {
                            this.gpgErrorScrollModes[key] = modes[key];
                        }
                    }
                    if (version < this.gpgScrollConfigVersion) {
                        this.logGpgMigration(version,
                            this.gpgScrollConfigVersion, 'scroll');
                    }
                    try {
                        window.localStorage.setItem(
                            'minibt.lab.gpg_error_scroll_modes',
                            JSON.stringify(this.gpgErrorScrollModes));
                    } catch { /* ignore */ }
                    this.renderPortfolio();
                    this.setStatus('lab-pf-status', '滚动配置已导入');
                }).catch(() => window.alert(p7T('滚动配置 JSON 解析失败')));
            } else if (target.matches('[data-lab="gpg-flash-file"]')) {
                const file = (target as HTMLInputElement).files?.[0];
                if (!file) return;
                file.text().then((text) => {
                    const data = JSON.parse(text);
                    const version = Number(data.version) || 0;
                    if (version > this.gpgFlashConfigVersion) {
                        window.alert(p7T('闪光配置版本过新，无法导入'));
                        return;
                    }
                    const modes = data.modes || data;
                    for (const key of ['light', 'dark'] as const) {
                        if (modes[key] === 'auto' || modes[key] === 'to-light'
                            || modes[key] === 'to-dark') {
                            this.gpgThemeFlashModes[key] = modes[key];
                        }
                    }
                    if (typeof data.enabled === 'boolean') {
                        this.gpgFlashEnabled = data.enabled;
                    }
                    if (Number.isFinite(Number(data.durationMs))) {
                        this.gpgFlashDurationMs = Math.max(50,
                            Number(data.durationMs));
                    }
                    try {
                        window.localStorage.setItem(
                            'minibt.lab.gpg_theme_flash_modes',
                            JSON.stringify(this.gpgThemeFlashModes));
                    } catch { /* ignore */ }
                    this.renderPortfolio();
                    this.setStatus('lab-pf-status', '闪光配置已导入');
                }).catch(() => {
                    window.alert(p7T('闪光配置 JSON 解析失败'));
                });
            } else if (target.matches('[data-lab="gpg-theme-flash-light"]')
                || target.matches('[data-lab="gpg-theme-flash-dark"]')) {
                const key = target.matches('[data-lab="gpg-theme-flash-light"]')
                    ? 'light' : 'dark';
                this.gpgThemeFlashModes[key] =
                    (target as HTMLSelectElement).value as
                    'auto' | 'to-light' | 'to-dark';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_theme_flash_modes',
                        JSON.stringify(this.gpgThemeFlashModes));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-flash-enabled"]')) {
                this.gpgFlashEnabled =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_flash_enabled',
                        this.gpgFlashEnabled ? '1' : '0');
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-flash-direction"]')) {
                this.setFlashDirection((target as HTMLSelectElement).value);
            } else if (target.matches('[data-lab="gpg-migration-kind"]')) {
                this.gpgMigrationKind =
                    (target as HTMLSelectElement).value;
                this.gpgMigrationPage = 0;
                this.renderPortfolio();
            } else if (target.matches('[data-lab="gpg-flash-duration"]')) {
                const input = target as HTMLInputElement;
                const value = Number(input.value);
                if (!Number.isFinite(value) || value < 50 || value > 5000) {
                    input.value = String(this.gpgFlashDurationMs);
                    this.setStatus('lab-pf-status',
                        '闪光时长需在 50 ~ 5000ms，已恢复原值');
                    return;
                }
                this.gpgFlashDurationMs = value;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_flash_duration_ms',
                        String(this.gpgFlashDurationMs));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-error-scroll-mode"]')) {
                const mode = (target as HTMLSelectElement).value === 'auto'
                    ? 'auto' : 'smooth';
                this.gpgErrorScrollModes[themeMode(this.theme)] = mode;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_error_scroll_modes',
                        JSON.stringify(this.gpgErrorScrollModes));
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-migration-page"]')) {
                this.scheduleMigrationPage(
                    Number((target as HTMLInputElement).value));
            } else if (target.matches('[data-lab="gpg-undo-log-page"]')) {
                this.scheduleUndoLogPage(
                    Number((target as HTMLInputElement).value));
            } else if (target.matches('[data-lab="gpg-error-scroll"]')) {
                this.gpgErrorScroll =
                    (target as HTMLInputElement).checked;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_error_scroll',
                        this.gpgErrorScroll ? '1' : '0');
                } catch { /* ignore */ }
            } else if (target.matches('[data-lab="gpg-migration-from"]')) {
                this.gpgMigrationFrom = (target as HTMLInputElement).value;
                this.gpgMigrationPage = 0;
                this.renderPortfolio();
            } else if (target.matches('[data-lab="gpg-migration-to"]')) {
                this.gpgMigrationTo = (target as HTMLInputElement).value;
                this.gpgMigrationPage = 0;
                this.renderPortfolio();
            } else if (target.matches('[data-lab="gpg-migration-filter"]')) {
                this.gpgMigrationFilter =
                    (target as HTMLSelectElement).value;
                this.gpgMigrationPage = 0;
                this.renderPortfolio();
            } else if (target.matches('[data-lab="gpg-log-level"]')) {
                this.gpgLogLevel = (target as HTMLSelectElement).value;
                this.updateGpgLogView();
            } else if (target.matches('[data-lab="template-fav-filter"]')) {
                this.templateFavoriteOnly =
                    (target as HTMLSelectElement).value === '1';
                this.renderTemplateList();
            } else if (target.matches('[data-lab="template-kind-filter"]')) {
                this.templateKind = (target as HTMLSelectElement).value;
                this.renderTemplateList();
            } else if (target.matches('[data-lab="pf-account"]')) {
                try {
                    window.localStorage.setItem('minibt.lab.account',
                        (target as HTMLSelectElement).value);
                } catch { /* ignore */ }
            }
        });
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement;
            if (target.matches('[data-session-cell]')) {
                this.showSessionDetail(target);
            } else if (target.matches('[data-session-month-head]')) {
                this.sessionMonthFocus =
                    target.dataset.sessionMonthHead || '';
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-session-focus-month]')) {
                this.sessionMonthFocus =
                    target.dataset.sessionFocusMonth || '';
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-session-clear-month]')) {
                this.sessionMonthFocus = '';
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-fav-detail-id]')) {
                const id = target.dataset.favDetailId || '';
                const row = this.favoritePreview?.rows.find((item) =>
                    item.id === id);
                const detail = this.element.querySelector('#lab-fav-detail');
                if (detail && row) {
                    detail.innerHTML = `<div class="desk-suite-hint">
                        id: ${esc(row.id)} · 状态: ${esc(row.status)}
                        · 类型: ${esc(row.kind || '—')}
                    </div>`;
                }
            } else if (target.matches('[data-session-preset-save]')) {
                const name = window.prompt(p7T('预设名称'));
                if (!name || !name.trim()) return;
                this.sessionPresets.push({
                    name: name.trim(), months: this.sessionMonths,
                    from: this.sessionFrom, to: this.sessionTo,
                    focus: this.sessionMonthFocus,
                });
                this.saveSessionPresets();
                this.renderPortfolio();
            } else if (target.matches('[data-session-preset-rename]')) {
                const select = this.input('session-preset') as
                    HTMLSelectElement | null;
                const index = Number(select?.value);
                const preset = this.sessionPresets[index];
                if (!preset) {
                    window.alert(p7T('先选择一个预设'));
                    return;
                }
                const name = window.prompt(p7T('新的预设名称'), preset.name);
                if (!name || !name.trim()) return;
                preset.name = name.trim();
                this.saveSessionPresets();
                this.renderPortfolio();
            } else if (target.matches('[data-session-preset-up]')) {
                const select = this.input('session-preset') as
                    HTMLSelectElement | null;
                const index = Number(select?.value);
                if (index > 0 && this.sessionPresets[index]) {
                    [this.sessionPresets[index - 1],
                        this.sessionPresets[index]] = [
                        this.sessionPresets[index],
                        this.sessionPresets[index - 1]];
                    this.saveSessionPresets();
                    this.renderPortfolio();
                }
            } else if (target.matches('[data-session-preset-down]')) {
                const select = this.input('session-preset') as
                    HTMLSelectElement | null;
                const index = Number(select?.value);
                if (index >= 0 && index < this.sessionPresets.length - 1) {
                    [this.sessionPresets[index + 1],
                        this.sessionPresets[index]] = [
                        this.sessionPresets[index],
                        this.sessionPresets[index + 1]];
                    this.saveSessionPresets();
                    this.renderPortfolio();
                }
            } else if (target.matches('[data-session-preset-default]')) {
                const select = this.input('session-preset') as
                    HTMLSelectElement | null;
                const preset = this.sessionPresets[Number(select?.value)];
                if (!preset) {
                    window.alert(p7T('先选择一个预设'));
                    return;
                }
                this.sessionDefaultPreset = preset.name;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.session_default', preset.name);
                } catch { /* ignore */ }
                this.renderPortfolio();
            } else if (target.matches('[data-session-preset-load-default]')) {
                const preset = this.sessionPresets.find((item) =>
                    item.name === this.sessionDefaultPreset);
                if (!preset) {
                    window.alert(p7T('还没有默认预设'));
                    return;
                }
                this.sessionMonths = preset.months;
                this.sessionFrom = preset.from;
                this.sessionTo = preset.to;
                this.sessionMonthFocus = preset.focus;
                this.saveSessionView();
                this.renderPortfolio();
            } else if (target.matches('[data-session-preset-delete]')) {
                const select = this.input('session-preset') as
                    HTMLSelectElement | null;
                const index = Number(select?.value);
                if (!Number.isInteger(index) || !this.sessionPresets[index]) {
                    window.alert(p7T('先选择一个预设'));
                    return;
                }
                if (!window.confirm(
                    p7T(`删除预设「${this.sessionPresets[index].name}」？`))) {
                    return;
                }
                this.sessionPresets.splice(index, 1);
                this.saveSessionPresets();
                this.renderPortfolio();
            } else if (target.matches('[data-fav-select-all]')) {
                this.favoriteSelected = (this.favoritePreview?.ids || [])
                    .slice();
                this.renderFavoritePreview();
            } else if (target.matches('[data-fav-select-none]')) {
                this.favoriteSelected = [];
                this.renderFavoritePreview();
            } else if (target.matches('[data-fav-invert]')) {
                this.favoriteSelected = (this.favoritePreview?.ids || [])
                    .filter((id) => !this.favoriteSelected.includes(id));
                this.renderFavoritePreview();
            } else if (target.matches('[data-fav-invert-status]')) {
                const status = this.favoritePreviewStatus;
                const ids = (this.favoritePreview?.rows || [])
                    .filter((row) => !status || row.status === status)
                    .map((row) => row.id);
                const selected = new Set(this.favoriteSelected);
                for (const id of ids) {
                    if (selected.has(id)) selected.delete(id);
                    else selected.add(id);
                }
                this.favoriteSelected = [...selected];
                this.renderFavoritePreview();
            } else if (target.matches('[data-fav-export-selected]')) {
                const selected = new Set(this.favoriteSelected);
                const rows = (this.favoritePreview?.rows || [])
                    .filter((row) => selected.has(row.id));
                const blob = new Blob([JSON.stringify({ids: [...selected],
                    favorites: rows}, null, 2)],
                    {type: 'application/json'});
                const link = document.createElement('a');
                link.href = URL.createObjectURL(blob);
                link.download = 'template_selected.json';
                link.click();
                URL.revokeObjectURL(link.href);
            } else if (target.matches('[data-fav-select-new]')) {
                this.favoriteSelected = (this.favoritePreview?.rows || [])
                    .filter((row) => row.status === '新增')
                    .map((row) => row.id);
                this.renderFavoritePreview();
            } else if (target.matches('[data-fav-stat-status]')) {
                const status = target.dataset.favStatStatus || '';
                this.favoritePreviewStatus =
                    this.favoritePreviewStatus === status ? '' : status;
                this.renderFavoritePreview();
            } else if (target.matches('[data-gpg-focus-stats]')) {
                const detail = this.focusWarnDetailLines();
                if (detail) window.prompt(p7T('越界去重明细'), detail);
            } else if (target.matches('[data-gpg-level-source]')) {
                const detail = this.levelSourceDetail();
                this.setStatus('lab-pf-status', detail);
                window.prompt(p7T('取消日志级别来源（可复制）'), detail);
            } else if (target.matches('[data-gpg-migration-kind]')) {
                const kind = target.dataset.gpgMigrationKind || 'all';
                this.gpgMigrationKind =
                    this.gpgMigrationKind === kind ? 'all' : kind;
                const select = this.input('gpg-migration-kind') as
                    HTMLSelectElement | null;
                if (select) select.value = this.gpgMigrationKind;
                this.gpgMigrationPage = 0;
                this.renderPortfolio();
            } else if (target.matches('[data-gpg-threshold-hint]')) {
                const hint = target.textContent || '';
                const name = hint.includes('危险')
                    ? 'gpg-undo-danger' : 'gpg-undo-warn';
                const input = this.input(name) as HTMLInputElement | null;
                input?.focus();
                input?.select();
            } else if (target.matches('[data-session-quick-months]')) {
                this.sessionMonths = Number(
                    target.dataset.sessionQuickMonths || 12);
                this.sessionMonthFocus = '';
                this.sessionFrom = '';
                this.sessionTo = '';
                this.saveSessionView();
                this.renderPortfolio();
            }
        });
        this.element.addEventListener('dragstart', (event) => {
            const target = event.target as HTMLElement;
            const item = target.closest<HTMLElement>(
                '[data-session-preset-item]');
            if (!item) return;
            this.dragPresetIndex = Number(
                item.dataset.sessionPresetItem || -1);
            this.dragDropIndex = -1;
            event.dataTransfer?.setData('text/plain', String(
                this.dragPresetIndex));
        });
        this.element.addEventListener('dragover', (event) => {
            const target = event.target as HTMLElement;
            const item = target.closest<HTMLElement>(
                '[data-session-preset-item]');
            const list = target.closest<HTMLElement>(
                '[data-session-preset-list]')
                || this.element.querySelector<HTMLElement>(
                    '[data-session-preset-list]');
            const chips = Array.from(this.element.querySelectorAll<
                HTMLElement>('[data-session-preset-item]'));
            if (list && (item || target === list) && chips.length) {
                event.preventDefault();
                let bestChip = item || chips[0];
                let bestX = bestChip.getBoundingClientRect().left;
                let bestAfter = false;
                let bestDistance = Number.POSITIVE_INFINITY;
                for (const chip of chips) {
                    const rect = chip.getBoundingClientRect();
                    for (const [edge, after] of [[rect.left, false],
                        [rect.right, true]] as Array<[number, boolean]>) {
                        const distance = Math.abs(event.clientX - edge);
                        if (distance < bestDistance) {
                            bestDistance = distance;
                            bestChip = chip;
                            bestX = edge;
                            bestAfter = after;
                        }
                    }
                }
                if (list) {
                    const listRect = list.getBoundingClientRect();
                    const edges: Array<[number, number, boolean]> = [
                        [listRect.left, 0, false],
                        [listRect.right, chips.length - 1, true],
                    ];
                    for (const [edge, index, after] of edges) {
                        const distance = Math.abs(event.clientX - edge);
                        if (distance < bestDistance) {
                            bestDistance = distance;
                            bestChip = chips[index];
                            bestX = edge;
                            bestAfter = after;
                        }
                    }
                }
                this.dragPresetAfter = bestAfter;
                this.dragDropIndex = Number(
                    bestChip.dataset.sessionPresetItem || -1);
                this.element.querySelectorAll(
                    '.lab-preset-drop,.lab-preset-drop-after')
                    .forEach((node) => {
                        node.classList.remove('lab-preset-drop');
                        node.classList.remove('lab-preset-drop-after');
                    });
                bestChip.classList.add(this.dragPresetAfter
                    ? 'lab-preset-drop-after' : 'lab-preset-drop');
                const rect = bestChip.getBoundingClientRect();
                let line = document.querySelector<HTMLElement>(
                    '[data-preset-drop-line]');
                if (!line) {
                    line = document.createElement('div');
                    line.dataset.presetDropLine = '1';
                    line.className = 'lab-preset-drop-line';
                    document.body.appendChild(line);
                }
                line.style.display = 'block';
                line.style.left = `${bestX}px`;
                line.style.top = `${rect.top - 3}px`;
                line.style.height = `${rect.height + 6}px`;
                let hint = document.querySelector<HTMLElement>(
                    '[data-preset-drop-hint]');
                if (!hint) {
                    hint = document.createElement('div');
                    hint.dataset.presetDropHint = '1';
                    hint.className = 'lab-preset-drop-hint';
                    document.body.appendChild(hint);
                }
                const atStart = !this.dragPresetAfter
                    && this.dragDropIndex === 0;
                const atEnd = this.dragPresetAfter
                    && this.dragDropIndex === chips.length - 1;
                const rtl = this.hintRtl();
                hint.dir = rtl ? 'rtl' : 'ltr';
                hint.dataset.dir = rtl ? 'rtl' : 'ltr';
                hint.textContent = atStart ? this.hintText(true)
                    : (atEnd ? this.hintText(false) : '');
                hint.style.display = hint.textContent ? 'block' : 'none';
                if (rtl) {
                    hint.style.left = 'auto';
                    hint.style.right = `${window.innerWidth - bestX + 6}px`;
                } else {
                    hint.style.left = `${bestX + 6}px`;
                    hint.style.right = 'auto';
                }
                hint.style.top = `${rect.top - 24}px`;
            }
        });
        this.element.addEventListener('dragleave', (event) => {
            const item = (event.target as HTMLElement).closest<HTMLElement>(
                '[data-session-preset-item]');
            item?.classList.remove('lab-preset-drop');
            item?.classList.remove('lab-preset-drop-after');
            this.hidePresetDropLine();
        });
        this.element.addEventListener('drop', (event) => {
            const target = event.target as HTMLElement;
            const item = target.closest<HTMLElement>(
                '[data-session-preset-item]');
            const list = target.closest<HTMLElement>(
                '[data-session-preset-list]')
                || this.element.querySelector<HTMLElement>(
                    '[data-session-preset-list]');
            if (!list || this.dragPresetIndex < 0) return;
            event.preventDefault();
            let to = this.dragDropIndex >= 0 ? this.dragDropIndex
                : Number(item?.dataset.sessionPresetItem || -1);
            if (to < 0) return;
            if (this.dragPresetAfter) to += 1;
            if (to > this.dragPresetIndex) to -= 1;
            if (to === this.dragPresetIndex) return;
            const [moved] = this.sessionPresets.splice(
                this.dragPresetIndex, 1);
            this.sessionPresets.splice(to, 0, moved);
            this.dragPresetIndex = -1;
            this.dragDropIndex = -1;
            this.element.querySelectorAll(
                '.lab-preset-drop,.lab-preset-drop-after')
                .forEach((node) => {
                    node.classList.remove('lab-preset-drop');
                    node.classList.remove('lab-preset-drop-after');
                });
            this.hidePresetDropLine();
            this.saveSessionPresets();
            this.renderPortfolio();
        });
        this.element.addEventListener('dragend', () => {
            this.dragDropIndex = -1;
            this.gpgHistoryDropIndex = -1;
            this.gpgConflictDragIndex = -1;
            this.gpgConflictDropIndex = -1;
            this.element.querySelectorAll(
                '.lab-conflict-drop,.lab-conflict-drop-after')
                .forEach((node) => {
                    node.classList.remove('lab-conflict-drop');
                    node.classList.remove('lab-conflict-drop-after');
                });
            this.hideConflictDropLine();
            this.hidePresetDropLine();
            document.querySelector<HTMLElement>('[data-history-drop-line]')
                ?.style.setProperty('display', 'none');
        });
        this.element.addEventListener('toggle', (event) => {
            const target = event.target as HTMLElement;
            if (target.matches('[data-gpg-shortcut-hint]')) {
                this.gpgShortcutOpen =
                    (target as HTMLDetailsElement).open;
                this.gpgShortcutTabs[this.tab] = this.gpgShortcutOpen;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_shortcut_open',
                        this.gpgShortcutOpen ? '1' : '0');
                    window.localStorage.setItem(
                        'minibt.lab.gpg_shortcut_tabs',
                        JSON.stringify(this.gpgShortcutTabs));
                } catch { /* ignore */ }
            }
        }, true);
        document.addEventListener('keydown', (event) => {
            const target = event.target as HTMLElement;
            const shortcut = this.gpgToastShortcut;
            const matched = shortcut === 'alt+t'
                ? (event.altKey && event.key.toLowerCase() === 't')
                : (shortcut === 'ctrl+shift+t' && event.ctrlKey
                    && event.shiftKey && event.key.toLowerCase() === 't');
            if (matched
                && !target.matches('input, textarea, [contenteditable]')) {
                const stack = document.querySelector(
                    '[data-lab-toast-stack]');
                if (stack?.querySelector('.lab-toast')) {
                    event.preventDefault();
                    stack.querySelectorAll<HTMLElement>('.lab-toast')
                        .forEach((item) => this.dismissToast(item));
                }
            }
        });
        this.element.addEventListener('keydown', (event) => {
            if (event.defaultPrevented) return;
            const target = event.target as HTMLElement;
            if (target.matches('[data-lab="gpg-log-search"]')
                && event.key === 'Enter') {
                event.preventDefault();
                this.jumpGpgHit(event.shiftKey ? -1 : 1);
            } else if (event.key === 'Escape'
                && this.gpgMigrationPageTimer !== null
                && !target.matches('[data-lab="gpg-log-search"]')) {
                event.preventDefault();
                event.stopPropagation();
                this.cancelMigrationPage();
            } else if (target.matches('[data-lab-run="gpg-migration-sort"]')
                && (event.key === 'ArrowUp' || event.key === 'ArrowDown'
                    || event.key === 'ArrowLeft'
                    || event.key === 'ArrowRight'
                    || event.key === 'Home' || event.key === 'End')) {
                event.preventDefault();
                this.gpgMigrationSort =
                    (event.key === 'ArrowUp' || event.key === 'ArrowLeft'
                        || event.key === 'Home') ? 'desc' : 'asc';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_migration_sort',
                        this.gpgMigrationSort);
                } catch { /* ignore */ }
                this.renderPortfolio();
                window.setTimeout(() => this.element.querySelector<HTMLElement>(
                    '[data-lab-run="gpg-migration-sort"]')?.focus(), 0);
            } else if (target.matches('[data-lab="gpg-undo-log-page"]')
                && (event.key === 'PageUp' || event.key === 'PageDown'
                    || event.key === 'Home' || event.key === 'End')) {
                event.preventDefault();
                const pages = this.undoLogPageCount();
                if (event.key === 'Home') this.gpgUndoLogPage = 0;
                else if (event.key === 'End') {
                    this.gpgUndoLogPage = pages - 1;
                } else {
                    this.gpgUndoLogPage = Math.max(0, Math.min(
                        pages - 1, this.gpgUndoLogPage
                        + (event.key === 'PageDown' ? 1 : -1)));
                }
                if (this.gpgUndoLogPage === 0
                    && event.key === 'PageUp') {
                    this.setStatus('lab-pf-status', '已是第一页');
                    this.toast('已是第一页', 'warning');
                } else if (this.gpgUndoLogPage === pages - 1
                    && event.key === 'PageDown') {
                    this.setStatus('lab-pf-status', '已是最后一页');
                    this.toast('已是最后一页', 'warning');
                }
                this.renderPortfolio();
                this.animateUndoLogPage();
            } else if (target.matches('[data-lab-run="gpg-grid-preset"]')
                && (event.key === 'ArrowLeft'
                    || event.key === 'ArrowRight')) {
                event.preventDefault();
                const values = [2, 4, 8, 16];
                let index = values.indexOf(this.gpgConflictGrid);
                if (index < 0) index = 1;
                index = (index + (event.key === 'ArrowRight' ? 1 : -1)
                    + values.length) % values.length;
                if (index === values.length - 1
                    && event.key === 'ArrowRight') {
                    this.setStatus('lab-pf-status', '网格已循环到最大');
                } else if (index === 0 && event.key === 'ArrowLeft') {
                    this.setStatus('lab-pf-status', '网格已循环到最小');
                }
                this.setConflictGrid(values[index]);
                if (index === 0 || index === values.length - 1) {
                    window.setTimeout(() => {
                        const active = this.element.querySelector<HTMLElement>(
                            '[data-lab-run="gpg-grid-preset"].lab-range-active');
                        const side = event.key === 'ArrowRight'
                            ? 'right' : 'left';
                        active?.classList.add('lab-grid-boundary',
                            `lab-grid-boundary-${side}`);
                        window.setTimeout(() => {
                            active?.classList.remove('lab-grid-boundary');
                            active?.classList.remove(
                                'lab-grid-boundary-left');
                            active?.classList.remove(
                                'lab-grid-boundary-right');
                        }, 320);
                    }, 0);
                }
                this.element.querySelector<HTMLElement>(
                    `[data-lab-run="gpg-grid-preset"][data-grid="${
                        values[index]}"]`)?.focus();
            } else if ((target.matches('[data-lab="gpg-beep-wave"]')
                || target.matches('[data-lab="gpg-beep-wave2"]'))
                && (event.key === 'ArrowLeft'
                    || event.key === 'ArrowRight')) {
                event.preventDefault();
                const values = ['sine', 'square', 'sawtooth', 'triangle'];
                const select = target as HTMLSelectElement;
                const current = select.value;
                let index = values.indexOf(current);
                if (index < 0) index = 0;
                index = (index + (event.key === 'ArrowRight' ? 1 : -1)
                    + values.length) % values.length;
                select.value = values[index];
                if (index === values.length - 1
                    && event.key === 'ArrowRight') {
                    this.setStatus('lab-pf-status', '波形已循环到最大');
                    this.toast('波形已循环到最大', 'warning');
                } else if (index === 0 && event.key === 'ArrowLeft') {
                    this.setStatus('lab-pf-status', '波形已循环到最小');
                    this.toast('波形已循环到最小', 'warning');
                }
                if (target.matches('[data-lab="gpg-beep-wave"]')) {
                    this.gpgBeepWave = values[index] as OscillatorType;
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_wave', values[index]);
                } else {
                    this.gpgBeepWave2 = values[index] as OscillatorType;
                    window.localStorage.setItem(
                        'minibt.lab.gpg_beep_wave2', values[index]);
                }
            } else if (target.matches('[data-lab-run="gpg-focus-ring-preset"]')
                && (event.key === 'ArrowLeft'
                    || event.key === 'ArrowRight')) {
                event.preventDefault();
                const values = [150, 280, 500, 800];
                let index = values.indexOf(this.gpgFocusRingMs);
                if (index < 0) index = 1;
                index = (index + (event.key === 'ArrowRight' ? 1 : -1)
                    + values.length) % values.length;
                if (index === values.length - 1
                    && event.key === 'ArrowRight') {
                    this.setStatus('lab-pf-status', '焦点环已循环到最大');
                    this.toast('焦点环已循环到最大', 'info');
                    this.playFocusBeep();
                } else if (index === 0 && event.key === 'ArrowLeft') {
                    this.setStatus('lab-pf-status', '焦点环已循环到最小');
                    this.toast('焦点环已循环到最小', 'info');
                    this.playFocusBeep();
                }
                this.setFocusRingMs(values[index]);
                this.element.querySelector<HTMLElement>(
                    `[data-lab-run="gpg-focus-ring-preset"][data-ms="${
                        values[index]}"]`)?.focus();
            } else if (target.matches(
                '[data-lab-run="gpg-shake-direction-preset"]')
                && (event.key === 'ArrowLeft'
                    || event.key === 'ArrowRight')) {
                event.preventDefault();
                const values = ['auto', 'left', 'right'] as const;
                let index = values.indexOf(
                    this.gpgShakeDirectionOverride);
                if (index < 0) index = 0;
                index = (index + (event.key === 'ArrowRight' ? 1 : -1)
                    + values.length) % values.length;
                this.setShakeDirection(values[index]);
                this.element.querySelector<HTMLElement>(
                    `[data-lab-run="gpg-shake-direction-preset"]`
                    + `[data-direction="${values[index]}"]`)?.focus();
            } else if (target.matches('[data-lab-run="gpg-shake-preset"]')
                && (event.key === 'ArrowLeft'
                    || event.key === 'ArrowRight')) {
                event.preventDefault();
                const values = [1, 2, 3, 5, 8];
                let index = values.indexOf(this.gpgShakePx);
                if (index < 0) index = 2;
                index = (index + (event.key === 'ArrowRight' ? 1 : -1)
                    + values.length) % values.length;
                this.setShakePx(values[index]);
                this.element.querySelector<HTMLElement>(
                    `[data-lab-run="gpg-shake-preset"][data-px="${
                        values[index]}"]`)?.focus();
            } else if (target.matches(
                '[data-lab-run="gpg-flash-direction-preset"]')
                && (event.key === 'ArrowLeft'
                    || event.key === 'ArrowRight')) {
                event.preventDefault();
                const values = ['auto', 'left', 'right'] as const;
                let index = values.indexOf(
                    this.gpgFlashDirectionOverride as typeof values[number]);
                if (index < 0) index = 0;
                index = (index + (event.key === 'ArrowRight' ? 1 : -1)
                    + values.length) % values.length;
                this.setFlashDirection(values[index]);
                this.element.querySelector<HTMLElement>(
                    `[data-lab-run="gpg-flash-direction-preset"]`
                    + `[data-direction="${values[index]}"]`)?.focus();
            } else if (target.matches('[data-lab="template-search"]')
                && event.key === 'Escape') {
                event.preventDefault();
                event.stopPropagation();
                if (this.templateSearch
                    && !this.confirmGpgClear('清空模板搜索？', 'template')) return;
                this.templateSearch = '';
                (target as HTMLInputElement).value = '';
                this.renderTemplateList();
            } else if (target.matches('[data-lab="gpg-log-search"]')
                && event.key === 'Escape') {
                event.preventDefault();
                event.stopPropagation();
                if (this.gpgLogSearch
                    && !this.confirmGpgClear('清空日志搜索？', 'log')) return;
                const log = this.element.querySelector<HTMLElement>(
                    '[data-gpg-log]');
                const previousScroll = log?.scrollTop || 0;
                this.addGpgSearchHistory(this.gpgLogSearch);
                this.gpgLogSearch = '';
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_stage_filter');
                } catch { /* ignore */ }
                this.updateGpgLogView();
                if (log) log.scrollTop = previousScroll;
                (target as HTMLInputElement).focus();
            } else if (target.matches('[data-lab="gpg-arrow-px"]')
                && (event.key === 'ArrowLeft' || event.key === 'ArrowRight')) {
                event.preventDefault();
                const steps = [1, 2, 3, 5, 8];
                let index = steps.indexOf(this.gpgArrowPx);
                if (index < 0) index = 2;
                const direction = event.key === 'ArrowRight' ? 1 : -1;
                this.gpgArrowDirection = direction > 0 ? 'right' : 'left';
                const next = (index + direction + steps.length)
                    % steps.length;
                this.gpgArrowDirections[String(steps[next])] =
                    this.gpgArrowDirection;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_arrow_direction',
                        this.gpgArrowDirection);
                    window.localStorage.setItem(
                        'minibt.lab.gpg_arrow_directions',
                        JSON.stringify(this.gpgArrowDirections));
                } catch { /* ignore */ }
                if (next === steps.length - 1 && direction > 0) {
                    this.setStatus('lab-pf-status', '箭头档位已循环到最大');
                } else if (next === 0 && direction < 0) {
                    this.setStatus('lab-pf-status', '箭头档位已循环到最小');
                }
                this.setArrowPx(steps[next], 'keyboard');
                window.setTimeout(() => {
                    const input = this.input('gpg-arrow-px') as
                        HTMLInputElement | null;
                    input?.focus();
                }, 0);
            }
        });
        this.element.addEventListener('dragstart', (event) => {
            const target = event.target as HTMLElement;
            const item = target.closest<HTMLElement>(
                '[data-gpg-history-item]');
            if (!item) return;
            this.gpgHistoryDragIndex = Number(
                item.dataset.gpgHistoryItem || -1);
            event.dataTransfer?.setData('text/plain',
                String(this.gpgHistoryDragIndex));
        });
        this.element.addEventListener('dragover', (event) => {
            const target = event.target as HTMLElement;
            const item = target.closest<HTMLElement>(
                '[data-gpg-history-item]');
            const list = target.closest<HTMLElement>(
                '[data-gpg-history-list]');
            const chips = Array.from(this.element.querySelectorAll<HTMLElement>(
                '[data-gpg-history-item]'));
            if (!list || (!item && target !== list) || !chips.length) return;
            event.preventDefault();
            let bestChip = item || chips[0];
            let bestX = bestChip.getBoundingClientRect().left;
            let bestAfter = false;
            let bestDistance = Number.POSITIVE_INFINITY;
            for (const chip of chips) {
                const rect = chip.getBoundingClientRect();
                for (const [edge, after] of [[rect.left, false],
                    [rect.right, true]] as Array<[number, boolean]>) {
                    const distance = Math.abs(event.clientX - edge);
                    if (distance < bestDistance) {
                        bestDistance = distance;
                        bestChip = chip;
                        bestX = edge;
                        bestAfter = after;
                    }
                }
            }
            const listRect = list.getBoundingClientRect();
            for (const [edge, index, after] of [[listRect.left, 0, false],
                [listRect.right, chips.length - 1, true]] as Array<
                [number, number, boolean]>) {
                const distance = Math.abs(event.clientX - edge);
                if (distance < bestDistance) {
                    bestDistance = distance;
                    bestChip = chips[index];
                    bestX = edge;
                    bestAfter = after;
                }
            }
            this.gpgHistoryDragAfter = bestAfter;
            this.gpgHistoryDropIndex = Number(
                bestChip.dataset.gpgHistoryItem || -1);
            this.element.querySelectorAll(
                '.lab-history-drop,.lab-history-drop-after')
                .forEach((node) => {
                    node.classList.remove('lab-history-drop');
                    node.classList.remove('lab-history-drop-after');
                });
            bestChip.classList.add(this.gpgHistoryDragAfter
                ? 'lab-history-drop-after' : 'lab-history-drop');
            const rect = bestChip.getBoundingClientRect();
            let line = document.querySelector<HTMLElement>(
                '[data-history-drop-line]');
            if (!line) {
                line = document.createElement('div');
                line.dataset.historyDropLine = '1';
                line.className = 'lab-history-drop-line';
                document.body.appendChild(line);
            }
            line.style.display = 'block';
            line.style.left = `${bestX}px`;
            line.style.top = `${rect.top - 3}px`;
            line.style.height = `${rect.height + 6}px`;
        });
        this.element.addEventListener('dragleave', (event) => {
            const item = (event.target as HTMLElement).closest<HTMLElement>(
                '[data-gpg-history-item]');
            item?.classList.remove('lab-history-drop');
            item?.classList.remove('lab-history-drop-after');
            document.querySelector<HTMLElement>('[data-history-drop-line]')
                ?.style.setProperty('display', 'none');
        });
        this.element.addEventListener('drop', (event) => {
            const targetEl = event.target as HTMLElement;
            const target = targetEl.closest<HTMLElement>(
                '[data-gpg-history-item]');
            const list = targetEl.closest<HTMLElement>(
                '[data-gpg-history-list]');
            if (!list || this.gpgHistoryDragIndex < 0) return;
            event.preventDefault();
            let to = this.gpgHistoryDropIndex >= 0
                ? this.gpgHistoryDropIndex
                : Number(target?.dataset.gpgHistoryItem || -1);
            if (to < 0) return;
            if (this.gpgHistoryDragAfter) to += 1;
            if (to > this.gpgHistoryDragIndex) to -= 1;
            if (to === this.gpgHistoryDragIndex) return;
            const [moved] = this.gpgSearchHistory.splice(
                this.gpgHistoryDragIndex, 1);
            this.gpgSearchHistory.splice(to, 0, moved);
            this.gpgHistoryDragIndex = -1;
            this.gpgHistoryDropIndex = -1;
            this.element.querySelectorAll(
                '.lab-history-drop,.lab-history-drop-after')
                .forEach((node) => {
                    node.classList.remove('lab-history-drop');
                    node.classList.remove('lab-history-drop-after');
                });
            document.querySelector<HTMLElement>('[data-history-drop-line]')
                ?.style.setProperty('display', 'none');
            try {
                window.localStorage.setItem(
                    'minibt.lab.gpg_search_history',
                    JSON.stringify(this.gpgSearchHistory));
            } catch { /* ignore */ }
            this.renderGpgHistory();
        });
        this.element.addEventListener('dragstart', (event) => {
            const target = event.target as HTMLElement;
            const item = target.closest<HTMLElement>(
                '[data-gpg-conflict-item]');
            if (!item) return;
            this.gpgConflictDragIndex = Number(
                item.dataset.gpgConflictItem || -1);
        });
        this.element.addEventListener('dragover', (event) => {
            const target = event.target as HTMLElement;
            const list = target.closest<HTMLElement>(
                '[data-gpg-conflict-list]');
            const rows = Array.from(this.element.querySelectorAll<HTMLElement>(
                '[data-gpg-conflict-item]'));
            if (!list || !rows.length) return;
            event.preventDefault();
            let bestRow = rows[0];
            let bestY = bestRow.getBoundingClientRect().top;
            let bestAfter = false;
            let bestDistance = Number.POSITIVE_INFINITY;
            for (const row of rows) {
                const rect = row.getBoundingClientRect();
                for (const [edge, after] of [[rect.top, false],
                    [rect.bottom, true]] as Array<[number, boolean]>) {
                    const distance = Math.abs(event.clientY - edge);
                    if (distance < bestDistance) {
                        bestDistance = distance;
                        bestRow = row;
                        bestY = edge;
                        bestAfter = after;
                    }
                }
            }
            this.gpgConflictDragAfter = bestAfter;
            this.gpgConflictDropIndex = Number(
                bestRow.dataset.gpgConflictItem || -1);
            this.element.querySelectorAll(
                '.lab-conflict-drop,.lab-conflict-drop-after')
                .forEach((node) => {
                    node.classList.remove('lab-conflict-drop');
                    node.classList.remove('lab-conflict-drop-after');
                });
            bestRow.classList.add(this.gpgConflictDragAfter
                ? 'lab-conflict-drop-after' : 'lab-conflict-drop');
            let line = document.querySelector<HTMLElement>(
                '[data-conflict-drop-line]');
            if (!line) {
                line = document.createElement('div');
                line.dataset.conflictDropLine = '1';
                line.className = 'lab-conflict-drop-line';
                document.body.appendChild(line);
            }
            const rect = bestRow.getBoundingClientRect();
            const grid = this.gpgConflictGrid;
            line.style.display = 'block';
            line.style.left = `${Math.round(rect.left / grid) * grid}px`;
            line.style.top = `${Math.round(bestY / grid) * grid - 1}px`;
            line.style.width = `${
                Math.round(rect.width / grid) * grid}px`;
        });
        this.element.addEventListener('drop', (event) => {
            const target = (event.target as HTMLElement).closest<HTMLElement>(
                '[data-gpg-conflict-item]');
            if (this.gpgConflictDragIndex < 0) return;
            event.preventDefault();
            let to = this.gpgConflictDropIndex >= 0
                ? this.gpgConflictDropIndex
                : Number(target?.dataset.gpgConflictItem || -1);
            if (to < 0) return;
            if (this.gpgConflictDragAfter) to += 1;
            if (to > this.gpgConflictDragIndex) to -= 1;
            if (to === this.gpgConflictDragIndex) return;
            const [moved] = this.gpgShortcutConflicts.splice(
                this.gpgConflictDragIndex, 1);
            this.gpgShortcutConflicts.splice(to, 0, moved);
            this.gpgConflictDragIndex = -1;
            this.gpgConflictDropIndex = -1;
            this.element.querySelectorAll(
                '.lab-conflict-drop,.lab-conflict-drop-after')
                .forEach((node) => {
                    node.classList.remove('lab-conflict-drop');
                    node.classList.remove('lab-conflict-drop-after');
                });
            this.hideConflictDropLine();
            this.saveShortcutConflicts();
        });
        this.element.addEventListener('focusin', (event) => {
            if ((event.target as HTMLElement).matches(
                '[data-lab="gpg-highlight-ms"]')) {
                this.restoreGpgHighlightSelection();
            }
        });
        this.element.addEventListener('focusout', (event) => {
            if ((event.target as HTMLElement).matches(
                '[data-lab="gpg-highlight-ms"]')) {
                const input = event.target as HTMLInputElement;
                this.gpgHighlightAnchor = input.selectionStart
                    ?? this.gpgHighlightAnchor;
                this.gpgHighlightFocus = input.selectionEnd
                    ?? this.gpgHighlightFocus;
                this.saveGpgHighlightSelection();
            }
        });
        this.element.addEventListener('animationend', (event) => {
            const target = event.target as HTMLElement;
            if (target.matches(
                '[data-lab-run="gpg-flash-direction-preset"]')
                && String(event.animationName).includes('lab-focus-ring')) {
                const order = ['auto', 'left', 'right'];
                let index = order.indexOf(this.gpgFlashDirectionOverride);
                if (index < 0) {
                    const direction = this.gpgFlashDirectionOverride;
                    this.gpgFocusWarnCounts.set(direction,
                        (this.gpgFocusWarnCounts.get(direction) || 0) + 1);
                    this.gpgFocusWarnLast.set(direction,
                        new Date().toISOString());
                    this.gpgFocusWarnRequest.set(direction,
                        this.gpgCurrentRequestId);
                    this.gpgFocusWarnIndex.set(direction,
                        ['auto', 'left', 'right'].indexOf(direction));
                    this.refreshFocusWarnStats();
                    const message = 'focus index out of bounds: '
                        + direction;
                    console.warn('[lab]', message);
                    if (!this.gpgFocusWarned.has(direction)) {
                        this.gpgFocusWarned.add(direction);
                        this.options.onCommand('lab_gpg', {
                            action: 'append_log',
                            text: `[WARN] ${message}`});
                    }
                    index = 0;
                }
                this.options.onFocusRingAnimationEnd?.({
                    direction: this.gpgFlashDirectionOverride,
                    button: target,
                    index,
                });
            }
            if (target.matches('.lab-arrow-reset-flash')) {
                const detail = {px: this.gpgArrowFlashPx,
                    direction: this.gpgArrowDirection,
                    source: this.gpgArrowAnimationSource};
                target.classList.remove('lab-arrow-reset-flash');
                target.classList.remove('lab-arrow-reset-left');
                target.classList.remove('lab-arrow-reset-right');
                this.gpgArrowFlash = false;
                this.gpgArrowFlashPx = 0;
                this.setStatus('lab-pf-status', '方向重置动画完成');
                this.options.onArrowAnimationEnd?.(detail);
            }
        });
        this.element.addEventListener('input', (event) => {
            const target = event.target as HTMLElement;
            if (target.matches('[data-lab="template-search"]')) {
                this.templateSearch = (target as HTMLInputElement).value;
                this.renderTemplateList();
            } else if (target.matches('[data-lab="gpg-undo-warn"]')
                || target.matches('[data-lab="gpg-undo-danger"]')) {
                this.validateThresholdInput(target as HTMLInputElement);
            } else if (target.matches('[data-lab="gpg-highlight-ms"]')) {
                const input = target as HTMLInputElement;
                this.gpgHighlightCursor = input.selectionStart
                    ?? input.value.length;
                this.gpgHighlightRangeStart = input.selectionStart
                    ?? this.gpgHighlightCursor;
                this.gpgHighlightRangeEnd = input.selectionEnd
                    ?? this.gpgHighlightRangeStart;
                this.gpgHighlightDirection = input.selectionDirection
                    || 'none';
                this.gpgHighlightAnchor =
                    this.gpgHighlightDirection === 'backward'
                        ? this.gpgHighlightRangeEnd
                        : this.gpgHighlightRangeStart;
                this.gpgHighlightFocus =
                    this.gpgHighlightDirection === 'backward'
                        ? this.gpgHighlightRangeStart
                        : this.gpgHighlightRangeEnd;
                this.saveGpgHighlightSelection();
            } else if (target.matches('[data-lab="gpg-migration-page"]')) {
                this.scheduleMigrationPage(
                    Number((target as HTMLInputElement).value));
            } else if (target.matches('[data-lab="gpg-log-search"]')) {
                this.gpgLogSearch = (target as HTMLInputElement).value;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_stage_filter', this.gpgLogSearch);
                } catch { /* ignore */ }
                this.updateGpgLogView();
            }
        });
        attachBackToTop(this.element, this.element);
        // 选择合约后自动读取列（价格下拉不空着）✓
        this.renderFactorSelection();
        this.renderContext();
    }

    /** 外部 API：切换箭头档位并触发回调（source=api）✓ */
    triggerArrowPreset(px: number, source = 'api',
                       signal?: AbortSignal, timeoutMs = 0): Promise<{
        px: number; direction: 'left' | 'right'; source: string;
        elapsedMs: number; requestId: string;
    }> {
        if (signal?.aborted) {
            return Promise.reject(new DOMException('aborted', 'AbortError'));
        }
        const requestId = `arrow-${Date.now()}-${++this.gpgRequestSeq}`;
        this.gpgCurrentRequestId = requestId;
        const controller = new AbortController();
        this.gpgAbortControllers.set(requestId, controller);
        this.gpgRequestStarted.set(requestId, performance.now());
        signal?.addEventListener('abort', () => controller.abort(),
            {once: true});
        this.setArrowPx(px, source);
        const started = performance.now();
        return new Promise((resolve, reject) => {
            let settled = false;
            let done = 0;
            let timeout = 0;
            const finish = (fn: () => void): void => {
                if (settled) return;
                settled = true;
                if (done) window.clearTimeout(done);
                if (timeout) window.clearTimeout(timeout);
                this.gpgAbortControllers.delete(requestId);
                this.gpgRequestStarted.delete(requestId);
                fn();
            };
            timeout = timeoutMs > 0 ? window.setTimeout(() => {
                finish(() => reject(new DOMException(
                    'timeout', 'TimeoutError')));
            }, timeoutMs) : 0;
            done = window.setTimeout(() => {
                finish(() => resolve({
                    px: this.gpgArrowPx,
                    direction: this.gpgArrowDirection,
                    source,
                    elapsedMs: Math.round(
                        performance.now() - started),
                    requestId,
                }));
            }, 300);
            controller.signal.addEventListener('abort', () => {
                finish(() => reject(new DOMException(
                    'aborted', 'AbortError')));
            }, {once: true});
        });
    }

    /** 取消指定 requestId 的箭头触发 ✓ */
    cancelArrowRequest(requestId: string): {
        cancelled: boolean; requestId: string; elapsedMs: number;
    } {
        const controller = this.gpgAbortControllers.get(requestId);
        if (!controller) {
            return {cancelled: false, requestId, elapsedMs: 0};
        }
        const started = this.gpgRequestStarted.get(requestId) ||
            performance.now();
        const elapsedMs = Math.round(performance.now() - started);
        controller.abort();
        this.gpgAbortControllers.delete(requestId);
        this.gpgRequestStarted.delete(requestId);
        this.options.onCommand('lab_gpg', {action: 'append_log',
            text: `[${this.gpgCancelLogLevel}] cancel ${
                requestId} after ${elapsedMs}ms`});
        return {cancelled: true, requestId, elapsedMs};
    }

    show(): void { this.element.style.display = 'block'; }
    hide(): void {
        this.element.style.display = 'none';
        this.factorPicker?.close();
        this.hideWait();
    }

    private dismissToast(node: HTMLElement): void {
        node.classList.remove('show');
        window.setTimeout(() => node.remove(), 220);
    }

    private toast(text: string, level = 'info'): void {
        const icons: Record<string, string> = {
            info: 'ℹ️', success: '✅', warning: '⚠️', error: '❌',
        };
        let stack = document.querySelector<HTMLElement>(
            '[data-lab-toast-stack]');
        if (!stack) {
            stack = document.createElement('div');
            stack.dataset.labToastStack = '1';
            stack.className = 'lab-toast-stack';
            document.body.appendChild(stack);
        }
        let clear = stack.querySelector<HTMLElement>('[data-toast-clear]');
        if (!clear) {
            clear = document.createElement('button');
            clear.dataset.toastClear = '1';
            clear.className = 'lab-toast-clear';
            clear.textContent = '全部关闭';
            clear.title = '全部关闭（Alt+T）';
            clear.addEventListener('click', () => {
                const items = stack?.querySelectorAll<HTMLElement>(
                    '.lab-toast');
                if (items && items.length > 1
                    && !window.confirm(p7T('关闭全部 Toast？'))) return;
                items?.forEach((item) => this.dismissToast(item));
            });
            stack.appendChild(clear);
        }
        const node = document.createElement('div');
        node.className = `lab-toast lab-toast-${level}`;
        node.innerHTML = `<span>${icons[level] || icons.info} ${
            esc(text)}</span><button data-toast-close title="关闭">×</button>`;
        node.querySelector('[data-toast-close]')?.addEventListener(
            'click', () => this.dismissToast(node));
        while (stack.querySelectorAll('.lab-toast').length >= 3) {
            stack.querySelector('.lab-toast')?.remove();
        }
        stack.appendChild(node);
        window.setTimeout(() => node.classList.add('show'), 10);
        window.setTimeout(() => {
            node.classList.remove('show');
            window.setTimeout(() => node.remove(), 220);
        }, 1800);
    }

    applyTheme(theme: DeskTheme): void {
        const changed = this.theme !== theme;
        const modeKey = themeMode(theme) as 'light' | 'dark';
        if (changed) {
            const mode = this.gpgThemeFlashModes[modeKey] || 'auto';
            this.gpgThemeDirection = mode === 'auto'
                ? (modeKey === 'light' ? 'to-light' : 'to-dark')
                : mode;
        }
        this.theme = theme;
        this.element.className = `desk-suite-page desk-suite-lab theme-${modeKey}`;
        this.contractPicker?.setTheme(modeKey);
        this.refreshFlashPresetButtons();
        if (changed && this.gpgShakeDirectionOverride === 'auto') {
            this.gpgShakeDirection = modeKey === 'light' ? 'right' : 'left';
        }
        if (changed) {
            const line = document.querySelector<HTMLElement>(
                '[data-history-drop-line]');
            if (this.gpgFlashEnabled && line
                && line.style.display !== 'none') {
                if (this.gpgThemeFlashTimer !== null) {
                    window.clearTimeout(this.gpgThemeFlashTimer);
                }
                line.style.animationDuration = `${this.gpgFlashDurationMs}ms`;
                line.classList.remove('lab-history-theme-flash');
                void line.offsetWidth;
                line.classList.add('lab-history-theme-flash',
                    `lab-history-theme-${this.gpgThemeDirection}`);
                this.gpgThemeFlashTimer = window.setTimeout(() => {
                    line.classList.remove('lab-history-theme-flash');
                    line.classList.remove('lab-history-theme-to-light');
                    line.classList.remove('lab-history-theme-to-dark');
                    line.style.animationDuration = '';
                    this.gpgThemeFlashTimer = null;
                }, this.gpgFlashDurationMs);
            }
        }
        // 图表 HTML 的主题是**生成时烤进去**的（LWC 不会读 desk 的 CSS）→
        // 切主题后重新生成一次当前因子图表，否则 iframe 还是旧黑/白底 ✗
        if (changed && this.tab === 'factor' && this.data.analysis) {
            window.setTimeout(() => this.sendAnalyze(true), 0);
        } else if (changed && this.tab === 'factor' && this.data.charts
            && this.contracts.length) {
            window.setTimeout(() => this.sendCharts(true), 0);
        }
    }

    // ------------------------------------------------------------ 骨架
    private skeleton(): string {
        return `
        <div class="desk-suite-buttons" data-lab-tabs>
            ${LAB_TABS.map((item, index) => `
                <button class="desk-tool${index === 0 ? ' on' : ''}"
                        data-lab-tab="${item.id}">${esc(item.label)}</button>`
            ).join('')}
            <span class="desk-muted" id="lab-root-hint"></span>
        </div>
        <div class="lab-context" data-lab="lab-context"></div>

        <datalist id="lab-data-names"></datalist>

        <!-- ⓪ 因子评估 -->
        <div data-lab-panel="factor">
            <section class="desk-suite-card">
                <h3>数据与价格 <span class="desk-muted">先「读取列」再选价格 / 收益列</span></h3>
                <div class="desk-suite-form">
                    <label>价格列<select data-lab="fa-price"><option value="">（先读取列）</option></select></label>
                    <label>或未来收益列<select data-lab="fa-returncol">
                        <option value="">（用价格列算）</option>
                    </select></label>
                    <label>horizons<input data-lab="fa-horizons" value="1,2,3,5,10"></label>
                    <label>分层档数<input data-lab="fa-groups" type="number" value="5"></label>
                    <label>IC 窗口<input data-lab="fa-window" type="number" value="60"></label>
                    <label>相关法<select data-lab="fa-method">
                        <option value="spearman">spearman（秩相关）</option>
                        <option value="pearson">pearson</option>
                    </select></label>
                    <label>滞后<input data-lab="fa-lag" type="number" value="0"></label>
                </div>
                <div class="desk-suite-doc">
                    <div class="desk-suite-doc-head">合约（多选 = 截面分析）
                        <span class="desk-muted" data-lab="fa-contract-hint">
                            未选择（用上面的单文件）</span>
                    </div>
                    <div class="lab-contract-list" data-lab="fa-contracts">
                        <span class="muted">还没选合约 —— 点「＋ 添加合约」</span>
                    </div>
                    <div class="desk-suite-form">
                        <label>连续合约复权<select data-lab="roll-mode">
                            <option value="ratio">比例复权</option>
                            <option value="difference">价差复权</option>
                            <option value="none">不复权</option>
                        </select></label>
                        <label>换月依据<select data-lab="roll-column">
                            <option value="volume">成交量</option>
                            <option value="open_interest">持仓量</option>
                        </select></label>
                        <label>切换阈值<input data-lab="roll-switch"
                            type="number" step="0.1" value="1"></label>
                        <label>最短持有<input data-lab="roll-hold"
                            type="number" step="1" value="0"></label>
                        <label>换月模板<select data-lab="roll-template">
                            <option value="">（无）</option>
                        </select></label>
                    </div>
                </div>
                <div class="desk-suite-doc">
                    <div class="desk-suite-doc-head">因子指标
                        <span class="desk-muted" id="lab-fa-kind">
                            点「添加因子指标」→ 选 minibt 内置指标；
                            IndSeries 直接做因子，IndFrame 选 Line</span>
                    </div>
                    <div class="lab-factor-list" data-lab="fa-factors">
                        <span class="muted">还没有因子</span>
                    </div>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="contracts">＋ 添加合约</button>
                    <button class="desk-tool primary" data-lab-run="factor-add">＋ 添加因子指标</button>
                    <button class="desk-tool primary" data-lab-run="factor-expression">＋ 添加因子表达式</button>
                    <button class="desk-tool" data-lab-run="contracts-clear">清空合约</button>
                    <button class="desk-tool" data-lab-run="factor-clear">清空因子</button>
                    <button class="desk-tool" data-lab-run="columns">读取列</button>
                    <button class="desk-tool primary" data-lab-run="factor">运行因子分析</button>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-lab-run="roll-contracts">构建连续合约</button>
                    <button class="desk-tool" data-lab-run="roll-template-save">保存换月模板</button>
                    <button class="desk-tool" data-lab-run="roll-template-apply">套用换月模板</button>
                    <button class="desk-tool" data-lab-run="roll-template-default">设为默认模板</button>
                    <button class="desk-tool" data-lab-run="roll-template-clear-default">取消默认</button>
                    <button class="desk-tool" data-lab-run="roll-template-rename">重命名换月模板</button>
                    <button class="desk-tool danger" data-lab-run="roll-template-delete">删除换月模板</button>
                </div>
                <div class="desk-suite-hint" id="lab-fa-status">
                    分析后自动出图；合约 / 因子 / 分组可在下方多选筛选。
                </div>
            </section>
            <div id="lab-fa-out"></div>
            <div id="lab-strategy-out"></div>
            <section class="desk-suite-card">
                <h3>图表筛选 <span class="desk-muted">合约 / 因子 / 分组可多选</span></h3>
                <div class="desk-suite-form">
                    <div class="desk-suite-doc">
                        <div class="desk-suite-doc-head">合约</div>
                        <div class="lab-checks" data-lab="chart-contracts"></div>
                    </div>
                    <div class="desk-suite-doc">
                        <div class="desk-suite-doc-head">因子</div>
                        <div class="lab-checks" data-lab="chart-factors"></div>
                    </div>
                    <div class="desk-suite-doc">
                        <div class="desk-suite-doc-head">持有期（horizon）</div>
                        <div class="lab-checks" data-lab="chart-horizons"></div>
                    </div>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="charts-regenerate">按选择重新生成</button>
                </div>
                <div class="desk-suite-hint" id="lab-charts-status">
                    运行因子分析后自动出图；下拉可只显示部分合约 / 因子 / 分组。
                </div>
            </section>
            <div id="lab-summary-chart"></div>
            <div id="lab-fa-charts"></div>
            <section class="desk-suite-card">
                <h3>相关性去重（价格 + 因子） <span class="desk-muted">|r| ≥ 阈值只留一个</span></h3>
                <div class="desk-suite-form">
                    <label>阈值<input data-lab="fa-threshold" type="number"
                               step="0.05" value="0.8"></label>
                    <div class="desk-suite-hint" id="lab-fc-hint">
                        参与：价格列（默认 close）+ 上方已选因子；
                        计算的是因子值，不是原始 KLine 列。
                    </div>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-lab-run="factor-corr">算相关性</button>
                </div>
            </section>
            <div id="lab-fc-out"></div>
            <section class="desk-suite-card">
                <h3>多因子合成 <span class="desk-muted">IC / ICIR / 等权 → 合成分数</span></h3>
                <div class="desk-suite-form">
                    <label>合成方法<select data-lab="fc-method">
                        <option value="icir">ICIR 加权</option>
                        <option value="ic">IC 加权</option>
                        <option value="equal">等权</option>
                        <option value="model">GBDT 模型</option>
                        <option value="ridge">岭回归</option>
                    </select></label>
                    <label class="inline"><input type="checkbox"
                        data-lab="fc-orth"> 因子正交化</label>
                    <label>持有期<input data-lab="fc-horizon" type="number" value="1"></label>
                    <label>训练比例<select data-lab="fc-train">
                        <option value="0.6">60%</option>
                        <option value="0.7">70%</option>
                        <option value="0.8">80%</option>
                    </select></label>
                    <label>分层档数<input data-lab="fc-groups" type="number" value="5"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="factor-combine">合成因子</button>
                </div>
                <div class="desk-suite-hint" id="lab-fc-combine-status">
                    至少选 2 个因子；权重只用训练段计算，样本外单独统计。
                </div>
            </section>
            <div id="lab-fc-combine-out"></div>
        </div>

        <div data-lab-panel="signal" style="display:none">
            <section class="desk-suite-card">
                <h3>Signal 因子研究 <span class="desk-muted">公式 / 多因子 → 切分 IC / 分位 / 多空</span></h3>
                <div class="desk-suite-doc">
                    <div class="desk-suite-doc-head">合约
                        <span class="desk-muted" data-lab="sg-contract-hint">
                            与因子评估页共用已选合约</span>
                    </div>
                    <div class="desk-suite-buttons">
                        <button class="desk-tool" data-lab-run="signal-goto-factor">去因子评估选合约 / 因子</button>
                    </div>
                </div>
                <div class="desk-suite-form">
                    <label class="wide">因子表达式
                        <input data-lab="sg-expression"
                            value="CSRank(Ref($close, 5) / $close - 1)"
                            placeholder="CSRank(Ref($close, 20) / $close - 1)"></label>
                    <label>名称<input data-lab="sg-name" placeholder="signal"></label>
                    <label>持有期 h<input data-lab="sg-horizon" type="number" value="1"></label>
                    <label>分层档数<input data-lab="sg-groups" type="number" value="5"></label>
                    <label>切分比例 train,valid,test
                        <input data-lab="sg-ratios" value="0.6,0.2,0.2"></label>
                    <label>价格列<input data-lab="sg-price" value="close"></label>
                    <label>相关法<select data-lab="sg-method">
                        <option value="spearman">spearman（Rank IC）</option>
                        <option value="pearson">pearson</option>
                    </select></label>
                    <label>IC 窗口（0=自适应）
                        <input data-lab="sg-window" type="number" value="0"></label>
                    <label>方向<select data-lab="sg-direction">
                        <option value="auto">自动（仅训练段判断）</option>
                        <option value="1">做多高分</option>
                        <option value="-1">反向（做空高分）</option>
                    </select></label>
                    <label>单边成本<input data-lab="sg-cost" type="number"
                        step="0.0001" value="0"></label>
                    <label>单标的择时窗口<input data-lab="sg-timing"
                        type="number" value="60"></label>
                    <label class="inline"><input type="checkbox"
                        data-lab="sg-purge" checked> 切分处按 h purge</label>
                    <label class="inline"><input type="checkbox"
                        data-lab="sg-long-short" checked> 多空组合</label>
                    <label class="inline"><input type="checkbox"
                        data-lab="sg-use-factors"> 用因子评估页已选因子（≥2）</label>
                    <label>多因子合成<select data-lab="sg-combine">
                        <option value="icir">ICIR 加权（训练段）</option>
                        <option value="ic">IC 加权（训练段）</option>
                        <option value="equal">等权</option>
                    </select></label>
                    <label class="inline"><input type="checkbox"
                        data-lab="sg-publish" checked> 发布配置快照</label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="signal-study">运行 Signal 研究</button>
                </div>
                <div class="desk-suite-hint" id="lab-sg-status">
                    训练 / 验证 / 测试按时间切分并 purge；多因子权重只用训练段。
                </div>
            </section>
            <div id="lab-sg-out"></div>
        </div>

        <div data-lab-panel="overfit" style="display:none">
            <section class="desk-suite-card">
                <h3>过拟合检验 <span class="desk-muted">PSR / DSR / PBO</span></h3>
                <div class="desk-suite-form">
                    <label class="wide">收益率 CSV（或 LocalDatas 名）
                        <input data-lab="of-returns" list="lab-data-names"
                               placeholder="strategy-lab/backtests/001/walkforward_oos.csv">
                    </label>
                    <label>收益率列名<input data-lab="of-column"
                               placeholder="留空 = 唯一数值列"></label>
                    <label>周期（年化）<input data-lab="of-periods" type="number" value="252"></label>
                    <label>尝试次数 N<input data-lab="of-trials" type="number" value="1"
                               title="试过多少组参数；1 = 不校正"></label>
                    <label>跨尝试方差 var(SR)<input data-lab="of-var" type="number"
                               step="0.0001" placeholder="可空"></label>
                    <label class="wide">参数扫描 CSV（取每行单期夏普，可空）
                        <input data-lab="of-trial-path"
                               placeholder="strategy-lab/optimization/001.csv">
                    </label>
                    <label>扫描表夏普列<input data-lab="of-trial-column"
                               placeholder="留空 = sharpe"></label>
                    <label class="wide">收益率矩阵 CSV（T×N，每列一组参数 → PBO，可空）
                        <input data-lab="of-perf" placeholder="scan_matrix.csv">
                    </label>
                    <label>PBO 切分块数<input data-lab="of-splits" type="number" value="10"></label>
                    <label class="inline"><input type="checkbox" data-lab="of-boot" checked>
                        同时算 bootstrap 置信区间</label>
                    <label>bootstrap 块长<input data-lab="of-block" type="number" value="1"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="overfit">开始检验</button>
                </div>
                <div class="desk-suite-hint" id="lab-of-status">
                    DSR ≥ 0.95 且 PBO ≤ 0.10 才算「低风险」；样本不足 30 笔时别急着下结论。
                </div>
            </section>
            <div id="lab-of-out"></div>
        </div>

        <div data-lab-panel="scan" style="display:none">
            <section class="desk-suite-card">
                <h3>参数扫描分析 <span class="desk-muted">平原 / 尖峰</span></h3>
                <div class="desk-suite-form">
                    <label class="wide">扫描结果 CSV（一行 = 一组参数）
                        <input data-lab="sc-path" list="lab-data-names"
                               placeholder="strategy-lab/optimization/001.csv">
                    </label>
                    <label>参数列（逗号分隔）<input data-lab="sc-params"
                               placeholder="留空 = 自动推断"></label>
                    <label>目标列<input data-lab="sc-objective"
                               placeholder="留空 = sharpe / score"></label>
                    <label>方向<select data-lab="sc-maximize">
                        <option value="1">最大化</option>
                        <option value="0">最小化</option>
                    </select></label>
                    <label>相邻距离<input data-lab="sc-distance" type="number" value="1"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="scan">分析</button>
                </div>
                <div class="desk-suite-hint" id="lab-sc-status">
                    最优参数附近一片都还行 = 平原；只有一格好 = 尖峰（过拟合）。
                </div>
            </section>
            <div id="lab-sc-out"></div>
            <div id="lab-sc-cell"></div>
        </div>

        <div data-lab-panel="walkforward" style="display:none">
            <section class="desk-suite-card">
                <h3>Walk-forward <span class="desk-muted">训练 → 测试 → 拼接</span></h3>
                <div class="desk-suite-form">
                    <label>模式<select data-lab="wf-mode">
                        <option value="returns">已有收益序列（窗口统计）</option>
                        <option value="strategy">策略文件（每窗跑一次回测）</option>
                    </select></label>
                    <label class="wide">收益率 CSV（returns 模式）
                        <input data-lab="wf-returns" list="lab-data-names"
                               placeholder="walkforward_oos.csv">
                    </label>
                    <label>收益率列<input data-lab="wf-column"
                               placeholder="留空 = 唯一数值列"></label>
                    <label class="wide">策略文件（strategy 模式）
                        <input data-lab="wf-file" placeholder="C:/.../my_strategy.py">
                    </label>
                    <label>数据名<input data-lab="wf-name" value="data"
                               title="策略里 get_kline(...) 用的名字"></label>
                    <label class="wide">数据 CSV
                        <input data-lab="wf-data" list="lab-data-names">
                    </label>
                    <label class="wide">参数（JSON，可空）
                        <input data-lab="wf-params" placeholder='{"length1": 20}'>
                    </label>
                    <label>训练根数<input data-lab="wf-train" type="number" value="240"></label>
                    <label>测试根数<input data-lab="wf-test" type="number" value="60"></label>
                    <label>步长<input data-lab="wf-step" type="number" value="60"></label>
                    <label>切窗方式<select data-lab="wf-window">
                        <option value="rolling">滚动</option>
                        <option value="anchored">锚定</option>
                    </select></label>
                    <label class="inline"><input type="checkbox"
                        data-lab="wf-optimize"> 训练窗内调参</label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="walkforward">开始</button>
                </div>
                <div class="desk-suite-hint" id="lab-wf-status">
                    strategy 模式：每个窗口内跑一次回测，只用该窗的数据（防未来函数）。
                </div>
            </section>
            <div id="lab-wf-out"></div>
        </div>

        <div data-lab-panel="portfolio" style="display:none">
            <section class="desk-suite-card">
                <h3>组合回测 <span class="desk-muted">TopkDropout → 指标 / 图 7</span></h3>
                <div class="desk-suite-doc">
                    <div class="desk-suite-doc-head">合约
                        <span class="desk-muted" data-lab="pf-contract-hint">
                            使用因子评估页已选合约</span>
                    </div>
                    <div class="lab-contract-list" data-lab="pf-contracts">
                        <span class="muted">还没有合约 —— 先到因子评估添加</span>
                    </div>
                </div>
                <div class="desk-suite-form">
                    <label>因子（可多选，来自因子评估）
                        <select data-lab="pf-factor" multiple size="4">
                            <option value="">20 日反转（默认）</option>
                        </select>
                    </label>
                    <label>topk<input data-lab="pf-topk" type="number" value="3"></label>
                    <label>bottomk<input data-lab="pf-bottomk" type="number" value="1"></label>
                    <label>单标的最大权重<input data-lab="pf-maxweight"
                        type="number" step="0.01" value="0"></label>
                    <label>当日成交量下限<input data-lab="pf-minvolume"
                        type="number" step="1" value="0"></label>
                    <label>容量参与率<input data-lab="pf-participation"
                        type="number" step="0.01" value="0.1"></label>
                    <label>账户<select data-lab="pf-account">
                        <option value="">当前账户</option>
                    </select></label>
                    <label>目标资金<input data-lab="pf-capital"
                        type="number" step="10000" value="0"></label>
                    <button class="desk-tool" data-lab-run="account-capital">从账户带入</button>
                    <button class="desk-tool" data-lab-run="account-capital-all">全部账户</button>
                    <label class="inline"><input type="checkbox"
                        data-lab="pf-longshort"> 多空组合</label>
                    <label>n_drop<input data-lab="pf-ndrop" type="number" value="1"></label>
                    <label>调仓间隔<input data-lab="pf-rebalance" type="number" value="1"></label>
                    <label>开仓成本<input data-lab="pf-open" type="number"
                               step="0.0001" value="0.0005"></label>
                    <label>平仓成本<input data-lab="pf-close" type="number"
                               step="0.0001" value="0.0015"></label>
                    <label>涨跌停<input data-lab="pf-limit" type="number"
                               step="0.005" value="0.095"></label>
                    <label>周期（年化）<select data-lab="pf-periods">
                        <option value="0">自动（按数据周期）</option>
                        <option value="252">252（日线）</option>
                        <option value="1008">1008（60 分）</option>
                        <option value="12096">12096（1 分）</option>
                    </select></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="portfolio">运行回测</button>
                </div>
                <div class="desk-suite-hint" id="lab-pf-status">
                    结果自动写台账（runs.jsonl）；图 7 用 qlib 的 7 个 pane。
                </div>
            </section>
            <div id="lab-pf-out"></div>
        </div>

        <div data-lab-panel="allocation" style="display:none">
            <section class="desk-suite-card">
                <h3>资产配置 / 组合优化 <span class="desk-muted">多策略收益 → 权重 / 净值</span></h3>
                <div class="desk-suite-doc">
                    <div class="desk-suite-doc-head">收益序列（勾选实验台账记录）
                        <button class="desk-tool" data-lab-run="allocation-refresh">刷新实验</button>
                    </div>
                    <div id="lab-alloc-runs" class="desk-suite-hint">切到此页会自动读取实验台账。</div>
                </div>
                <div class="desk-suite-form">
                    <label>分配方法<select data-lab="alloc-method">
                        <option value="equal">等权</option>
                        <option value="inverse_vol">逆波动</option>
                        <option value="min_variance">最小风险</option>
                        <option value="max_return">最大收益</option>
                        <option value="max_utility">最大效用</option>
                        <option value="max_sharpe">最大夏普</option>
                        <option value="risk_parity">风险平价</option>
                        <option value="risk_budget">风险预算</option>
                        <option value="max_diversification">最大分散</option>
                        <option value="benchmark_tracking">基准跟踪</option>
                        <option value="hrp">HRP</option>
                        <option value="herc">HERC</option>
                        <option value="schur">Schur</option>
                        <option value="nco">NCO</option>
                        <option value="custom">自定义 allocation.py</option>
                    </select></label>
                    <label>回看窗口<input data-lab="alloc-window" type="number" value="60"></label>
                    <label>调仓间隔<input data-lab="alloc-rebalance" type="number" value="1"></label>
                    <label>单边成本<input data-lab="alloc-cost" type="number" step="0.0001" value="0.0005"></label>
                    <label>年化周期<select data-lab="alloc-periods">
                        <option value="0">自动（按数据周期）</option>
                        <option value="252">252（日线）</option>
                        <option value="1008">1008（60 分）</option>
                        <option value="12096">12096（1 分）</option>
                    </select></label>
                    <label>单资产下限（数值或 JSON）<input data-lab="alloc-minweight" placeholder="0 或 {&quot;A&quot;:0.05}"></label>
                    <label>单资产上限（数值或 JSON）<input data-lab="alloc-maxweight" placeholder="1 或 {&quot;A&quot;:0.5}"></label>
                    <label>单边换手上限<input data-lab="alloc-turnover" type="number" step="0.05" value="0" placeholder="0=不限"></label>
                    <label>风险厌恶 λ<input data-lab="alloc-riskaversion" type="number" step="0.5" value="2"></label>
                    <label>无风险利率 rf<input data-lab="alloc-rf" type="number" step="0.001" value="0"></label>
                    <label>NCO 聚类数<input data-lab="alloc-nclusters" type="number" value="3"></label>
                    <label>基准（列名）<input data-lab="alloc-benchmark" placeholder="bench / 收益列名"></label>
                    <label>基准权重 JSON<input data-lab="alloc-benchmark-weights" placeholder='{&quot;A&quot;: 0.6, &quot;B&quot;: 0.4}'></label>
                    <label>自定义 allocation.py<input data-lab="alloc-custom-file" placeholder="C:/.../allocation.py"></label>
                    <label>自定义参数 JSON<input data-lab="alloc-custom-params" placeholder='{&quot;lookback&quot;: 20}'></label>
                    <label class="inline"><input type="checkbox" data-lab="alloc-longshort"> 允许做空</label>
                    <label class="inline"><input type="checkbox" data-lab="alloc-publish" checked> 发布配置快照</label>
                    <label>快照名称<input data-lab="alloc-name" placeholder="allocation"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="allocation-run">运行资产配置</button>
                </div>
                <div class="desk-suite-hint" id="lab-alloc-status">
                    下一收盘执行；权重由过去窗口估计；支持单资产上下限 / 换手上限 / 交易成本。
                </div>
            </section>
            <div id="lab-alloc-out"></div>
        </div>

        <div data-lab-panel="experiments" style="display:none">
            <section class="desk-suite-card">
                <h3>实验与发布 <span class="desk-muted">当前策略 → 稳健性 → 发布检查</span></h3>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="experiments-refresh">刷新实验</button>
                    <button class="desk-tool" data-lab-run="experiments-compare">对比选中</button>
                </div>
                <div class="desk-suite-hint" id="lab-exp-status">
                    默认读取当前 strategy-lab 的实验记录 / 发布状态。
                </div>
            </section>
            <div data-lab="research-layers"></div>
            <div id="lab-exp-out"></div>
            <section class="desk-suite-card">
                <h3>多策略分配 <span class="desk-muted">勾选实验 → 等权 / 风险平价</span></h3>
                <div class="desk-suite-form">
                    <label>分配方法<select data-lab="exp-alloc-method">
                        <option value="equal">等权</option>
                        <option value="inverse_vol">逆波动</option>
                        <option value="min_variance">最小风险</option>
                        <option value="max_return">最大收益</option>
                        <option value="max_utility">最大效用</option>
                        <option value="max_sharpe">最大夏普</option>
                        <option value="risk_parity">风险平价</option>
                        <option value="risk_budget">风险预算</option>
                        <option value="max_diversification">最大分散</option>
                        <option value="benchmark_tracking">基准跟踪</option>
                        <option value="hrp">HRP</option>
                        <option value="herc">HERC</option>
                        <option value="schur">Schur</option>
                        <option value="nco">NCO</option>
                        <option value="custom">自定义 allocation.py</option>
                    </select></label>
                    <label>回看窗口<input data-lab="exp-alloc-window" type="number" value="60"></label>
                    <label>调仓间隔<input data-lab="exp-alloc-rebalance" type="number" value="1"></label>
                    <label>单边成本<input data-lab="exp-alloc-cost" type="number" step="0.0001" value="0.0005"></label>
                    <label>预算模板<select data-lab="budget-template">
                        <option value="">（无）</option>
                    </select></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="experiments-allocate">分配选中实验</button>
                    <button class="desk-tool" data-lab-run="budget-template-save">保存预算模板</button>
                    <button class="desk-tool" data-lab-run="budget-template-apply">套用预算模板</button>
                </div>
                <div class="desk-suite-hint" id="lab-exp-alloc-status">
                    使用勾选实验的 returns.csv / report_normal.csv。
                </div>
            </section>
            <div id="lab-exp-alloc-out"></div>
            <section class="desk-suite-card">
                <h3>批量实验 <span class="desk-muted">同一策略按 horizon / 分组批量跑</span></h3>
                <div class="desk-suite-form">
                    <label>持有期（多选）<select data-lab="batch-horizons" multiple size="5">
                        <option value="1" selected>1</option>
                        <option value="2">2</option>
                        <option value="3">3</option>
                        <option value="5">5</option>
                        <option value="10">10</option>
                    </select></label>
                    <label>分层档数<input data-lab="batch-groups" type="number" value="5"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="batch-run">运行批量实验</button>
                </div>
                <div class="desk-suite-hint" id="lab-exp-batch-status">
                    使用当前策略 spec；每组会生成策略 / 回测 / 台账。
                </div>
            </section>
            <div id="lab-exp-batch-out"></div>
            <section class="desk-suite-card">
                <h3>实验模板 / 报告</h3>
                <div class="desk-suite-form">
                    <label>模板<select data-lab="exp-template">
                        <option value="">（还没有模板）</option>
                    </select></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-lab-run="template-save">保存当前策略模板</button>
                    <button class="desk-tool primary" data-lab-run="template-apply">套用并回测</button>
                    <button class="desk-tool" data-lab-run="report-current">生成研究报告</button>
                    <button class="desk-tool" data-lab-run="report-html">导出 HTML</button>
                    <button class="desk-tool" data-lab-run="candidates-add">加入发布候选</button>
                    <button class="desk-tool" data-lab-run="candidates-check">检查候选</button>
                </div>
                <div class="desk-suite-hint" id="lab-exp-template-status">
                    模板保存当前策略 spec；报告使用选中实验或最近一条记录。
                </div>
                <div class="desk-suite-form">
                    <label>搜索模板<input data-lab="template-search"
                        placeholder="按名称筛选"></label>
                    <label>类型<select data-lab="template-kind-filter">
                        <option value="">全部类型</option>
                        <option value="strategy">策略</option>
                        <option value="roll">换月</option>
                        <option value="risk_budget">风险预算</option>
                    </select></label>
                    <label>收藏<select data-lab="template-fav-filter">
                        <option value="">全部模板</option>
                        <option value="1"${this.templateFavoriteOnly
                            ? ' selected' : ''}>只看收藏</option>
                    </select></label>
                    <label>排序<select data-lab="template-sort">
                        <option value="created"${this.templateSort === 'created'
                            ? ' selected' : ''}>最近创建</option>
                        <option value="name"${this.templateSort === 'name'
                            ? ' selected' : ''}>名称</option>
                        <option value="favorite"${this.templateSort === 'favorite'
                            ? ' selected' : ''}>收藏优先</option>
                    </select></label>
                </div>
                <div id="lab-template-list"></div>
                <div id="lab-template-preview"></div>
            </section>
            <div id="lab-apply-out"></div>
        </div>

        <div data-lab-panel="queue" style="display:none">
            <section class="desk-suite-card">
                <h3>研究任务队列 <span class="desk-muted">统一排队 / 内存预算 / 取消 / 重启恢复</span></h3>
                <div class="desk-suite-kv" id="lab-q-summary">
                    <span>点「刷新队列」查看任务状态</span>
                </div>
                <div class="desk-suite-form">
                    <label>最大并发<input data-lab="q-concurrency"
                        type="number" min="1" value="2"></label>
                    <label>内存预算 MB<input data-lab="q-memory"
                        type="number" step="64" value="2048"></label>
                    <label class="inline"><input type="checkbox"
                        data-lab="q-auto" checked> 自动刷新</label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="queue-refresh">刷新队列</button>
                    <button class="desk-tool" data-lab-run="queue-configure">应用资源设置</button>
                    <button class="desk-tool" data-lab-run="queue-clear">清理已完成</button>
                </div>
                <div class="desk-suite-hint" id="lab-q-status">
                    按数据规模估算内存并预留；重启后未完成任务标为 interrupted，可点「恢复」。
                </div>
            </section>
            <div id="lab-q-out"></div>
        </div>

        <div data-lab-panel="notebook" style="display:none">
            <section class="desk-suite-card">
                <h3>研究 Notebook <span class="desk-muted">cell 代码 / 输出 / run 绑定 / 抽取指标策略</span></h3>
                <div class="desk-suite-form">
                    <label>Notebook<select data-lab="nb-select">
                        <option value="">（新建或选择）</option>
                    </select></label>
                    <label>名称<input data-lab="nb-name" placeholder="notebook"></label>
                    <label>说明<input data-lab="nb-desc" placeholder="可选"></label>
                    <label>绑定 Run<input data-lab="nb-run-id"
                        placeholder="BT-... / RS-..."></label>
                    <label>绑定快照<input data-lab="nb-version-id"
                        placeholder="SNP-..."></label>
                    <label>数据（可空）<input data-lab="nb-data"
                        placeholder="CSV / LocalDatas 名；空=因子页首个合约"></label>
                    <label>抽取名称<input data-lab="nb-extract-name"
                        placeholder="NotebookItem"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-lab-run="nb-refresh">刷新列表</button>
                    <button class="desk-tool" data-lab-run="nb-new">新建</button>
                    <button class="desk-tool" data-lab-run="nb-open">打开选中</button>
                    <button class="desk-tool primary" data-lab-run="nb-save">保存 Notebook</button>
                    <button class="desk-tool" data-lab-run="nb-bind">绑定 Run / 快照</button>
                    <button class="desk-tool" data-lab-run="nb-cell-add">＋ 添加 Cell</button>
                    <button class="desk-tool danger" data-lab-run="nb-delete">删除</button>
                </div>
                <div class="desk-suite-hint" id="lab-nb-status">
                    Cell 在隔离子进程运行（超时终止）；可绑定 run 参数后用 params / run 读取。
                </div>
            </section>
            <div id="lab-nb-list"></div>
            <div id="lab-nb-cells"></div>
        </div>

        <div data-lab-panel="workflow" style="display:none">
            <section class="desk-suite-card">
                <h3>工作流 <span class="desk-muted">一条配置跑完：数据→特征→信号→组合→报告→台账</span></h3>
                <div class="desk-suite-form">
                    <label class="wide">配置（JSON；也可以填 YAML 文件路径）
                        <textarea data-lab="wf-config" rows="12">${
                            esc(this.workflowTemplate())}</textarea>
                    </label>
                    <label class="wide">输出 / 台账根目录（可空）
                        <input data-lab="wf-root" placeholder="默认 当前目录/strategy-lab">
                    </label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="workflow-run">运行工作流</button>
                    <button class="desk-tool" data-lab-run="workflow-sample">填入示例</button>
                </div>
                <div class="desk-suite-hint" id="lab-wf-run-status">
                    跑完会生成 signal.csv / result.json / 图表 + 一条台账记录。
                </div>
            </section>
            <div id="lab-wf-run-out"></div>
        </div>

        <div data-lab-panel="pipeline" style="display:none">
            <section class="desk-suite-card">
                <h3>阶段门槛 <span class="desk-muted">research → live</span></h3>
                <div class="desk-suite-form">
                    <label class="wide">台账 / 流水线目录
                        <input data-lab="pl-root" placeholder="默认 当前目录/strategy-lab">
                    </label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="pipeline">刷新状态</button>
                    <button class="desk-tool danger" data-lab-reset="all">重置全部</button>
                </div>
                <div class="desk-suite-hint" id="lab-pl-status">
                    前一步没过就不许进下一步（后端 Pipeline 把关）。
                </div>
            </section>
            <div id="lab-pl-out"></div>
        </div>

        <div data-lab-panel="wizard" style="display:none">
            <section class="desk-suite-card">
                <h3>一键发布 <span class="desk-muted">门槛不过不许进下一步</span></h3>
                <div class="desk-suite-form">
                    <label class="wide">台账 / 流水线目录
                        <input data-lab="wz-root" placeholder="默认 当前目录/strategy-lab">
                    </label>
                    <label>账户总资金<input data-lab="wz-capital" type="number"
                               placeholder="如 100000"></label>
                    <label>单笔风险<input data-lab="wz-risk" type="number"
                               step="0.005" value="0.01"></label>
                    <label>单日最大亏损<input data-lab="wz-daily" type="number"
                               step="0.005" value="0.02"></label>
                    <label>回撤警戒线<input data-lab="wz-warn" type="number"
                               step="0.01" placeholder="留空 = 回测回撤×1.5"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="wizard-status">刷新状态</button>
                    <button class="desk-tool" data-lab-run="wizard-risk">生成风险预算表</button>
                    <button class="desk-tool danger" data-lab-run="wizard-reset">重置流水线</button>
                </div>
                <div class="desk-suite-hint" id="lab-wz-status">
                    一键检查用的是台账里「该阶段最近一条记录」的指标；
                    没有记录先去回测 / walk-forward 写一条。
                </div>
            </section>
            <div id="lab-wz-out"></div>
        </div>

        <div data-lab-panel="ledger" style="display:none">
            <section class="desk-suite-card">
                <h3>实验台账 <span class="desk-muted">runs.jsonl</span></h3>
                <div class="desk-suite-form">
                    <label class="wide">台账目录
                        <input data-lab="lg-root" placeholder="默认 当前目录/strategy-lab">
                    </label>
                    <label>阶段<select data-lab="lg-stage">
                        <option value="">全部</option>
                        <option value="backtest">backtest</option>
                        <option value="robustness">robustness</option>
                        <option value="papertrade">papertrade</option>
                        <option value="live">live</option>
                    </select></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="ledger">刷新</button>
                    <button class="desk-tool" data-lab-run="ledger-manifest">重建数据清单</button>
                </div>
                <div class="desk-suite-hint" id="lab-lg-status"></div>
            </section>
            <div id="lab-lg-out"></div>
        </div>`;
    }

    // ------------------------------------------------------------ 小工具
    private loadPrefs(): void {
        try {
            const raw = window.localStorage.getItem('minibt.lab.prefs.v1');
            if (!raw) return;
            const parsed = JSON.parse(raw);
            this.prefs = {
                contracts: (parsed.contracts || {}) as Record<string, any>,
                factors: (parsed.factors || {}) as Record<string, any>,
            };
        } catch {
            this.prefs = { contracts: {}, factors: {} };
        }
    }

    private savePrefs(): void {
        try {
            window.localStorage.setItem('minibt.lab.prefs.v1',
                JSON.stringify(this.prefs));
        } catch {
            // localStorage 不可用时静默降级 ✓
        }
    }

    private loadSessionView(): void {
        try {
            const raw = window.localStorage.getItem(
                'minibt.lab.session_view');
            if (!raw) return;
            const data = JSON.parse(raw);
            if (Number.isFinite(Number(data.months))) {
                this.sessionMonths = Number(data.months);
            }
            this.sessionFrom = String(data.from || '');
            this.sessionTo = String(data.to || '');
            this.sessionMonthFocus = String(data.focus || '');
        } catch { /* ignore */ }
    }

    private saveSessionView(): void {
        try {
            window.localStorage.setItem('minibt.lab.session_view',
                JSON.stringify({
                    months: this.sessionMonths,
                    from: this.sessionFrom,
                    to: this.sessionTo,
                    focus: this.sessionMonthFocus,
                }));
        } catch { /* ignore */ }
    }

    private loadSessionPresets(): void {
        try {
            const raw = window.localStorage.getItem(
                'minibt.lab.session_presets');
            const data = raw ? JSON.parse(raw) : [];
            this.sessionPresets = Array.isArray(data) ? data : [];
            this.sessionDefaultPreset = window.localStorage.getItem(
                'minibt.lab.session_default') || '';
        } catch {
            this.sessionPresets = [];
            this.sessionDefaultPreset = '';
        }
    }

    private saveSessionPresets(): void {
        try {
            window.localStorage.setItem('minibt.lab.session_presets',
                JSON.stringify(this.sessionPresets));
        } catch { /* ignore */ }
    }

    private contractKey(contract: LabContract): string {
        return String(contract.path || contract.name || '');
    }

    private factorKey(factor: FactorSelection): string {
        return `${factor.key}|${factor.line || ''}`;
    }

    private persistFactor(factor: FactorSelection): void {
        if (!Object.keys(factor.params || {}).length) return;
        this.prefs.factors[this.factorKey(factor)] = {
            params: { ...factor.params },
            optimizeRows: factor.optimizeRows || [],
        };
        this.savePrefs();
    }

    private applyFactorPrefs(factor: FactorSelection): void {
        const saved = this.prefs.factors[this.factorKey(factor)];
        if (!saved) return;
        if (saved.params && typeof saved.params === 'object') {
            factor.params = { ...factor.params, ...saved.params };
        }
        if (Array.isArray(saved.optimizeRows)) {
            factor.optimizeRows = saved.optimizeRows as OptimizeParamRow[];
        }
    }

    private input(name: string): HTMLInputElement | HTMLSelectElement | null {
        return this.element.querySelector(`[data-lab="${name}"]`) as
            HTMLInputElement | HTMLSelectElement | null;
    }

    private value(name: string): string {
        return String(this.input(name)?.value ?? '').trim();
    }

    private checked(name: string): boolean {
        return Boolean((this.input(name) as HTMLInputElement | null)?.checked);
    }

    private number(name: string, fallback = 0): number {
        const value = Number(this.value(name));
        return Number.isFinite(value) && value !== 0 ? value : fallback;
    }

    private setStatus(id: string, text: string): void {
        const box = this.element.querySelector(`#${id}`);
        if (box) box.textContent = text;
    }

    /** 从实验记录推断可打开的合约（优先 data[].name / instrument）✓ */
    private runSymbol(row: Record<string, any>): string {
        const data = Array.isArray(row?.data) ? row.data : [];
        for (const item of data) {
            if (item && typeof item === 'object') {
                const value = item.instrument || item.name || item.symbol;
                if (value) return String(value);
            } else if (item) {
                return String(item);
            }
        }
        const params = (row?.params || {}) as Record<string, any>;
        for (const key of ['instrument', 'symbol', 'contract']) {
            if (params[key]) return String(params[key]);
        }
        return '';
    }

    /** 行内「叠到图表」→ 由 app 打开匹配合约并发送 research_layer ✓ */
    private overlayResearch(payload: {
        runId?: string; snapshotId?: string; symbol?: string;
        name?: string; cell?: number;
    }): void {
        if (this.options.onResearchLayer) {
            this.options.onResearchLayer(payload);
        } else {
            this.options.onCommand('research_layer', {
                action: 'apply',
                ...(payload.snapshotId
                    ? { snapshot_id: payload.snapshotId } : {}),
                ...(payload.runId ? { run_id: payload.runId } : {}),
                ...(payload.symbol ? { symbol: payload.symbol } : {}),
                cell: Number(payload.cell || 0) || 0,
            });
        }
        this.setStatus('lab-exp-status', '正在叠到图表…');
    }

    /** research_layer 后端推送的描述（当前图表已叠加图层）✓ */
    applyResearchLayers(patch: Record<string, any>): void {
        this.data.researchLayers = {
            symbol: String(patch.symbol || ''),
            local: !!patch.local,
            page: String(patch.page || ''),
            cell: Number(patch.cell || 0) || 0,
            items: Array.isArray(patch.items) ? patch.items : [],
        };
        this.renderResearchLayers();
    }

    private renderResearchLayers(): void {
        const hosts = Array.from(this.element.querySelectorAll<HTMLElement>(
            '[data-lab="research-layers"]'));
        if (!hosts.length) return;
        const state = (this.data.researchLayers || {}) as Record<string, any>;
        const items = (state.items || []) as Array<Record<string, any>>;
        const symbol = String(state.symbol || '');
        const cell = Number(state.cell || 0) || 0;
        const local = Boolean(state.local);
        const page = String(state.page || '');
        const rows = items.map((item) => {
            const snapshotId = String(item.snapshotId || item.snapshot_id || '');
            const visible = item.visible !== false;
            const reason = String(item.reason || '');
            const instrument = String(item.instrument || '');
            const actions = [
                `<button class="desk-suite-link"
                    data-lab-run="layer-remove"
                    data-layer-snapshot="${esc(snapshotId)}"
                    data-layer-symbol="${esc(symbol)}"
                    data-layer-cell="${cell}"
                    data-layer-local="${local ? '1' : ''}"
                    data-layer-page="${esc(page)}">移除</button>`,
                reason && instrument ? `<button class="desk-suite-link"
                    data-lab-run="layer-retry"
                    data-layer-snapshot="${esc(snapshotId)}"
                    data-layer-instrument="${esc(instrument)}">打开匹配合约后重试</button>` : '',
            ].filter(Boolean).join(' ');
            return [
                esc(item.name || snapshotId),
                esc(instrument || '—'),
                `<span class="desk-suite-state ${
                    visible ? 'good' : 'muted'}">${
                    visible ? '已显示' : '已隐藏'}</span>`,
                esc(reason || '—'),
                actions,
            ];
        });
        const title = symbol ? symbol : '当前图表';
        const html = `<section class="desk-suite-card">
            <h3>已叠加研究图层 <span class="desk-muted">${
                esc(title)} · ${items.length} 层</span></h3>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-lab-run="layer-refresh">刷新图层</button>
            </div>
            ${table(['快照', '合约', '状态', '提示', '操作'], rows,
                '当前图表还没有研究图层；在实验记录 / 快照 / 回测结果里点「叠到图表」')}
        </section>`;
        for (const host of hosts) host.innerHTML = html;
    }

    private select(tab: LabTab): void {
        this.tab = LAB_TABS.some((item) => item.id === tab) ? tab : 'overfit';
        this.element.querySelectorAll<HTMLElement>('[data-lab-tab]')
            .forEach((button) => {
                button.classList.toggle('on',
                    button.dataset.labTab === this.tab);
            });
        this.element.querySelectorAll<HTMLElement>('[data-lab-panel]')
            .forEach((panel) => {
                panel.style.display = panel.dataset.labPanel === this.tab
                    ? '' : 'none';
            });
        // 切到「流水线 / 台账」时自动拉一次（用户不用先点刷新 ✓）
        const pagePolicy = this.gpgShortcutPolicies[this.tab];
        if (pagePolicy) this.gpgShortcutPolicy = pagePolicy;
        const policySelect = this.element.querySelector<HTMLSelectElement>(
            '[data-lab="gpg-shortcut-policy"]');
        if (policySelect) policySelect.value = this.gpgShortcutPolicy;
        const savedShortcut = this.gpgShortcutTabs[this.tab];
        if (typeof savedShortcut === 'boolean') {
            this.gpgShortcutOpen = savedShortcut;
        }
        const hint = this.element.querySelector<HTMLDetailsElement>(
            '[data-gpg-shortcut-hint]');
        if (hint) hint.open = this.gpgShortcutOpen;
        if (this.tab === 'experiments') this.loadExperiments();
        if (this.tab === 'allocation') {
            if (!this.data.ledger) {
                this.options.onCommand('lab_ledger', { action: 'list' });
            }
            this.renderAllocation();
        }
        if (this.tab === 'signal') this.renderSignalStudy();
        if (this.tab === 'notebook') {
            this.options.onCommand('lab_notebook', {action: 'list'});
            this.renderNotebook();
        }
        if (this.tab === 'queue') {
            this.renderQueue();
            this.loadQueue();
        } else {
            this.stopQueuePolling();
        }
        if (this.tab === 'portfolio' && !this.data.accounts) {
            this.options.onCommand('lab_accounts', {});
        }
        if (this.tab === 'portfolio' && !this.gpgKeys.length) {
            this.loadGpgKeys();
        }
    }

    /** 输入框内容 → 数据源：有路径分隔符 / 后缀当文件，否则当 LocalDatas 名 ✓ */
    private source(value: string): Record<string, string> {
        return /[\\/]/.test(value) || /\.(csv|txt|parquet|pq)$/i.test(value)
            ? { path: value } : { name: value };
    }

    /** `lab_columns` 结果 → 下拉框 / 复选框（因子页用 ✓） */
    private fillColumnSelects(): void {
        const info = (this.data.columns || {}) as Record<string, any>;
        const numeric = (info.numeric || []) as string[];
        const all = (info.columns || []) as string[];
        const fill = (name: string, blank: string, source: string[]): void => {
            const select = this.input(name) as HTMLSelectElement | null;
            if (!select) return;
            const previous = select.value;
            select.innerHTML = (blank
                ? `<option value="">${esc(blank)}</option>` : '')
                + source.map((item) =>
                    `<option value="${esc(item)}">${esc(item)}</option>`).join('');
            if (source.includes(previous)) select.value = previous;
        };
        fill('fa-price', '（不用价格）', numeric);
        fill('fa-returncol', '（用价格列算）', all);

        const price = this.input('fa-price') as HTMLSelectElement | null;
        if (price && !price.value) {
            price.value = numeric.find((item) => /close/i.test(item))
                || numeric[0] || '';
        }
        const corrHint = this.element.querySelector('#lab-fc-hint');
        if (corrHint) {
            corrHint.textContent = `参与：价格列 ${
                price?.value || 'close'} + 上方已选因子（因子值）`;
        }
    }

    /** CSV 路径 → `{data: {path}, column}`（后端 `series_of` 认这个形状 ✓） */
    private columnSpec(path: string, column: string): Record<string, unknown> {
        const spec: Record<string, unknown> = { data: this.source(path) };
        if (column) spec.column = column;
        return spec;
    }

    // ------------------------------------------------------------ 因子指标
    /** 目录参数表 → 默认值 / 参数元信息 ✓ */
    private factorMeta(params: unknown): {
        values: Record<string, unknown>;
        meta: FactorSelection['paramMeta'];
    } {
        const values: Record<string, unknown> = {};
        const meta: FactorSelection['paramMeta'] = {};
        const rows = Array.isArray(params)
            ? params as Array<Record<string, any>> : [];
        for (const row of rows) {
            const name = String(row.name || '');
            if (!name) continue;
            values[name] = row.default;
            meta[name] = { type: row.type, min: row.min, max: row.max,
                           step: row.step };
        }
        return { values, meta };
    }

    private requestFactorCatalog(): void {
        this.setStatus('lab-fa-status', '读取 minibt 指标目录…');
        this.options.onCommand('lab_indicator_catalog', {});
    }

    /** 指标选择器底部的待添加列表 / 确认按钮 ✓ */
    private factorPickerExtra(): HTMLDivElement {
        const extra = document.createElement('div');
        extra.className = 'lab-factor-picker-extra';
        extra.innerHTML = `<div class="lab-factor-picker-head">待添加因子
                <span class="desk-muted" data-factor-pending-count>0</span></div>
            <div class="lab-factor-picker-list" data-factor-pending-list>
                <span class="muted">点指标加入；IndFrame 再选 Line</span></div>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-factor-pending-cancel>取消</button>
                <button class="desk-tool primary"
                        data-factor-pending-confirm>确定</button>
            </div>`;
        extra.querySelector('[data-factor-pending-list]')?.addEventListener(
            'click', (event) => {
                const button = (event.target as HTMLElement)
                    .closest<HTMLElement>('[data-factor-pending-remove]');
                if (!button) return;
                this.removePendingFactor(
                    Number(button.dataset.factorPendingRemove));
            });
        extra.querySelector('[data-factor-pending-cancel]')?.addEventListener(
            'click', () => this.factorPicker?.close());
        extra.querySelector('[data-factor-pending-confirm]')?.addEventListener(
            'click', () => this.confirmPendingFactors());
        return extra;
    }

    private renderPendingFactors(): void {
        if (!this.factorPicker) return;
        const count = this.factorPicker.element
            ?.querySelector('[data-factor-pending-count]');
        if (count) count.textContent = String(this.pendingFactors.length);
        const list = this.factorPicker.element
            ?.querySelector('[data-factor-pending-list]');
        if (!list) return;
        list.innerHTML = this.pendingFactors.length
            ? this.pendingFactors.map((factor, index) => {
                const name = factor.label + (factor.line
                    && !factor.label.toLowerCase().includes(
                        factor.line.toLowerCase())
                    ? ` · ${factor.line}` : '');
                return `<div class="lab-factor-pending">
                    <span class="lab-contract-name">${esc(name)}</span>
                    <button class="desk-suite-link danger" title="删除"
                            data-factor-pending-remove="${index}">✕</button>
                </div>`;
            }).join('')
            : '<span class="muted">点指标加入；IndFrame 再选 Line</span>';
    }

    private removePendingFactor(index: number): void {
        if (!Number.isInteger(index) || index < 0
            || index >= this.pendingFactors.length) return;
        this.pendingFactors.splice(index, 1);
        this.renderPendingFactors();
        this.setStatus('lab-fa-status',
            `待添加 ${this.pendingFactors.length} 个因子`);
    }

    /** 选择器底部「确定」：把暂存列表一次性加到评估页 ✓ */
    private confirmPendingFactors(): void {
        if (!this.pendingFactors.length) {
            this.setStatus('lab-fa-status', '待添加列表为空');
            return;
        }
        const count = this.pendingFactors.length;
        for (const factor of this.pendingFactors) {
            this.factors.push({
                ...factor,
                params: { ...factor.params },
                paramMeta: { ...factor.paramMeta },
            });
        }
        this.pendingFactors = [];
        this.renderFactorSelection();
        this.renderPendingFactors();
        this.factorPicker?.close();
        this.setStatus('lab-fa-status',
            `已批量添加 ${count} 个因子（当前 ${this.factors.length} 个）`);
    }

    private ensureFactorPicker(): IndicatorPicker {
        if (!this.factorPicker) {
            bindPickerBackend((cmd, payload) =>
                this.options.onCommand(cmd, payload));
            this.factorPicker = new IndicatorPicker({
                theme: themeMode(this.theme),
                title: '选择因子指标（minibt 内置）',
                multi: true,
                extra: this.factorPickerExtra(),
            });
            bindPickerState(this.factorPicker);
            // 关闭选择器（取消 / ✕）→ 清空暂存，不污染主列表 ✓
            const previousClose = this.factorPicker.onCloseCallback;
            this.factorPicker.onCloseCallback = (state: unknown) => {
                previousClose?.(state);
                this.pendingFactors = [];
                this.renderPendingFactors();
            };
            this.factorPicker.onPickCallback = (item: unknown) => {
                this.pickFactor(item as unknown as Record<string, any>);
            };
            this.factorPicker.onFavoriteCallback = () => { /* 因子页不收藏 */ };
            this.factorPicker.onReloadCallback = () => this.requestFactorCatalog();
        }
        return this.factorPicker;
    }

    /** 「＋ 添加因子指标」→ 与图表页同一个「指标和策略」选择器 ✓ */
    private openFactorPicker(): void {
        if (!this.contracts.length) {
            window.alert(p7T('先点「＋ 添加合约」选数据，再添加因子指标'));
            return;
        }
        // ★ 选择器已拆到懒加载包：首次点开先等 chunk 就绪（之后 element
        //   querySelector / 暂存区渲染才拿得到真实 DOM ✓）
        if (!chartDialogsLoaded()) {
            void ensureChartDialogs().then(() => this.openFactorPicker())
                .catch(() => this.options.onToast?.(
                    'error', '指标选择器加载失败，请检查网络后重试'));
            return;
        }
        const picker = this.ensureFactorPicker();
        if (!this.factorCatalogLoaded) {
            this.factorPickerPending = true;
            this.requestFactorCatalog();
            return;
        }
        this.renderPendingFactors();
        picker.open('all');
    }

    private applyFactorCatalog(result: Record<string, any>): void {
        this.factorGroups = (result.groups || []) as unknown[];
        this.factorItems = (result.items || []) as unknown[];
        this.factorCatalogLoaded = true;
        if (this.factorPicker) {
            this.factorPicker.setGroups(this.factorGroups as never);
            this.factorPicker.setItems(this.factorItems as never);
            this.factorPicker.setInfo(Number(result.total) || 0,
                                      String(result.error || ''));
            this.factorPicker.setFavorites((result.favorites || []) as never);
        }
        if (this.factorPickerPending) {
            this.factorPickerPending = false;
            this.factorPicker?.open('all');
        }
        const total = Number(result.total) || 0;
        this.setStatus('lab-fa-status', result.error
            ? `指标目录加载失败：${result.error}`
            : `指标目录就绪：${total} 个内置指标`);
    }

    /** 选了一个指标 → 先算一次，区分 IndSeries / IndFrame ✓ */
    private pickFactor(item: Record<string, any>): void {
        const contract = this.contracts[0];
        if (!contract) {
            window.alert(p7T('先点「＋ 添加合约」选数据'));
            return;
        }
        const { values } = this.factorMeta(item.params);
        this.pendingFactor = { ...item, params: values };
        this.setStatus('lab-fa-status',
            `计算指标 ${String(item.label || item.key)}…`);
        this.options.onCommand('lab_indicator_probe', {
            data: this.contractSource(contract),
            key: String(item.key || ''),
            params: values,
        });
    }

    /** IndSeries → 直接加；IndFrame → 先选 Line（可多选） ✓ */
    private applyFactorProbe(result: Record<string, any>): void {
        const item = this.pendingFactor || {};
        const lines = (result.lines || []) as Array<Record<string, any>>;
        const merged = {
            ...item,
            key: result.key,
            label: result.label || item.label || result.key,
            params: (result.params || item.params || {}) as
                Record<string, unknown>,
            param_meta: result.param_meta || item.params || [],
            kind: result.kind,
        };
        if (result.kind === 'series') {
            this.addFactor(merged, lines[0]?.name, 'pending');
            this.pendingFactor = null;
            return;
        }
        if (!lines.length) {
            this.setStatus('lab-fa-status', '这个指标没有可用的数值 Line');
            this.pendingFactor = null;
            return;
        }
        this.chooseFactorLines(merged, lines);
        this.pendingFactor = null;
    }

    private chooseFactorLines(item: Record<string, any>,
                              lines: Array<Record<string, any>>): void {
        const mask = document.createElement('div');
        mask.className = 'lab-factor-dialog-mask';
        const rows = lines.map((line, index) => `<label class="inline">
            <input type="checkbox" data-lab-line="${esc(String(line.name))}"
                   ${index === 0 ? 'checked' : ''}>
            <span>${esc(String(line.label || line.name))}</span>
        </label>`).join('');
        mask.innerHTML = `<div class="lab-factor-dialog">
            <h3>选择 Line <span class="desk-muted">${
                esc(String(item.label || item.key))}</span></h3>
            <div class="desk-suite-hint">选 1 条 = 单因子；选多条 = 多因子（
                每条单独评估，并给相关性矩阵）。</div>
            <div class="lab-checks">${rows}</div>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-lab-dialog="cancel">取消</button>
                <button class="desk-tool primary" data-lab-dialog="ok">加入因子</button>
            </div>
        </div>`;
        const close = (): void => mask.remove();
        mask.addEventListener('click', (event) => {
            if (event.target === mask) close();
        });
        mask.querySelector('[data-lab-dialog="cancel"]')
            ?.addEventListener('click', close);
        mask.querySelector('[data-lab-dialog="ok"]')
            ?.addEventListener('click', () => {
                const chosen = Array.from(mask.querySelectorAll<HTMLInputElement>(
                    'input[data-lab-line]'))
                    .filter((box) => box.checked)
                    .map((box) => String(box.dataset.labLine || ''))
                    .filter(Boolean);
                if (!chosen.length) {
                    window.alert(p7T('至少选一条 Line'));
                    return;
                }
                for (const line of chosen) {
                    this.addFactor(item, line, 'pending');
                }
                close();
            });
        document.body.appendChild(mask);
    }

    private addFactor(item: Record<string, any>, line?: string,
                      target: 'page' | 'pending' = 'page'): void {
        const key = String(item.key || '');
        if (!key) return;
        // 允许同一指标多组参数（例如 RSI(7) + RSI(14) → 多因子）✓
        const { values, meta } = this.factorMeta(
            item.param_meta || item.params || []);
        const factor: FactorSelection = {
            key,
            label: String(item.label || key),
            line: line || undefined,
            params: { ...values, ...(item.params || {}) },
            defaultParams: { ...values },
            paramMeta: meta,
            kind: item.kind === 'frame' ? 'frame' : 'series',
        };
        this.applyFactorPrefs(factor);
        if (target === 'pending') {
            this.pendingFactors.push(factor);
            this.renderPendingFactors();
            this.setStatus('lab-fa-status',
                `已加入待添加：${this.pendingFactors.length} 个（点「确定」提交）`);
            return;
        }
        this.factors.push(factor);
        this.renderFactorSelection();
        this.setStatus('lab-fa-status',
            `已选 ${this.factors.length} 个因子（${
                this.factors.length === 1 ? '单因子' : '多因子'}）`);
    }

    private addExpressionFactor(): void {
        const expression = window.prompt(
            p7T('因子表达式（可用 $close / Ref / Mean / CSRank …）'),
            'Ref($close, 20) / $close - 1');
        if (!expression || !expression.trim()) return;
        const text = expression.trim();
        const name = window.prompt(p7T('因子名称（留空用表达式）'), '') || text;
        this.factors.push({
            key: `expr:${text}`,
            label: name,
            kind: 'expression',
            expression: text,
            params: {},
            paramMeta: {},
        });
        this.renderFactorSelection();
        this.setStatus('lab-fa-status', `已添加表达式因子：${name}`);
    }

    private removeFactor(index: number): void {
        if (index < 0 || index >= this.factors.length) return;
        this.factors.splice(index, 1);
        this.renderFactorSelection();
        this.setStatus('lab-fa-status', this.factors.length
            ? `已选 ${this.factors.length} 个因子`
            : '因子列表已清空');
    }

    private openFactorParams(index: number, anchor: HTMLElement): void {
        const factor = this.factors[index];
        if (!factor) return;
        if (factor.kind === 'expression') {
            this.setStatus('lab-fa-status', '表达式因子请删除后重新编辑表达式');
            return;
        }
        openIndicatorParamsLazy(
            anchor,
            factor.label,
            { ...factor.params },
            {
                onApply: (params) => {
                    factor.params = params;
                    factor.optimizeRows = undefined;
                    this.persistFactor(factor);
                    this.renderFactorSelection();
                    this.setStatus('lab-fa-status',
                        `${factor.label} 参数已更新（重新评估生效）`);
                },
            },
            themeMode(this.theme),
            factor.paramMeta,
            factor.defaultParams || {},
        );
    }

    /** 选中列表 + 图表因子下拉（单/多因子的唯一真相 ✓） */
    private renderFactorSelection(): void {
        const box = this.element.querySelector('[data-lab="fa-factors"]');
        if (!box) return;
        if (!this.factors.length) {
            box.innerHTML = '<span class="muted">还没有因子 —— 点「＋ 添加因子指标」</span>';
        } else {
            box.innerHTML = this.factors.map((factor, index) => {
                const name = factor.label + (factor.line
                    && !factor.label.toLowerCase().includes(
                        factor.line.toLowerCase())
                    ? ` · ${factor.line}` : '');
                const params = factor.kind === 'expression'
                    ? String(factor.expression || '')
                    : Object.entries(factor.params || {})
                        .map(([key, value]) => `${key}=${String(value)}`)
                        .join(', ');
                const optimized = (factor.optimizeRows || [])
                    .filter((row) => row.enabled).length;
                return `<div class="lab-factor-chip"
                             data-factor-index="${index}">
                    <span class="lab-factor-name">${esc(name)}</span>
                    <span class="lab-factor-params">${esc(params || '—')}${
                        optimized ? ` · 优化 ${optimized}` : ''}</span>
                    <button class="desk-suite-link" title="该因子的参数优化设置"
                            data-lab-run="factor-optimize">◎</button>
                    <button class="desk-suite-link" title="指标参数"
                            data-lab-run="factor-settings">⚙</button>
                    <button class="desk-suite-link danger" title="删除因子"
                            data-lab-run="factor-remove">✕</button>
                </div>`;
            }).join('');
        }
        const hint = this.element.querySelector('#lab-fa-kind');
        if (hint) {
            hint.textContent = this.factors.length === 0
                ? '点「添加因子指标」→ 选 minibt 内置指标；IndSeries 直接做因子，IndFrame 选 Line'
                : `${this.factors.length} 个因子 · ${
                    this.factors.length === 1 ? '单因子' : '多因子'}`;
        }
        const corrHint = this.element.querySelector('#lab-fc-hint');
        if (corrHint) {
            corrHint.textContent = `参与：价格列 ${
                this.value('fa-price') || 'close'} + ${this.factors.length} 个因子`;
        }
        this.fillChartFactorSelect();
        this.syncPortfolioInputs();
        this.renderContext();
    }

    private fillChartFactorSelect(): void {
        const select = this.input('fa-chart-factor') as HTMLSelectElement | null;
        if (!select) return;
        const previous = select.value;
        select.innerHTML = '<option value="">（用上面的表达式）</option>'
            + this.factors.map((factor, index) => {
                const name = factor.label + (factor.line
                    ? ` · ${factor.line}` : '');
                return `<option value="${index}">${esc(name)}</option>`;
            }).join('');
        if (previous && Number(previous) < this.factors.length) {
            select.value = previous;
        } else if (this.factors.length) {
            select.value = '0';
        }
    }

    // ------------------------------------------------------------ 多合约（商品搜索）
    private applyLocalData(result: Record<string, any>): void {
        this.contractItems = (result.items || []) as Array<Record<string, any>>;
        this.contractTdx = (result.tdx || {}) as Record<string, any>;
        this.contractLoaded = true;
        this.populateContractPicker();
        this.renderContractSelection();
        if (this.contractPendingOpen) {
            this.contractPendingOpen = false;
            this.contractPicker?.open('');
        }
        this.setStatus('lab-charts-status',
            `本地数据就绪：${this.contractItems.length} 个 CSV`);
    }

    /** 复用本地图表的 `SymbolSearch`：本地 CSV / 搜索 / 市场 chips ✓ */
    private openContractPicker(): void {
        if (!chartDialogsLoaded()) {
            void ensureChartDialogs().then(() => this.openContractPicker())
                .catch(() => this.options.onToast?.(
                    'error', '合约选择器加载失败，请检查网络后重试'));
            return;
        }
        if (!this.contractPicker) {
            this.contractPicker = new SymbolSearch({
                placeholder: '搜索本地 CSV / 通达信代码…',
                remote: true,
                multi: true,
                extra: this.contractExtra(),
                theme: themeMode(this.theme),
            });
            this.contractPicker.onPickCallback = (item: any) =>
                this.pickContract(item);
            this.contractPicker.onMarketCallback = (market: string) => {
                this.contractFilter = market || '';
                this.populateContractPicker();
                // 切到通达信周期后才请求（打开时由 remote query 触发，避免重复）
                if (this._tdxMode()) this.requestTdx(0);
            };
            this.contractPicker.onQueryCallback = (text: string) => {
                this.queryContracts(text);
            };
            this.contractPicker.onMoreCallback = () => {
                if (this._tdxMode() && this.contractTdxHasMore) {
                    this.requestTdx(this.contractTdxLoaded);
                }
            };
        }
        this.contractPicker.setTheme(
            themeMode(this.theme));
        if (!this.contractLoaded) {
            this.contractPendingOpen = true;
            this.setStatus('lab-charts-status', '读取本地数据列表…');
            this.options.onCommand('lab_local_data', {});
            return;
        }
        this.populateContractPicker();
        this.renderContractSelection();
        this.contractPicker.open('');
    }

    private contractExtra(): HTMLDivElement {
        const extra = document.createElement('div');
        extra.className = 'lab-contract-picker-extra';
        extra.innerHTML = `<div class="lab-contract-picker-head">已选合约
                <span class="desk-muted" data-contract-count>0</span></div>
            <div class="lab-contract-picker-list" data-contract-picker-list>
                <span class="muted">点上面的合约加入列表</span></div>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-contract-cancel>取消</button>
                <button class="desk-tool primary" data-contract-confirm>确定</button>
            </div>`;
        const list = extra.querySelector('[data-contract-picker-list]');
        list?.addEventListener('click', (event) => {
            const button = (event.target as HTMLElement)
                .closest<HTMLElement>('[data-contract-remove]');
            if (!button) return;
            this.removeContract(Number(button.dataset.contractRemove));
        });
        extra.querySelector('[data-contract-cancel]')?.addEventListener(
            'click', () => this.contractPicker?.close());
        extra.querySelector('[data-contract-confirm]')?.addEventListener(
            'click', () => this.confirmContracts());
        return extra;
    }

    private contractSearchItems(text = ''): SearchItem[] {
        const needle = text.trim().toLowerCase();
        return this.contractItems
            .filter((row) => !this.contractFilter
                || String(row.source || '') === this.contractFilter)
            .filter((row) => !needle
                || String(row.name || row.key || '').toLowerCase()
                    .includes(needle)
                || String(row.source || '').toLowerCase().includes(needle))
            .map((row) => {
                const name = String(row.name || row.key || '');
                return {
                    symbol: name,
                    name: [String(row.source || ''),
                           Number(row.rows) ? `${Number(row.rows)} 根` : '']
                        .filter(Boolean).join(' · '),
                    exchange: String(row.source || ''),
                    type: 'CSV',
                    type_label: 'CSV',
                    market: String(row.source || ''),
                };
            });
    }

    private populateContractPicker(): void {
        if (!this.contractPicker) return;
        const sources = Array.from(new Set(this.contractItems
            .map((row) => String(row.source || '')).filter(Boolean)));
        const periods = ((this.contractTdx.periods || []) as
            Array<Record<string, any>>);
        const markets = [
            { key: '', label: '本地 CSV' },
            ...sources.map((source) => ({ key: source, label: source })),
            ...periods.map((item) => ({
                key: `tdx-${String(item.key || '')}`,
                label: `通达信${String(item.label || item.key || '')}${
                    Number(item.count) ? `（${Number(item.count)}）` : ''}`,
            })),
        ];
        this.contractPicker.setMarkets(markets, this.contractFilter);
        if (this._tdxMode()) {
            this.contractPicker.setItems([]);
            this.contractPicker.setHint('选择通达信周期后加载代码…');
            return;
        }
        const text = (this.contractPicker as unknown as {
            input?: HTMLInputElement }).input?.value || '';
        this.contractPicker.setItems(this.contractSearchItems(text));
        this.contractPicker.setHint(
            `共 ${this.contractSearchItems(text).length} 个本地 CSV · `
            + '点合约加入列表 · 搜索 / 市场筛选');
    }

    private _tdxMode(): boolean {
        return this.contractFilter.startsWith('tdx-');
    }

    private queryContracts(text: string): void {
        this.contractTdxText = text;
        if (this._tdxMode()) {
            this.requestTdx(0);
            return;
        }
        this.contractPicker?.setItems(this.contractSearchItems(text));
        this.contractPicker?.setHint(
            `共 ${this.contractSearchItems(text).length} 个本地 CSV · `
            + '点合约加入列表 · 搜索 / 市场筛选');
    }

    private requestTdx(offset: number): void {
        const period = this.contractFilter.slice(4);
        if (!period) return;
        if (offset <= 0) {
            this.contractTdxRows = [];
            this.contractTdxLoaded = 0;
            this.contractTdxHasMore = false;
            this.contractPicker?.setItems([]);
        }
        this.setStatus('lab-charts-status',
            `读取通达信${period}数据…（${offset ? '更多' : '第一页'}）`);
        this.options.onCommand('lab_local_tdx', {
            period,
            text: this.contractTdxText,
            offset,
            limit: 50,
        });
    }

    private applyLocalTdx(result: Record<string, any>): void {
        const period = String(result.period || '');
        if (this.contractFilter !== `tdx-${period}`) return;
        const rows = (result.items || []) as Array<Record<string, any>>;
        const offset = Number(result.offset || 0);
        this.contractTdxRows = offset <= 0
            ? rows.slice() : this.contractTdxRows.concat(rows);
        this.contractTdxLoaded = offset + rows.length;
        this.contractTdxHasMore = Boolean(result.has_more);
        const items = rows.map((row) => ({
            symbol: String(row.key || row.symbol || ''),
            name: String(row.label || row.name || ''),
            exchange: String(row.market || ''),
            type: 'TDX',
            type_label: '通达信',
            market: String(row.period || period),
        }));
        if (offset <= 0) this.contractPicker?.setItems(items as never);
        else this.contractPicker?.appendItems(items as never);
        this.contractPicker?.setHint(
            `通达信${period}：已加载 ${this.contractTdxLoaded} / ${
                Number(result.total || 0)} 个 · 点合约加入列表`);
    }

    private pickContract(item: SearchItem): void {
        const local = this.contractItems.find((entry) =>
            String(entry.name || entry.key || '') === item.symbol);
        const tdx = this.contractTdxRows.find((entry) =>
            String(entry.key || entry.symbol || '') === item.symbol);
        const row = local || tdx;
        if (!row) return;
        const period = String(row.period || this.contractFilter.slice(4));
        const base = String(row.key || row.name || row.symbol || '');
        // 同合约不同周期必须是不同 instrument ✓
        const name = local ? String(row.name || row.key || '')
            : (base.endsWith(`@${period}`) ? base : `${base}@${period}`);
        if (!name || this.contracts.some((contract) => contract.name === name)) {
            this.setStatus('lab-charts-status', `已在列表：${name}`);
            return;
        }
        this.contracts.push({
            name,
            label: local ? String(row.name || row.key || '')
                : String(row.label || row.name || base),
            path: String(row.path || ''),
            source: local ? String(row.source || '') : '通达信',
            rows: Number(row.rows) || 0,
            margin_rate: 0.05,
            fixed_commission: 0,
            percent_commission: 0,
            tick_commission: 0,
        });
        const added = this.contracts[this.contracts.length - 1];
        const saved = this.prefs.contracts[this.contractKey(added)];
        if (saved && typeof saved === 'object') {
            Object.assign(added, saved);
        }
        this.renderContractSelection();
        this.setStatus('lab-charts-status',
            `已选 ${this.contracts.length} 个合约（点「确定」提交）`);
    }

    private removeContract(index: number): void {
        if (index < 0 || index >= this.contracts.length) return;
        this.contracts.splice(index, 1);
        this.renderContractSelection();
    }

    private clearContracts(): void {
        this.contracts = [];
        this.renderContractSelection();
        this.setStatus('lab-charts-status', '已清空多合约选择');
    }

    private confirmContracts(): void {
        this.contractPicker?.close();
        if (!this.contracts.length) {
            this.setStatus('lab-charts-status', '没有选择合约（将用上面的单文件）');
            return;
        }
        this.setStatus('lab-charts-status',
            `已选 ${this.contracts.length} 个合约，点「运行因子分析」开始`);
        // 用第一个合约读取价格 / 收益列（多合约面板仍用价格列）✓
        this.sendColumns();
    }

    private renderContractSelection(): void {
        const box = this.element.querySelector('[data-lab="fa-contracts"]');
        if (box) {
            box.innerHTML = this.contracts.length
                ? this.contracts.map((contract, index) => `
                    <div class="lab-contract-chip" data-contract-index="${index}">
                        <span class="lab-contract-name">${esc(
                            contract.label || contract.name)}</span>
                        <span class="lab-contract-meta">${esc(
                            contract.source || '')}${contract.rows
                            ? ` · ${contract.rows} 根` : ''}</span>
                        <button class="desk-suite-link" title="合约参数"
                                data-lab-run="contract-settings">⚙</button>
                        <button class="desk-suite-link danger" title="删除"
                                data-lab-run="contract-remove">✕</button>
                    </div>`).join('')
                : '<span class="muted">还没选合约 —— 点「＋ 添加合约」</span>';
        }
        const hint = this.element.querySelector(
            '[data-lab="fa-contract-hint"]');
        if (hint) {
            hint.textContent = this.contracts.length
                ? `已选 ${this.contracts.length} 个合约`
                : '未选择（留空用上面的数据）';
        }
        const signalHint = this.element.querySelector(
            '[data-lab="sg-contract-hint"]');
        if (signalHint) {
            signalHint.textContent = this.contracts.length
                ? `已选 ${this.contracts.length} 个合约`
                : '未选择（先到因子评估页添加合约）';
        }
        this.syncPortfolioInputs();
        this.renderContext();
        if (!this.contractPicker) return;
        const count = this.contractPicker.element
            ?.querySelector('[data-contract-count]');
        if (count) count.textContent = String(this.contracts.length);
        const list = this.contractPicker.element
            ?.querySelector('[data-contract-picker-list]');
        if (list) {
            list.innerHTML = this.contracts.length
                ? this.contracts.map((contract, index) => `
                    <div class="lab-contract-chip">
                        <span class="lab-contract-name">${esc(
                            contract.label || contract.name)}</span>
                        <span class="lab-contract-meta">${esc(
                            contract.source || '')}</span>
                        <button class="desk-suite-link danger" title="删除"
                                data-contract-remove="${index}">✕</button>
                    </div>`).join('')
                : '<span class="muted">点上面的合约加入列表</span>';
        }
    }

    private factorSpecs(): Array<Record<string, unknown>> {
        return this.factors.map((factor) => factor.kind === 'expression'
            ? {
                kind: 'expression',
                name: factor.label,
                expression: factor.expression || '',
            }
            : {
                kind: 'indicator',
                key: factor.key,
                label: factor.label,
                line: factor.line || null,
                params: factor.params,
            });
    }

    private onClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        const tab = target.closest<HTMLElement>('[data-lab-tab]');
        if (tab) {
            this.select(String(tab.dataset.labTab || 'overfit') as LabTab);
            return;
        }
        const scanCell = target.closest<HTMLElement>('[data-scan-cell]');
        if (scanCell) {
            this.openScanCell(scanCell);
            return;
        }
        const check = target.closest<HTMLElement>('[data-wz-check]');
        if (check) {
            const stage = String(check.dataset.wzCheck || '');
            this.setStatus('lab-wz-status', `检查 ${stage}…`);
            this.options.onCommand('lab_wizard', {
                action: 'advance', stage, root: this.value('wz-root'),
            });
            return;
        }
        const run = target.closest<HTMLElement>('[data-lab-run]');
        if (run) {
            const action = String(run.dataset.labRun || '');
            if (action === 'columns') this.sendColumns();
            else if (action === 'factor') this.sendFactor();
            else if (action === 'signal-study') this.sendSignalStudy();
            else if (action === 'signal-goto-factor') this.select('factor');
            else if (action === 'nb-refresh') {
                this.options.onCommand('lab_notebook', {action: 'list'});
                this.setStatus('lab-nb-status', '刷新 Notebook 列表…');
            }
            else if (action === 'nb-new') this.newNotebook();
            else if (action === 'nb-open') {
                const id = String(run.dataset.notebookId
                    || this.value('nb-select'));
                if (!id) {
                    window.alert(p7T('先选择一个 Notebook'));
                    return;
                }
                this.setStatus('lab-nb-status', '打开 Notebook…');
                this.options.onCommand('lab_notebook',
                    {action: 'get', id});
            }
            else if (action === 'nb-save') this.saveNotebook();
            else if (action === 'nb-delete') this.deleteNotebook();
            else if (action === 'nb-bind') this.bindNotebook();
            else if (action === 'nb-cell-add') this.addNotebookCell();
            else if (action === 'nb-cell-run') {
                this.runNotebookCell(String(run.dataset.cellId || ''));
            }
            else if (action === 'nb-cell-delete') {
                this.removeNotebookCell(
                    String(run.dataset.cellId || ''));
            }
            else if (action === 'nb-cell-extract') {
                this.extractNotebookCell(
                    String(run.dataset.cellId || ''),
                    String(run.dataset.kind || 'indicator'));
            }
            else if (action === 'queue-refresh') this.loadQueue();
            else if (action === 'queue-configure') this.configureQueue();
            else if (action === 'queue-clear') {
                this.setStatus('lab-q-status', '清理已完成任务…');
                this.options.onCommand('lab_job_queue', {action: 'clear'});
            }
            else if (action === 'queue-cancel') {
                const id = String(run.dataset.jobId || '');
                if (!id) return;
                this.setStatus('lab-q-status', `取消任务 ${id}…`);
                this.options.onCommand('lab_job_queue',
                    {action: 'cancel', id});
            }
            else if (action === 'queue-resume') {
                const id = String(run.dataset.jobId || '');
                if (!id) return;
                this.setStatus('lab-q-status', `恢复任务 ${id}…`);
                this.options.onCommand('lab_job_queue',
                    {action: 'resume', id});
            }
            else if (action === 'factor-add') this.openFactorPicker();
            else if (action === 'factor-clear') {
                this.factors = [];
                this.pendingFactors = [];
                this.data.analysis = null;
                this.data.charts = null;
                this.data.summaryChart = null;
                this.data.factor = null;
                this.data.factorCorr = null;
                this.renderFactorSelection();
                this.renderPendingFactors();
                for (const id of ['lab-fa-out', 'lab-fa-charts',
                                 'lab-summary-chart', 'lab-fc-out']) {
                    const node = this.element.querySelector(`#${id}`);
                    if (node) node.innerHTML = '';
                }
                this.factorPicker?.close();
                this.setStatus('lab-fa-status', '因子列表已清空');
            } else if (action === 'factor-expression') {
                this.addExpressionFactor();
            } else if (action === 'factor-optimize') {
                const chip = run.closest<HTMLElement>('[data-factor-index]');
                this.openOptimizeSettings(
                    Number(chip?.dataset.factorIndex || -1));
            } else if (action === 'factor-settings') {
                const chip = run.closest<HTMLElement>('[data-factor-index]');
                this.openFactorParams(
                    Number(chip?.dataset.factorIndex || -1), run);
            } else if (action === 'factor-remove') {
                const chip = run.closest<HTMLElement>('[data-factor-index]');
                this.removeFactor(Number(chip?.dataset.factorIndex || -1));
            } else if (action === 'factor-corr') this.sendFactorCorr();
            else if (action === 'factor-combine') this.sendFactorCombine();
            else if (action === 'combined-to-portfolio') {
                this.select('portfolio');
                this.setStatus('lab-pf-status',
                    '已带入合成因子；点「运行组合」继续');
            }
            else if (action === 'portfolio') this.sendPortfolio();
            else if (action === 'workflow-run') this.sendWorkflow();
            else if (action === 'workflow-sample') this.fillWorkflowSample();
            else if (action === 'charts') this.sendCharts(false);
            else if (action === 'charts-refresh') this.sendCharts(true);
            else if (action === 'charts-regenerate') this.regenerateAnalysis();
            else if (action === 'strategy-backtest') this.sendStrategyBacktest();
            else if (action === 'strategy-optimize') this.sendStrategyOptimize();
            else if (action === 'fill-downstream') this.fillDownstream();
            else if (action === 'run-downstream') this.runDownstream();
            else if (action === 'open-strategy') this.openStrategyLocal();
            else if (action === 'pf-print') {
                const frame = this.element.querySelector<HTMLIFrameElement>(
                    '#lab-pf-out iframe');
                try {
                    frame?.contentWindow?.print();
                } catch {
                    window.alert(p7T('请打开组合报告后使用浏览器打印'));
                }
            }
            else if (action === 'account-history-download') {
                this.downloadAccountHistory();
            }
            else if (action === 'account-history-download-split') {
                this.downloadAccountHistory(true);
            }
            else if (action === 'account-history-download-zip') {
                this.downloadAccountHistoryZip();
            }
            else if (action === 'account-history-download-gpg') {
                this.downloadAccountHistoryZip(true);
            }
            else if (action === 'gpg-refresh') {
                this.loadGpgKeys();
            }
            else if (action === 'gpg-log') {
                this.options.onCommand('lab_gpg', {action: 'log'});
                this.setStatus('lab-pf-status', '读取 gpg.log…');
            }
            else if (action === 'gpg-log-search-clear') {
                if (!window.confirm(p7T('清除日志搜索与级别筛选？'))) return;
                this.gpgFilterUndo = {
                    search: this.gpgLogSearch,
                    level: this.gpgLogLevel,
                };
                if (this.gpgUndoTimer !== null) {
                    window.clearTimeout(this.gpgUndoTimer);
                }
                if (this.gpgUndoInterval !== null) {
                    window.clearInterval(this.gpgUndoInterval);
                }
                this.gpgUndoLeft = 15;
                this.gpgUndoTotalMs = 15000;
                this.gpgUndoPaused = false;
                this.gpgUndoPausedMs = 0;
                this.gpgUndoDeadline = Date.now() + 15000;
                this.gpgUndoInterval = window.setInterval(() => {
                    const remaining = Math.max(0,
                        this.gpgUndoDeadline - Date.now());
                    if (this.gpgUndoPaused) {
                        this.gpgUndoPausedMs = remaining;
                        this.updateUndoBar(remaining);
                        const paused = this.element.querySelector<HTMLElement>(
                            '[data-lab-run="gpg-log-undo"]');
                        if (paused) paused.textContent =
                            `撤销清除 (已暂停 ${Math.ceil(remaining)}ms)`;
                        return;
                    }
                    this.gpgUndoLeft = Math.ceil(remaining / 1000);
                    this.updateUndoBar(remaining);
                    const button = this.element.querySelector<HTMLElement>(
                        '[data-lab-run="gpg-log-undo"]');
                    if (button) button.textContent =
                        `撤销清除 (${this.formatSeconds(
                            Math.max(0, this.gpgUndoLeft))})`;
                    if (remaining <= 0) {
                        if (this.gpgUndoInterval !== null) {
                            window.clearInterval(this.gpgUndoInterval);
                            this.gpgUndoInterval = null;
                        }
                        this.gpgFilterUndo = null;
                        this.gpgUndoTimer = null;
                        this.renderPortfolio();
                    }
                }, 50);
                this.gpgLogSearch = '';
                this.gpgLogLevel = 'all';
                const level = this.input('gpg-log-level') as
                    HTMLSelectElement | null;
                if (level) level.value = 'all';
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_stage_filter');
                } catch { /* ignore */ }
                this.updateGpgLogView();
                this.setStatus('lab-pf-status', '日志筛选已清除');
                this.renderPortfolio();
            }
            else if (target.matches('[data-gpg-history-delete]')) {
                const index = Number(target.dataset.gpgHistoryDelete);
                if (Number.isInteger(index)) {
                    this.gpgSearchHistory.splice(index, 1);
                    this.renderGpgHistory();
                    try {
                        window.localStorage.setItem(
                            'minibt.lab.gpg_search_history',
                            JSON.stringify(this.gpgSearchHistory));
                    } catch { /* ignore */ }
                }
            }
            else if (action === 'gpg-migration-prev') {
                this.gpgMigrationPage = Math.max(0,
                    this.gpgMigrationPage - 1);
                this.renderPortfolio();
            }
            else if (action === 'gpg-migration-next') {
                const pages = this.gpgMigrationPageCount();
                this.gpgMigrationPage = Math.min(pages - 1,
                    this.gpgMigrationPage + 1);
                this.renderPortfolio();
            }
            else if (target.matches('[data-lab="gpg-shortcut-policy"]')) {
                this.gpgShortcutPolicy = (target as HTMLSelectElement)
                    .value as 'auto' | 'open' | 'closed';
                this.gpgShortcutOpen = this.gpgShortcutPolicy === 'open'
                    || (this.gpgShortcutPolicy === 'auto'
                        && window.innerWidth >= 1200);
                const details = this.element.querySelector<HTMLDetailsElement>(
                    '[data-gpg-shortcut-hint]');
                if (details) details.open = this.gpgShortcutOpen;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_shortcut_policy',
                        this.gpgShortcutPolicy);
                    window.localStorage.setItem(
                        'minibt.lab.gpg_shortcut_open',
                        this.gpgShortcutOpen ? '1' : '0');
                    this.gpgShortcutTabs[this.tab] = this.gpgShortcutOpen;
                    window.localStorage.setItem(
                        'minibt.lab.gpg_shortcut_tabs',
                        JSON.stringify(this.gpgShortcutTabs));
                    this.gpgShortcutPolicies[this.tab] =
                        this.gpgShortcutPolicy;
                    window.localStorage.setItem(
                        'minibt.lab.gpg_shortcut_policies',
                        JSON.stringify(this.gpgShortcutPolicies));
                } catch { /* ignore */ }
            }
            else if (target.matches('[data-gpg-prefix-edit]')) {
                const oldValue = target.dataset.gpgPrefixEdit || '';
                const index = this.gpgPrefixTemplates.indexOf(oldValue);
                const value = window.prompt(p7T('编辑前缀模板'), oldValue);
                if (index < 0 || !value || !value.trim()) return;
                const next = value.trim();
                if (this.gpgPrefixTemplates.some((item, at) =>
                    at !== index && item === next)) {
                    window.alert(p7T('模板已存在'));
                    return;
                }
                this.gpgPrefixTemplates[index] = next;
                this.savePrefixTemplates();
            }
            else if (target.matches('[data-gpg-prefix-delete]')) {
                const value = target.dataset.gpgPrefixDelete || '';
                this.gpgPrefixTemplates = this.gpgPrefixTemplates.filter(
                    (item) => item !== value);
                this.savePrefixTemplates();
            }
            else if (action === 'gpg-prefix-undo-pause') {
                this.gpgPrefixUndoPaused = !this.gpgPrefixUndoPaused;
                if (!this.gpgPrefixUndoPaused) {
                    this.gpgPrefixUndoDeadline = Date.now()
                        + this.gpgPrefixUndoLeft * 1000;
                }
                this.savePrefixUndoState();
                this.renderPortfolio();
            }
            else if (action === 'gpg-prefix-undo') {
                if (!this.gpgPrefixUndoTemplates) return;
                this.gpgPrefixTemplates = this.gpgPrefixUndoTemplates;
                this.gpgPrefixUndoTemplates = null;
                if (this.gpgPrefixUndoTimer !== null) {
                    window.clearTimeout(this.gpgPrefixUndoTimer);
                    this.gpgPrefixUndoTimer = null;
                }
                if (this.gpgPrefixUndoInterval !== null) {
                    window.clearInterval(this.gpgPrefixUndoInterval);
                    this.gpgPrefixUndoInterval = null;
                }
                this.gpgPrefixUndoLeft = 0;
                this.gpgPrefixUndoPaused = false;
                this.gpgPrefixUndoDeadline = 0;
                this.clearPrefixUndoState();
                this.savePrefixTemplates();
                this.setStatus('lab-pf-status', '已撤销模板保存');
            }
            else if (action === 'gpg-prefix-template-save') {
                const value = this.gpgFocusExportPrefix.trim();
                if (!value) return;
                this.gpgPrefixUndoTemplates = [...this.gpgPrefixTemplates];
                if (this.gpgPrefixUndoTimer !== null) {
                    window.clearTimeout(this.gpgPrefixUndoTimer);
                }
                this.gpgPrefixUndoLeft = 15;
                this.gpgPrefixUndoPaused = false;
                this.gpgPrefixUndoDeadline = Date.now() + 15000;
                this.startPrefixUndoCountdown();
                this.savePrefixUndoState();
                if (!this.gpgPrefixTemplates.includes(value)) {
                    this.gpgPrefixTemplates.push(value);
                    try {
                        window.localStorage.setItem(
                            'minibt.lab.gpg_prefix_templates',
                            JSON.stringify(this.gpgPrefixTemplates));
                    } catch { /* ignore */ }
                } else {
                    window.alert(p7T('模板已存在'));
                }
                this.renderPortfolio();
                this.setStatus('lab-pf-status', '前缀模板已保存');
                this.toast('前缀模板已保存', 'success');
            }
            else if (action === 'gpg-boundary-preset') {
                this.setBoundaryPx(Number(target.dataset.px || 4));
            }
            else if (action === 'gpg-focus-ring-preset') {
                this.setFocusRingMs(Number(target.dataset.ms || 280));
            }
            else if (action === 'gpg-shake-direction-preset') {
                this.setShakeDirection(target.dataset.direction || 'auto');
            }
            else if (action === 'gpg-grid-preset') {
                this.setConflictGrid(Number(target.dataset.grid || 4));
            }
            else if (action === 'gpg-focus-prefix-preset') {
                this.gpgFocusExportPrefix =
                    target.dataset.prefix || 'gpg_focus_warnings';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_focus_export_prefix',
                        this.gpgFocusExportPrefix);
                } catch { /* ignore */ }
                this.renderPortfolio();
            }
            else if (action === 'gpg-shake-preset') {
                this.setShakePx(Number(target.dataset.px || 3));
            }
            else if (target.matches('[data-gpg-cache-up]')
                || target.matches('[data-gpg-cache-down]')) {
                const up = target.matches('[data-gpg-cache-up]');
                const version = Number(target.dataset.gpgCacheUp
                    ?? target.dataset.gpgCacheDown);
                this.moveCacheKey(version, up ? -1 : 1);
            }
            else if (target.matches('[data-gpg-cache-disable]')) {
                const version = Number(target.dataset.gpgCacheDisable);
                if (Number.isInteger(version)) {
                    this.gpgDisabledCacheKeys =
                        this.gpgDisabledCacheKeys.includes(version)
                            ? this.gpgDisabledCacheKeys.filter(
                                (item) => item !== version)
                            : [...this.gpgDisabledCacheKeys, version];
                    try {
                        window.localStorage.setItem(
                            'minibt.lab.gpg_disabled_cache_keys',
                            JSON.stringify(this.gpgDisabledCacheKeys));
                    } catch { /* ignore */ }
                    this.undoSignatureCache.clear();
                    try {
                        window.localStorage.removeItem(
                            'minibt.lab.gpg_signature_cache');
                    } catch { /* ignore */ }
                    const wasCurrent = this.gpgCacheKeyVersion === version;
                    if (this.gpgDisabledCacheKeys.includes(
                        this.gpgCacheKeyVersion)) {
                        const enabled = Array.from(
                            {length: this.gpgCacheKeyVersion},
                            (_, index) => index + 1)
                            .filter((item) => !this.gpgDisabledCacheKeys
                                .includes(item));
                        this.gpgCacheKeyVersion = enabled.length
                            ? enabled[enabled.length - 1] : 1;
                    }
                    this.renderPortfolio();
                    this.setStatus('lab-pf-status',
                        `缓存密钥 v${version} 已更新，缓存已清空`);
                    if (wasCurrent) {
                        this.toast(`当前密钥已禁用，切换到 v${
                            this.gpgCacheKeyVersion}`, 'warning');
                    }
                }
            }
            else if (action === 'gpg-cache-order-reset') {
                if (!window.confirm(p7T('恢复缓存密钥默认排序？'))) return;
                this.gpgCacheKeyOrder = [];
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_cache_key_order');
                } catch { /* ignore */ }
                this.renderPortfolio();
            }
            else if (action === 'gpg-cache-key-select') {
                this.setCacheKeyVersion(
                    Number(target.dataset.version || 1));
            }
            else if (action === 'gpg-cache-rotate') {
                this.gpgCacheKeyVersion = Math.min(99,
                    this.gpgCacheKeyVersion + 1);
                this.saveSignatureCache();
                this.setStatus('lab-pf-status',
                    `签名缓存密钥版本：v${this.gpgCacheKeyVersion}`);
            }
            else if (action === 'gpg-undo-log-prev') {
                this.gpgUndoLogPage = Math.max(0,
                    this.gpgUndoLogPage - 1);
                this.gpgPageFlipDirection = 'left';
                this.renderPortfolio();
                this.animateUndoLogPage();
            }
            else if (action === 'gpg-undo-log-next') {
                this.gpgUndoLogPage = Math.min(
                    this.undoLogPageCount() - 1,
                    this.gpgUndoLogPage + 1);
                this.gpgPageFlipDirection = 'right';
                this.renderPortfolio();
                this.animateUndoLogPage();
            }
            else if (action === 'gpg-undo-log-clear') {
                if (!window.confirm(p7T('清空撤销迁移日志？'))) return;
                this.gpgUndoMigrationLog = [];
                this.gpgUndoLogPage = 0;
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_undo_migration_log');
                } catch { /* ignore */ }
                this.renderPortfolio();
                this.setStatus('lab-pf-status', '撤销迁移日志已清空');
            }
            else if (action === 'gpg-range-seed-reset') {
                if (!window.confirm(p7T('重置快捷项随机种子？'))) return;
                this.gpgPreviousSeed = this.gpgRangeSeed;
                if (this.gpgSeedUndoTimer !== null) {
                    window.clearTimeout(this.gpgSeedUndoTimer);
                }
                this.gpgSeedUndoLeft = 15;
                this.gpgSeedUndoMs = 15000;
                this.gpgSeedUndoDeadline = Date.now() + 15000;
                this.gpgSeedUndoPaused = false;
                this.clearSeedUndoState();
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_seed_undo_paused', '0');
                } catch { /* ignore */ }
                this.startSeedUndoCountdown();
                this.saveSeedUndoState();
                this.gpgRangeSeed = Math.floor(Math.random() * 1e9);
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_range_seed',
                        String(this.gpgRangeSeed));
                } catch { /* ignore */ }
                this.renderPortfolio();
                this.setStatus('lab-pf-status', '快捷项随机种子已重置');
            }
            else if (action === 'gpg-range-seed-undo-pause') {
                if (this.gpgSeedUndoPaused) {
                    this.gpgSeedUndoDeadline = Date.now()
                        + Math.max(0, this.gpgSeedUndoMs);
                } else {
                    this.gpgSeedUndoMs = Math.max(0,
                        this.gpgSeedUndoDeadline - Date.now());
                }
                this.setSeedUndoPaused(!this.gpgSeedUndoPaused);
                this.saveSeedUndoState();
                this.renderPortfolio();
            }
            else if (action === 'gpg-range-seed-undo') {
                if (this.gpgPreviousSeed === null) return;
                if (!window.confirm(p7T('撤销种子重置？'))) return;
                if (this.gpgSeedUndoTimer !== null) {
                    window.clearTimeout(this.gpgSeedUndoTimer);
                    this.gpgSeedUndoTimer = null;
                }
                if (this.gpgSeedUndoInterval !== null) {
                    window.clearInterval(this.gpgSeedUndoInterval);
                    this.gpgSeedUndoInterval = null;
                }
                this.gpgSeedUndoLeft = 0;
                this.gpgSeedUndoMs = 0;
                this.gpgSeedUndoDeadline = 0;
                this.gpgSeedUndoPaused = false;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_seed_undo_paused', '0');
                } catch { /* ignore */ }
                const old = this.gpgPreviousSeed;
                this.gpgPreviousSeed = this.gpgRangeSeed;
                this.gpgRangeSeed = old;
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_range_seed',
                        String(this.gpgRangeSeed));
                } catch { /* ignore */ }
                this.renderPortfolio();
                this.setStatus('lab-pf-status', '已撤销种子重置');
            }
            else if (action === 'gpg-conflict-add') {
                const text = window.prompt(p7T('新增快捷键冲突说明'));
                if (!text || !text.trim()) return;
                this.gpgShortcutConflicts.push(text.trim());
                this.saveShortcutConflicts();
            }
            else if (target.matches('[data-gpg-conflict-edit]')) {
                const index = Number(target.dataset.gpgConflictEdit);
                const current = this.gpgShortcutConflicts[index];
                if (current === undefined) return;
                const text = window.prompt(p7T('编辑冲突说明'), current);
                if (!text || !text.trim()) return;
                this.gpgShortcutConflicts[index] = text.trim();
                this.saveShortcutConflicts();
            }
            else if (target.matches('[data-gpg-conflict-up]')
                || target.matches('[data-gpg-conflict-down]')) {
                const up = target.matches('[data-gpg-conflict-up]');
                const index = Number(target.dataset.gpgConflictUp
                    ?? target.dataset.gpgConflictDown);
                const to = up ? index - 1 : index + 1;
                if (Number.isInteger(index) && to >= 0
                    && to < this.gpgShortcutConflicts.length) {
                    [this.gpgShortcutConflicts[index],
                        this.gpgShortcutConflicts[to]] = [
                        this.gpgShortcutConflicts[to],
                        this.gpgShortcutConflicts[index]];
                    this.saveShortcutConflicts();
                }
            }
            else if (target.matches('[data-gpg-conflict-delete]')) {
                const index = Number(target.dataset.gpgConflictDelete);
                if (Number.isInteger(index)) {
                    this.gpgShortcutConflicts.splice(index, 1);
                    this.saveShortcutConflicts();
                }
            }
            else if (action === 'gpg-reset-rotate-preset') {
                this.setResetRotate(Number(target.dataset.deg || 0));
            }
            else if (action === 'gpg-shortcut-range') {
                const days = target.dataset.days || 'all';
                if (days === 'all') {
                    this.gpgShortcutHistoryFrom = '';
                    this.gpgShortcutHistoryTo = '';
                } else {
                    const to = new Date();
                    const from = new Date(to.getTime()
                        - Number(days) * 86400000);
                    this.gpgShortcutHistoryFrom = from.toISOString()
                        .slice(0, 10);
                    this.gpgShortcutHistoryTo = to.toISOString()
                        .slice(0, 10);
                }
                this.renderPortfolio();
            }
            else if (action === 'gpg-shortcut-date-clear') {
                this.gpgShortcutHistoryFrom = '';
                this.gpgShortcutHistoryTo = '';
                this.renderPortfolio();
            }
            else if (action === 'gpg-shortcut-export') {
                this.saveTextFile(JSON.stringify({
                    version: this.gpgShortcutConfigVersion,
                    policies: this.gpgShortcutPolicies,
                    tabs: this.gpgShortcutTabs,
                }, null, 2), 'gpg_shortcut_config.json',
                'application/json');
            }
            else if (action === 'gpg-focus-export') {
                const lines = [
                    'time,level,direction,count,request_id,button_index,index_valid',
                    ...this.focusWarnEntries().map(([direction, count]) => {
                        const index = this.gpgFocusWarnIndex.get(direction)
                            ?? -1;
                        return `"${this.gpgFocusWarnLast.get(direction) || ''}",`
                            + `"WARN",`
                            + `"${String(direction).replace(/"/g, '""')}",${
                                count},"${this.gpgFocusWarnRequest.get(
                                direction) || ''}",${index},${
                                index >= 0 ? 1 : 0}`;
                    })];
                const stamp = this.localStamp();
                const prefix = this.gpgFocusExportPrefix
                    .replace(/[\/:*?"<>|]/g, '_')
                    || 'gpg_focus_warnings';
                this.saveTextFile(lines.join(String.fromCharCode(10)),
                    `${prefix}${this.gpgFocusInvalidOnly
                        ? '_invalid' : ''}_${stamp}.csv`, 'text/csv');
            }
            else if (action === 'gpg-focus-warn-reset') {
                this.gpgFocusWarned.clear();
                this.gpgFocusWarnCounts.clear();
                this.gpgFocusWarnLast.clear();
                this.gpgFocusWarnRequest.clear();
                this.gpgFocusWarnIndex.clear();
                this.refreshFocusWarnStats();
                this.setStatus('lab-pf-status', '越界去重与计数已重置');
            }
            else if (action === 'gpg-level-copy') {
                this.copyLevelSource();
            }
            else if (action === 'gpg-migration-sort') {
                this.gpgMigrationSort = this.gpgMigrationSort === 'desc'
                    ? 'asc' : 'desc';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_migration_sort',
                        this.gpgMigrationSort);
                } catch { /* ignore */ }
                this.renderPortfolio();
            }
            else if (action === 'gpg-esc-reset-template'
                || action === 'gpg-esc-reset-log') {
                const scope = action === 'gpg-esc-reset-template'
                    ? 'template' : 'log';
                if (!this.confirmGpgReset(scope === 'template'
                    ? '重置模板 ESC 免提示？'
                    : '重置日志 ESC 免提示？')) return;
                this.resetEscScope(scope);
            }
            else if (action === 'gpg-esc-reset') {
                if (!this.confirmGpgReset('重置全部 ESC 免提示？')) return;
                this.gpgEscConfirmSkips = {template: false, log: false};
                try {
                    window.sessionStorage.removeItem(
                        'minibt.lab.gpg_esc_skip_template');
                    window.sessionStorage.removeItem(
                        'minibt.lab.gpg_esc_skip_log');
                } catch { /* ignore */ }
                this.refreshEscStatus();
                this.setStatus('lab-pf-status', 'ESC 免提示已重置');
            }
            else if (action === 'gpg-flash-direction-preset') {
                this.setFlashDirection(target.dataset.direction || 'auto');
            }
            else if (action === 'gpg-migration-page-cancel') {
                this.cancelMigrationPage();
            }
            else if (action === 'gpg-scroll-export') {
                this.saveTextFile(JSON.stringify({
                    version: this.gpgScrollConfigVersion,
                    modes: this.gpgErrorScrollModes,
                }, null, 2), 'gpg_scroll_config.json',
                'application/json');
            }
            else if (action === 'gpg-flash-preset') {
                this.setFlashDuration(Number(target.dataset.duration || 300));
            }
            else if (action === 'gpg-flash-export') {
                this.saveTextFile(JSON.stringify({
                    version: this.gpgFlashConfigVersion,
                    modes: this.gpgThemeFlashModes,
                    enabled: this.gpgFlashEnabled,
                    durationMs: this.gpgFlashDurationMs,
                }, null, 2), 'gpg_flash_config.json',
                'application/json');
            }
            else if (action === 'gpg-migration-log') {
                this.setStatus('lab-pf-status', this.gpgMigrationLog.length
                    ? `迁移记录 ${this.gpgMigrationLog.length} 条`
                    : '没有迁移记录');
            }
            else if (action === 'gpg-migration-clear') {
                if (!window.confirm(p7T('清空迁移日志？'))) return;
                this.gpgMigrationLog = [];
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_migration_log');
                } catch { /* ignore */ }
                this.renderPortfolio();
                this.setStatus('lab-pf-status', '迁移日志已清空');
            }
            else if (action === 'gpg-search-history-clear') {
                if (!window.confirm(p7T('清空搜索历史？'))) return;
                this.gpgSearchHistory = [];
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_search_history');
                } catch { /* ignore */ }
                this.renderGpgHistory();
                this.setStatus('lab-pf-status', '搜索历史已清空');
            }
            else if (action === 'gpg-undo-pause') {
                if (this.gpgUndoPaused) {
                    this.gpgUndoDeadline = Date.now()
                        + Math.max(0, this.gpgUndoPausedMs);
                    this.gpgUndoPaused = false;
                } else {
                    this.gpgUndoPausedMs = Math.max(0,
                        this.gpgUndoDeadline - Date.now());
                    this.gpgUndoPaused = true;
                }
                this.setStatus('lab-pf-status', this.gpgUndoPaused
                    ? `撤销倒计时已暂停（${Math.ceil(
                        this.gpgUndoPausedMs)}ms）`
                    : '撤销倒计时已继续');
                this.renderPortfolio();
            }
            else if (action === 'gpg-undo-extend') {
                this.gpgUndoDeadline += 15000;
                this.gpgUndoTotalMs += 15000;
                this.gpgUndoLeft += 15;
                this.setStatus('lab-pf-status',
                    `撤销倒计时已延长到 ${this.gpgUndoLeft}s`);
                this.renderPortfolio();
            }
            else if (action === 'gpg-log-undo') {
                const undo = this.gpgFilterUndo;
                if (!undo) return;
                this.gpgLogSearch = undo.search;
                this.gpgLogLevel = undo.level;
                this.gpgFilterUndo = null;
                if (this.gpgUndoTimer !== null) {
                    window.clearTimeout(this.gpgUndoTimer);
                    this.gpgUndoTimer = null;
                }
                if (this.gpgUndoInterval !== null) {
                    window.clearInterval(this.gpgUndoInterval);
                    this.gpgUndoInterval = null;
                }
                this.gpgUndoLeft = 0;
                this.gpgUndoPaused = false;
                this.gpgUndoPausedMs = 0;
                this.gpgUndoDeadline = 0;
                this.updateGpgLogView();
                this.setStatus('lab-pf-status', '日志筛选已恢复');
                this.renderPortfolio();
            }
            else if (action === 'gpg-arrow-reset') {
                if (!window.confirm(p7T('重置所有箭头方向记忆？'))) return;
                this.gpgArrowDirections = {};
                this.gpgArrowDirection = 'right';
                this.gpgArrowFlash = true;
                this.gpgArrowFlashPx = this.gpgArrowPx;
                try {
                    window.localStorage.removeItem(
                        'minibt.lab.gpg_arrow_directions');
                    window.localStorage.setItem(
                        'minibt.lab.gpg_arrow_direction', 'right');
                } catch { /* ignore */ }
                this.renderPortfolio();
                this.setStatus('lab-pf-status', '箭头方向记忆已重置');
                window.setTimeout(() => {
                    this.gpgArrowFlash = false;
                    this.gpgArrowFlashPx = 0;
                    this.element.querySelectorAll(
                        '.lab-arrow-reset-flash,.lab-arrow-reset-left,'
                        + '.lab-arrow-reset-right')
                        .forEach((node) => {
                            node.classList.remove('lab-arrow-reset-flash');
                            node.classList.remove('lab-arrow-reset-left');
                            node.classList.remove('lab-arrow-reset-right');
                        });
                }, 500);
            }
            else if (action === 'gpg-arrow-preset') {
                this.setArrowPx(Number(target.dataset.arrowPx || 3), 'preset');
            }
            else if (action === 'gpg-hit-prev') {
                this.jumpGpgHit(-1);
            }
            else if (action === 'gpg-hit-next') {
                this.jumpGpgHit(1);
            }
            else if (action === 'gpg-log-clear') {
                if (!window.confirm(p7T('清空 gpg.log？'))) return;
                this.options.onCommand('lab_gpg', {action: 'clear_log'});
                this.gpgLog = '';
                this.renderPortfolio();
                this.setStatus('lab-pf-status', 'gpg.log 已清空');
            }
            else if (action === 'gpg-log-download') {
                if (!this.gpgLog) {
                    window.alert(p7T('先查看日志'));
                    return;
                }
                this.saveTextFile(this.gpgLog, 'gpg.log');
            }
            else if (action === 'gpg-restore') {
                const select = this.input('gpg-backup') as
                    HTMLSelectElement | null;
                const name = String(select?.value || '');
                if (!name) {
                    window.alert(p7T('先选择一个备份'));
                    return;
                }
                this.options.onCommand('lab_gpg', {
                    action: 'restore_backup', name,
                });
                this.setStatus('lab-pf-status', '恢复 GPG 备份中…');
            }
            else if (action === 'gpg-generate') {
                const name = window.prompt(p7T('GPG 姓名'));
                if (!name || !name.trim()) return;
                const email = window.prompt(p7T('GPG 邮箱'));
                if (!email || !email.trim()) return;
                if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) {
                    window.alert(p7T('邮箱格式不正确'));
                    return;
                }
                this.startJob('lab_gpg', {
                    action: 'generate_key', name: name.trim(),
                    email: email.trim(),
                }, '生成 GPG 密钥',
                    '正在生成 Ed25519 密钥，可能需要几秒…');
                this.setStatus('lab-pf-status', '生成 GPG 密钥中…');
            }
            else if (action === 'gpg-delete') {
                if (!this.gpgKey) {
                    window.alert(p7T('先选择一个公钥'));
                    return;
                }
                if (!window.confirm(p7T(`删除 GPG 密钥 ${this.gpgKey}？`))) return;
                if (!window.confirm(
                    p7T('再次确认：删除后无法恢复（会自动导出备份）？'))) return;
                const typed = window.prompt(
                    p7T(`请输入密钥 ID「${this.gpgKey}」以确认删除`));
                if (typed !== this.gpgKey) {
                    window.alert(p7T('密钥 ID 不一致，已取消'));
                    return;
                }
                this.startJob('lab_gpg', {
                    action: 'delete_key', key: this.gpgKey,
                }, '删除 GPG 密钥', '正在导出备份并删除…');
                this.setStatus('lab-pf-status', '删除 GPG 密钥中…');
            }
            else if (action === 'template-import-merge') {
                this.applyFavoriteImport(true);
            }
            else if (action === 'template-import-replace') {
                this.applyFavoriteImport(false);
            }
            else if (action === 'template-import-cancel') {
                this.favoritePreview = null;
                this.renderFavoritePreview();
            }
            else if (action === 'template-fav-export') {
                const favorites = ((this.data.templates || []) as Array<
                    Record<string, any>>).filter((item) => item.favorite)
                    .map((item) => ({id: item.id, name: item.name,
                        kind: item.kind}));
                const blob = new Blob([JSON.stringify(
                    {favorites, ids: favorites.map((item) => item.id)},
                    null, 2)], {type: 'application/json'});
                const link = document.createElement('a');
                link.href = URL.createObjectURL(blob);
                link.download = 'template_favorites.json';
                link.click();
                URL.revokeObjectURL(link.href);
            }
            else if (action === 'account-capital-all') {
                this.options.onCommand('lab_account_capital', {all: true});
                this.setStatus('lab-pf-status', '读取全部账户资金…');
            }
            else if (action === 'account-capital') {
                this.options.onCommand('lab_account_capital', {
                    key: this.value('pf-account'),
                });
                this.setStatus('lab-pf-status', '读取账户资金…');
            }
            else if (action === 'latest-signal') {
                if (!this.lastStrategySpec) {
                    window.alert(p7T('先生成策略'));
                    return;
                }
                this.setStatus('lab-fa-status', '计算最新信号…');
                this.options.onCommand('lab_signal', {
                    spec: this.lastStrategySpec,
                });
            }
            else if (action === 'optimize-options') this.openOptimizeOptions();
            else if (action === 'strategy-optimize-settings') {
                this.openOptimizeSettings(-1, 'strategy');
            }
            else if (action === 'experiments-refresh') this.loadExperiments(true);
            else if (action === 'experiments-compare') {
                const ids = Array.from(this.element.querySelectorAll<HTMLInputElement>(
                    '[data-exp-run]:checked')).map((item) => item.value);
                if (ids.length < 2) {
                    window.alert(p7T('至少勾选两个实验'));
                    return;
                }
                this.options.onCommand('lab_ledger', {
                    action: 'compare', run_ids: ids,
                });
                this.setStatus('lab-exp-status', '对比中…');
            }
            else if (action === 'allocation-refresh') {
                this.options.onCommand('lab_ledger', { action: 'list' });
                this.setStatus('lab-alloc-status', '刷新实验列表…');
            }
            else if (action === 'allocation-run') {
                const selected = Array.from(
                    this.element.querySelectorAll<HTMLInputElement>(
                        '[data-alloc-run]:checked'));
                const ids = selected.map((item) => item.value);
                if (ids.length < 2) {
                    window.alert(p7T('至少勾选两条收益序列（实验记录）'));
                    return;
                }
                const budgets = selected.map((item) => {
                    const row = item.closest('tr');
                    const field = row?.querySelector<HTMLInputElement>(
                        '[data-alloc-budget]');
                    return Number(field?.value) || 1;
                });
                const payload: Record<string, unknown> = {
                    run_ids: ids, budgets,
                    method: this.value('alloc-method') || 'equal',
                    window: this.number('alloc-window', 60),
                    rebalance: this.number('alloc-rebalance', 1),
                    cost: Number(this.value('alloc-cost')) || 0,
                    periods: this.number('alloc-periods', 0),
                    risk_aversion:
                        Number(this.value('alloc-riskaversion')) || 2,
                    rf: Number(this.value('alloc-rf')) || 0,
                    allow_short: this.checked('alloc-longshort'),
                    publish: this.checked('alloc-publish'),
                    name: this.value('alloc-name') || 'allocation',
                    theme: this.theme,
                };
                const minWeight = this.allocationBound('alloc-minweight');
                if (minWeight !== undefined) payload.min_weight = minWeight;
                const maxWeight = this.allocationBound('alloc-maxweight');
                if (maxWeight !== undefined) payload.max_weight = maxWeight;
                const turnover = Number(this.value('alloc-turnover'));
                if (Number.isFinite(turnover) && turnover > 0) {
                    payload.turnover_limit = turnover;
                }
                const clusters = Number(this.value('alloc-nclusters'));
                if (Number.isFinite(clusters) && clusters > 0) {
                    payload.n_clusters = clusters;
                }
                const benchmark = this.value('alloc-benchmark');
                if (benchmark) payload.benchmark = benchmark;
                const benchmarkWeights = this.allocationJson(
                    'alloc-benchmark-weights');
                if (benchmarkWeights !== undefined) {
                    payload.benchmark_weights = benchmarkWeights;
                }
                const customFile = this.value('alloc-custom-file');
                if (customFile) payload.custom_file = customFile;
                const customParams = this.allocationJson('alloc-custom-params');
                if (customParams !== undefined) {
                    payload.custom_params = customParams;
                }
                this.setStatus('lab-alloc-status', '资产配置计算中…');
                this.options.onCommand('lab_allocation', payload);
            }
            else if (action === 'experiments-allocate') {
                const selected = Array.from(
                    this.element.querySelectorAll<HTMLInputElement>(
                        '[data-exp-run]:checked'));
                const ids = selected.map((item) => item.value);
                if (ids.length < 2) {
                    window.alert(p7T('至少勾选两个实验'));
                    return;
                }
                const budgets = selected.map((item) => {
                    const row = item.closest('tr');
                    const field = row?.querySelector<HTMLInputElement>(
                        '[data-exp-budget]');
                    return Number(field?.value) || 1;
                });
                this.setStatus('lab-exp-alloc-status', '多策略分配中…');
                this.options.onCommand('lab_allocation', {
                    run_ids: ids, budgets,
                    method: this.value('exp-alloc-method') || 'equal',
                    window: this.number('exp-alloc-window', 60),
                    rebalance: this.number('exp-alloc-rebalance', 1),
                    cost: Number(this.value('exp-alloc-cost')) || 0,
                    theme: this.theme,
                });
            }
            else if (action === 'experiments-reproduce') {
                const runId = String(run.dataset.expRunId || '');
                if (!runId) return;
                this.showWait('复现实验', '正在重新加载策略并跑回测…');
                this.runAfterPaint(() => this.options.onCommand(
                    'lab_reproduce', { run_id: runId }));
            }
            else if (action === 'apply-run') {
                const versionId = String(run.dataset.applyVersion || '');
                const runId = String(run.dataset.expRunId || '');
                if (!versionId && !runId) return;
                this.setStatus('lab-exp-status', '读取 Apply run 计划…');
                this.options.onCommand('lab_apply_run', versionId
                    ? {version_id: versionId} : {run_id: runId});
            }
            else if (action === 'apply-run-write'
                    || action === 'apply-run-overwrite') {
                const result = (this.data.applied || {}) as Record<string, any>;
                const id = String(result.source_id || '');
                if (!id) return;
                const payload: Record<string, unknown> = {
                    workspace: String(result.workspace || ''),
                    write: true,
                    overwrite: action === 'apply-run-overwrite',
                };
                if (result.source_type === 'snapshot') {
                    payload.version_id = id;
                } else {
                    payload.run_id = id;
                }
                this.setStatus('lab-exp-status',
                    action === 'apply-run-overwrite'
                        ? '覆盖写入（先备份）…' : '写入工作区…');
                this.options.onCommand('lab_apply_run', payload);
            }
            else if (action === 'apply-run-backtest') {
                const text = this.value('apply-spec-json');
                let spec: Record<string, any>;
                try {
                    spec = JSON.parse(text);
                } catch {
                    window.alert(p7T('spec JSON 格式错误'));
                    return;
                }
                if (!spec || typeof spec !== 'object') {
                    window.alert(p7T('spec 需要 JSON 对象'));
                    return;
                }
                this.lastStrategySpec = spec;
                this.setStatus('lab-fa-status', '按 Apply run spec 回测中…');
                this.startJob('lab_strategy_backtest', {spec},
                    'Apply run 回测', '正在按还原的 spec 生成策略并回测…');
            }
            else if (action === 'apply-run-goto') {
                this.applyRunToForm(String(run.dataset.applyMode || ''));
            }
            else if (action === 'batch-run') this.runBatchExperiments();
            else if (action === 'report-print') {
                const report = (this.data.report || {}) as Record<string, any>;
                const html = String(report.html || '');
                if (!html) {
                    window.alert(p7T('先生成 HTML 报告'));
                    return;
                }
                this.printHtml(html);
            }
            else if (action === 'report-pdf') {
                const checked = this.element.querySelector<HTMLInputElement>(
                    '[data-exp-run]:checked');
                const records = ((this.data.ledger || {}) as Record<string, any>)
                    .records as Array<Record<string, any>> || [];
                const runId = checked?.value
                    || String(records[records.length - 1]?.run_id || '');
                if (!runId) {
                    window.alert(p7T('还没有实验记录'));
                    return;
                }
                this.options.onCommand('lab_report', {
                    run_id: runId, format: 'pdf',
                    pdf_style: {
                        logo: this.pdfLogoData || this.value('pdf-logo'),
                        footer: this.value('pdf-footer'),
                        margin: this.value('pdf-margin') || '16mm',
                        logo_position: this.value('pdf-logo-position') || 'left',
                        logo_width: this.value('pdf-logo-width') || '42mm',
                        logo_height: this.value('pdf-logo-height') || '10mm',
                        logo_opacity: Number(
                            this.value('pdf-logo-opacity') || 1),
                        logo_fit: this.value('pdf-logo-fit') || 'contain',
                        logo_align: this.value('pdf-logo-align') || 'center',
                    },
                });
                this.setStatus('lab-exp-template-status', '生成 PDF 中…');
            }
            else if (action === 'report-current' || action === 'report-html') {
                const checked = this.element.querySelector<HTMLInputElement>(
                    '[data-exp-run]:checked');
                const records = ((this.data.ledger || {}) as Record<string, any>)
                    .records as Array<Record<string, any>> || [];
                const runId = checked?.value
                    || String(records[records.length - 1]?.run_id || '');
                if (!runId) {
                    window.alert(p7T('还没有实验记录'));
                    return;
                }
                this.options.onCommand('lab_report', {
                    run_id: runId,
                    format: action === 'report-html' ? 'html' : 'md',
                });
                this.setStatus('lab-exp-template-status', '生成报告中…');
            }
            else if (action === 'candidates-add') {
                const checked = this.element.querySelector<HTMLInputElement>(
                    '[data-exp-run]:checked');
                const records = ((this.data.ledger || {}) as Record<string, any>)
                    .records as Array<Record<string, any>> || [];
                const runId = checked?.value
                    || String(records[records.length - 1]?.run_id || '');
                if (!runId) {
                    window.alert(p7T('还没有实验记录'));
                    return;
                }
                this.options.onCommand('lab_candidates', {
                    action: 'add', run_id: runId,
                });
                this.setStatus('lab-exp-template-status', '加入发布候选…');
            }
            else if (action === 'candidates-check') {
                this.options.onCommand('lab_candidates', { action: 'check' });
                this.setStatus('lab-exp-template-status', '检查发布候选…');
            }
            else if (action === 'candidates-report') {
                this.options.onCommand('lab_candidates', {
                    action: 'report',
                    context: {
                        verdict: this.data.verdict,
                        overfit: this.data.overfit,
                        scan: this.data.scan,
                        walkforward: this.data.walkforward,
                        portfolio: this.data.portfolio,
                    },
                });
                this.setStatus('lab-exp-template-status', '生成检查单…');
            }
            else if (action === 'candidates-remove') {
                const runId = String(run.dataset.expRunId || '');
                if (runId) {
                    this.options.onCommand('lab_candidates', {
                        action: 'remove', run_id: runId,
                    });
                }
            }
            else if (action === 'budget-template-save') {
                const selected = Array.from(
                    this.element.querySelectorAll<HTMLInputElement>(
                        '[data-exp-run]:checked'));
                if (selected.length < 2) {
                    window.alert(p7T('先勾选两个以上实验'));
                    return;
                }
                const budgets = selected.map((item) => {
                    const row = item.closest('tr');
                    const field = row?.querySelector<HTMLInputElement>(
                        '[data-exp-budget]');
                    return Number(field?.value) || 1;
                });
                this.options.onCommand('lab_templates', {
                    action: 'save', kind: 'risk_budget', budgets,
                    names: selected.map((item) => item.value),
                    name: `预算模板-${budgets.join('-')}`,
                });
                this.setStatus('lab-exp-template-status', '预算模板保存中…');
            }
            else if (action === 'budget-template-apply') {
                const id = String(
                    (this.input('budget-template') as HTMLSelectElement | null)
                        ?.value || '');
                const template = ((this.data.templates || []) as Array<
                    Record<string, any>>).find((item) =>
                        String(item.id) === id && item.kind === 'risk_budget');
                if (!template) {
                    window.alert(p7T('先选择一个预算模板'));
                    return;
                }
                const values = (template.budgets || []) as number[];
                const selected = Array.from(
                    this.element.querySelectorAll<HTMLInputElement>(
                        '[data-exp-run]:checked'));
                selected.forEach((item, index) => {
                    const row = item.closest('tr');
                    const input = row?.querySelector<HTMLInputElement>(
                        '[data-exp-budget]');
                    if (input) input.value = String(values[index] ?? 1);
                });
                this.setStatus('lab-exp-template-status',
                    '预算模板已套用到勾选实验');
            }
            else if (action === 'library-save-factors') {
                const specs = this.factorSpecs();
                if (!specs.length) {
                    window.alert(p7T('还没有因子'));
                    return;
                }
                for (const spec of specs) {
                    this.options.onCommand('lab_library', {
                        action: 'save', kind: 'factor', spec,
                        name: String(spec.name || spec.label || 'factor'),
                    });
                }
                this.options.onCommand('lab_library', { action: 'list' });
            }
            else if (action === 'library-save-strategy') {
                if (!this.lastStrategySpec) {
                    window.alert(p7T('先生成策略'));
                    return;
                }
                this.options.onCommand('lab_library', {
                    action: 'save', kind: 'strategy',
                    spec: this.lastStrategySpec,
                    name: String(this.lastStrategySpec.name || 'strategy'),
                });
                this.options.onCommand('lab_library', { action: 'list' });
            }
            else if (action === 'library-apply') {
                const id = String(run.dataset.libraryId || '');
                const item = ((this.data.library || []) as Array<
                    Record<string, any>>).find((row) =>
                        String(row.id) === id);
                if (!item || !item.spec) return;
                if (item.kind === 'strategy') {
                    this.lastStrategySpec = item.spec;
                    this.startJob('lab_strategy_backtest', {spec: item.spec},
                        '套用策略库', '正在按策略库 spec 重新回测…');
                } else {
                    const spec = item.spec as Record<string, any>;
                    const factor: FactorSelection = {
                        key: String(spec.key || ''),
                        label: String(spec.label || spec.name || spec.key || ''),
                        line: spec.line ? String(spec.line) : undefined,
                        params: { ...(spec.params || {}) },
                        defaultParams: { ...(spec.params || {}) },
                        paramMeta: {},
                        kind: spec.kind === 'expression' ? 'expression' : 'series',
                        expression: spec.expression ? String(spec.expression) : undefined,
                    };
                    this.factors.push(factor);
                    this.renderFactorSelection();
                    this.setStatus('lab-fa-status', `已从库加载因子：${factor.label}`);
                }
            }
            else if (action === 'library-candidate') {
                this.options.onCommand('lab_candidates', {
                    action: 'add',
                    library_id: String(run.dataset.libraryId || ''),
                });
                this.options.onCommand('lab_candidates', { action: 'list' });
            }
            else if (action === 'library-curves') {
                this.options.onCommand('lab_library', { action: 'curves' });
                this.setStatus('lab-exp-template-status', '加载库净值曲线…');
            }
            else if (action === 'library-curves-download') {
                const curves = (this.data.libraryCurves || []) as Array<
                    Record<string, any>>;
                if (!curves.length) {
                    window.alert(p7T('先加载净值曲线'));
                    return;
                }
                const maxLength = Math.max(...curves.map((curve) =>
                    (curve.values || []).length));
                const header = ['index', 'date', ...curves.map((curve) =>
                    String(curve.name || curve.id || ''))];
                const rows = [header.join(',')];
                for (let index = 0; index < maxLength; index += 1) {
                    const dates = curves.map((curve) =>
                        String((curve.dates || [])[index] ?? ''));
                    rows.push([index, dates.find(Boolean) || '', ...curves.map(
                        (curve) => String((curve.values || [])[index] ?? ''))]
                        .join(','));
                }
                const blob = new Blob([rows.join(String.fromCharCode(10))],
                    {type: 'text/csv;charset=utf-8'});
                const link = document.createElement('a');
                link.href = URL.createObjectURL(blob);
                link.download = 'library_curves.csv';
                link.click();
                URL.revokeObjectURL(link.href);
            }
            else if (action === 'library-backtest-all') {
                this.startJob('lab_library', { action: 'backtest_all' },
                    '库批量回测', '正在逐条回测库策略…');
            }
            else if (action === 'library-backtest') {
                const id = String(run.dataset.libraryId || '');
                this.setStatus('lab-exp-template-status', '库项目回测中…');
                this.startJob('lab_library', {
                    action: 'backtest', id,
                }, '库项目回测', '正在按库 spec 跑回测并补指标…');
            }
            else if (action === 'library-delete') {
                this.options.onCommand('lab_library', {
                    action: 'delete', id: String(run.dataset.libraryId || ''),
                });
            }
            else if (action === 'template-save') {
                if (!this.lastStrategySpec) {
                    window.alert(p7T('先生成策略'));
                    return;
                }
                this.options.onCommand('lab_templates', {
                    action: 'save', spec: this.lastStrategySpec,
                    name: String(this.lastStrategySpec.name || 'template'),
                });
                this.setStatus('lab-exp-template-status', '模板保存中…');
            }
            else if (action === 'template-apply') {
                const select = this.input('exp-template') as HTMLSelectElement | null;
                const template = ((this.data.templates || []) as Array<
                    Record<string, any>>).find((item) =>
                        String(item.id) === String(select?.value || ''));
                if (!template || !template.spec) {
                    window.alert(p7T('先选择一个模板'));
                    return;
                }
                this.showWait('套用模板', '正在按模板重新生成策略并回测…');
                this.runAfterPaint(() => this.options.onCommand(
                    'lab_strategy_backtest', { spec: template.spec }));
            }

            else if (action === 'experiments-check') {
                this.options.onCommand('lab_wizard', {
                    action: 'advance',
                    stage: String(run.dataset.expStage || ''),
                });
                this.setStatus('lab-exp-status', '发布检查中…');
            }
            else if (action === 'contracts') this.openContractPicker();
            else if (action === 'contracts-clear') this.clearContracts();
            else if (action === 'roll-template-save') {
                this.options.onCommand('lab_templates', {
                    action: 'save', kind: 'roll',
                    name: `换月模板-${Date.now()}`,
                    spec: { roll: {
                        mode: this.value('roll-mode') || 'ratio',
                        roll_column: this.value('roll-column') || 'volume',
                        switch_ratio: Number(this.value('roll-switch')) || 1,
                        min_hold: Number(this.value('roll-hold')) || 0,
                    } },
                });
                this.setStatus('lab-fa-status', '换月模板保存中…');
            }
            else if (action === 'template-favorite-all') {
                const target = event.target as HTMLElement;
                this.options.onCommand('lab_templates', {
                    action: 'favorite', all: true,
                    kind: this.templateKind || '',
                    favorite: target.dataset.favorite === '1',
                });
                this.setStatus('lab-exp-template-status', '批量收藏状态已更新');
            }
            else if (action === 'template-favorite') {
                const target = event.target as HTMLElement;
                const item = ((this.data.templates || []) as Array<
                    Record<string, any>>).find((row) =>
                    String(row.id) === target.dataset.templateId);
                this.options.onCommand('lab_templates', {
                    action: 'favorite',
                    id: target.dataset.templateId || '',
                    favorite: !Boolean(item?.favorite),
                });
                this.setStatus('lab-exp-template-status', '收藏状态已更新');
            }
            else if (action === 'template-set-default') {
                const target = event.target as HTMLElement;
                this.options.onCommand('lab_templates', {
                    action: 'set_default',
                    kind: target.dataset.templateKind || 'roll',
                    id: target.dataset.templateId || '',
                });
                this.setStatus('lab-exp-template-status', '默认模板已更新');
            }
            else if (action === 'template-clear-default') {
                const target = event.target as HTMLElement;
                this.options.onCommand('lab_templates', {
                    action: 'clear_default',
                    kind: target.dataset.templateKind || '',
                });
                this.setStatus('lab-exp-template-status', '默认模板已取消');
            }
            else if (action === 'templates-clear-default') {
                this.options.onCommand('lab_templates', {
                    action: 'clear_default',
                });
                this.setStatus('lab-exp-template-status', '全部默认已清除');
            }
            else if (action === 'roll-template-default') {
                const id = String((this.input('roll-template') as HTMLSelectElement | null)?.value || '');
                if (!id) {
                    window.alert(p7T('先选择一个换月模板'));
                    return;
                }
                this.options.onCommand('lab_templates', {
                    action: 'set_default', kind: 'roll', id,
                });
                this.setStatus('lab-fa-status', '已设为默认换月模板');
            }
            else if (action === 'roll-template-clear-default') {
                this.options.onCommand('lab_templates', {
                    action: 'clear_default', kind: 'roll',
                });
                this.setStatus('lab-fa-status', '已取消默认换月模板');
            }
            else if (action === 'roll-template-rename') {
                const id = String((this.input('roll-template') as HTMLSelectElement | null)?.value || '');
                if (!id) {
                    window.alert(p7T('先选择一个换月模板'));
                    return;
                }
                const name = window.prompt(p7T('新的模板名称'));
                if (!name || !name.trim()) return;
                this.options.onCommand('lab_templates', {
                    action: 'rename', id, name: name.trim(),
                });
                this.setStatus('lab-fa-status', '换月模板已重命名');
            }
            else if (action === 'roll-template-delete') {
                const id = String((this.input('roll-template') as HTMLSelectElement | null)?.value || '');
                if (!id) {
                    window.alert(p7T('先选择一个换月模板'));
                    return;
                }
                this.options.onCommand('lab_templates', { action: 'delete', id });
                this.setStatus('lab-fa-status', '换月模板已删除');
            }
            else if (action === 'roll-template-apply') {
                const id = String((this.input('roll-template') as HTMLSelectElement | null)?.value || '');
                const template = ((this.data.templates || []) as Array<
                    Record<string, any>>).find((item) =>
                        String(item.id) === id && item.kind === 'roll');
                const roll = (template?.spec || {}).roll || {};
                const set = (name: string, value: unknown): void => {
                    const input = this.input(name) as HTMLInputElement | null;
                    if (input && value !== undefined) input.value = String(value);
                };
                set('roll-mode', roll.mode);
                set('roll-column', roll.roll_column);
                set('roll-switch', roll.switch_ratio);
                set('roll-hold', roll.min_hold);
                try {
                    window.localStorage.setItem('minibt.lab.roll_template', id);
                } catch { /* ignore */ }
                this.setStatus('lab-fa-status', '换月模板已套用');
            }
            else if (action === 'roll-contracts') {
                if (this.contracts.length < 2) {
                    window.alert(p7T('连续合约至少需要 2 个合约'));
                    return;
                }
                const contracts: Record<string, string> = {};
                for (const item of this.contracts) {
                    contracts[item.name] = item.path || item.name;
                }
                this.setStatus('lab-fa-status', '构建连续合约中…');
                this.options.onCommand('lab_roll', {
                    contracts, mode: this.value('roll-mode') || 'ratio',
                    roll_column: this.value('roll-column') || 'volume',
                    switch_ratio: Number(this.value('roll-switch')) || 1,
                    min_hold: Number(this.value('roll-hold')) || 0,
                });
            }
            else if (action === 'contract-settings') {
                const chip = run.closest<HTMLElement>('[data-contract-index]');
                this.openContractSettings(
                    Number(chip?.dataset.contractIndex || -1));
            }
            else if (action === 'strategy-config') this.openStrategyConfig();
            else if (action === 'contract-remove') {
                const chip = run.closest<HTMLElement>('[data-contract-index]');
                const index = Number(chip?.dataset.contractIndex);
                if (Number.isInteger(index)) this.removeContract(index);
            }
            else if (action === 'walkforward') this.sendWalkforward();
            else if (action === 'overfit') this.sendOverfit();
            else if (action === 'scan') this.sendScan();
            else if (action === 'wizard-status') {
                this.setStatus('lab-wz-status', '读取中…');
                this.options.onCommand('lab_wizard', {
                    action: 'status', root: this.value('wz-root'),
                });
            } else if (action === 'wizard-risk') {
                this.options.onCommand('lab_wizard', {
                    action: 'risk', root: this.value('wz-root'),
                    total_capital: Number(this.value('wz-capital')) || null,
                    risk_per_trade: this.number('wz-risk', 0.01),
                    daily_loss: this.number('wz-daily', 0.02),
                    max_drawdown_warn: Number(this.value('wz-warn')) || null,
                });
            } else if (action === 'wizard-reset') {
                if (!window.confirm(p7T('清空流水线里所有阶段的通过状态？'))) return;
                this.options.onCommand('lab_pipeline', {
                    action: 'reset', root: this.value('wz-root'),
                });
                this.options.onCommand('lab_wizard', {
                    action: 'status', root: this.value('wz-root'),
                });
            } else if (action === 'pipeline') {
                this.setStatus('lab-pl-status', '读取中…');
                this.options.onCommand('lab_pipeline', {
                    action: 'status', root: this.value('pl-root'),
                });
            } else if (action === 'ledger') {
                this.options.onCommand('lab_ledger', {
                    action: 'list', root: this.value('lg-root'),
                    stage: this.value('lg-stage'),
                });
            } else if (action === 'ledger-manifest') {
                this.options.onCommand('lab_ledger', {
                    action: 'manifest', root: this.value('lg-root'),
                });
            } else if (action === 'experiments-overlay') {
                const runId = String(run.dataset.expRunId || '');
                if (!runId) return;
                const ledger = (this.data.ledger || {}) as Record<string, any>;
                const records = (ledger.records || []) as Array<
                    Record<string, any>>;
                const row = records.find((item) =>
                    String(item.run_id || '') === runId) || {};
                this.overlayResearch({
                    runId,
                    symbol: this.runSymbol(row),
                    name: String(row.strategy || ''),
                });
            } else if (action === 'snapshot-overlay') {
                const snapshotId = String(run.dataset.layerSnapshot || '');
                if (!snapshotId) return;
                this.overlayResearch({
                    snapshotId,
                    symbol: String(run.dataset.layerInstrument || ''),
                    name: String(run.dataset.layerName || ''),
                });
            } else if (action === 'strategy-overlay') {
                const result = (this.data.strategyResult || {}) as
                    Record<string, any>;
                const runId = String(result.run_id || '');
                const spec = (result.spec || {}) as Record<string, any>;
                const instruments = (spec.instruments || {}) as Record<string, any>;
                if (!runId) {
                    window.alert(p7T('这次回测没有台账 run_id；请刷新实验记录后从实验记录叠加'));
                    return;
                }
                this.overlayResearch({
                    runId,
                    symbol: Object.keys(instruments)[0] || '',
                    name: String(spec.name || result.name || ''),
                });
            } else if (action === 'snapshots-refresh') {
                this.options.onCommand('lab_snapshot', { action: 'list' });
                this.setStatus('lab-exp-status', '读取研究快照…');
            } else if (action === 'layer-refresh') {
                const state = (this.data.researchLayers || {}) as
                    Record<string, any>;
                this.options.onCommand('research_layer', {
                    action: 'list',
                    ...(state.symbol
                        ? { symbol: String(state.symbol) } : {}),
                    ...(state.local
                        ? { local: true, page: String(state.page || '') }
                        : (state.page ? { page: String(state.page) } : {})),
                    cell: Number(state.cell || 0) || 0,
                });
                this.setStatus('lab-exp-status', '刷新研究图层…');
            } else if (action === 'layer-remove') {
                const snapshotId = String(run.dataset.layerSnapshot || '');
                if (!snapshotId) return;
                const local = Boolean(run.dataset.layerLocal);
                const page = String(run.dataset.layerPage || '');
                this.options.onCommand('research_layer', {
                    action: 'remove',
                    snapshot_id: snapshotId,
                    symbol: String(run.dataset.layerSymbol || ''),
                    cell: Number(run.dataset.layerCell || 0) || 0,
                    ...(local ? { local: true, page }
                        : (page ? { page } : {})),
                });
                this.setStatus('lab-exp-status', '移除研究图层…');
            } else if (action === 'layer-retry') {
                const snapshotId = String(run.dataset.layerSnapshot || '');
                const instrument = String(run.dataset.layerInstrument || '');
                if (!snapshotId || !instrument) return;
                this.overlayResearch({ snapshotId, symbol: instrument });
            }
            return;
        }
        const reset = target.closest<HTMLElement>('[data-lab-reset]');
        if (reset) {
            if (!window.confirm(p7T('清空流水线里所有阶段的通过状态？'))) return;
            this.options.onCommand('lab_pipeline', {
                action: 'reset', root: this.value('pl-root'),
            });
        }
    }

    private overfitPayload(): Record<string, unknown> | null {
        const path = this.value('of-returns');
        if (!path) return null;
        const payload: Record<string, unknown> = {
            returns: this.columnSpec(path, this.value('of-column')),
            periods: this.number('of-periods', 0),
            bootstrap: this.checked('of-boot')
                ? { n_boot: 800, block_size: this.number('of-block', 1) }
                : false,
        };
        const trialPath = this.value('of-trial-path');
        if (trialPath) {
            payload.trial_sharpes = this.columnSpec(
                trialPath, this.value('of-trial-column'));
        } else if (this.number('of-trials', 1) > 1) {
            payload.n_trials = this.number('of-trials', 1);
            if (this.value('of-var')) {
                payload.var_sr = Number(this.value('of-var'));
            }
        }
        if (this.value('of-perf')) {
            payload.perf = this.source(this.value('of-perf'));
            payload.n_splits = this.number('of-splits', 10);
        }
        return payload;
    }

    private sendOverfit(): void {
        const payload = this.overfitPayload();
        if (!payload) {
            window.alert(p7T('先填收益率 CSV（或 LocalDatas 名）'));
            return;
        }
        this.setStatus('lab-of-status', '计算中…');
        this.options.onCommand('lab_overfit', payload);
    }

    private notebookLocalId(): string {
        return `local_${Math.random().toString(36).slice(2, 9)}`;
    }

    private syncNotebookCells(): void {
        if (!this.notebookDraft) return;
        const cells = (this.notebookDraft.cells || []) as Array<
            Record<string, any>>;
        const boxes = Array.from(
            this.element.querySelectorAll<HTMLTextAreaElement>(
                '[data-nb-cell-source]'));
        for (const box of boxes) {
            const id = String(box.dataset.nbCellSource || '');
            const cell = cells.find((item) => String(item.id) === id);
            if (cell) cell.source = box.value;
        }
        this.notebookDraft.name = this.value('nb-name')
            || this.notebookDraft.name || 'notebook';
        this.notebookDraft.description = this.value('nb-desc')
            || this.notebookDraft.description || '';
        this.notebookDraft.bound_run_id = this.value('nb-run-id')
            || this.notebookDraft.bound_run_id || '';
        this.notebookDraft.bound_version_id = this.value('nb-version-id')
            || this.notebookDraft.bound_version_id || '';
    }

    private newNotebook(): void {
        this.notebookRun = null;
        this.notebookDraft = {
            name: 'notebook', description: '',
            bound_run_id: '', bound_version_id: '',
            cells: [{id: this.notebookLocalId(),
                     source: 'result = 1 + 1'}],
        };
        this.renderNotebook();
        this.setStatus('lab-nb-status', '已新建 Notebook（未保存）');
    }

    private saveNotebook(): void {
        this.syncNotebookCells();
        const draft = this.notebookDraft;
        if (!draft) {
            window.alert(p7T('先新建或打开 Notebook'));
            return;
        }
        const cells = ((draft.cells || []) as Array<Record<string, any>>)
            .map((cell) => ({
                id: String(cell.id || ''),
                source: String(cell.source || ''),
                output: cell.output ?? null,
                kind: String(cell.kind || 'code'),
                bound_run_id: String(cell.bound_run_id || ''),
            }));
        const payload: Record<string, unknown> = {
            action: 'save',
            name: this.value('nb-name') || draft.name || 'notebook',
            description: this.value('nb-desc') || draft.description || '',
            bound_run_id: this.value('nb-run-id')
                || draft.bound_run_id || '',
            bound_version_id: this.value('nb-version-id')
                || draft.bound_version_id || '',
            cells,
            touch_cells: true,
        };
        if (draft.id) payload.id = draft.id;
        this.setStatus('lab-nb-status', '保存 Notebook…');
        this.options.onCommand('lab_notebook', payload);
    }

    private deleteNotebook(): void {
        const id = String(this.notebookDraft?.id
            || this.value('nb-select') || '');
        if (!id) {
            window.alert(p7T('先选择 Notebook'));
            return;
        }
        this.setStatus('lab-nb-status', '删除 Notebook…');
        this.options.onCommand('lab_notebook', {action: 'delete', id});
    }

    private bindNotebook(): void {
        const draft = this.notebookDraft;
        if (!draft || !draft.id) {
            window.alert(p7T('先保存 Notebook，再绑定 run / 快照'));
            return;
        }
        const runId = this.value('nb-run-id');
        const versionId = this.value('nb-version-id');
        if (!runId && !versionId) {
            window.alert(p7T('填 run_id 或 version_id'));
            return;
        }
        this.setStatus('lab-nb-status', '绑定 Run / 快照…');
        this.options.onCommand('lab_notebook', {
            action: 'bind', id: draft.id,
            run_id: runId, version_id: versionId,
        });
    }

    private addNotebookCell(): void {
        this.syncNotebookCells();
        if (!this.notebookDraft) this.newNotebook();
        const draft = this.notebookDraft as Record<string, any>;
        const cells = (draft.cells || []) as Array<Record<string, any>>;
        cells.push({
            id: this.notebookLocalId(),
            source: 'result = 1 + 1',
        });
        draft.cells = cells;
        this.renderNotebook();
    }

    private removeNotebookCell(cellId: string): void {
        this.syncNotebookCells();
        if (!this.notebookDraft) return;
        const cells = (this.notebookDraft.cells || []) as Array<
            Record<string, any>>;
        this.notebookDraft.cells = cells.filter((cell) =>
            String(cell.id) !== cellId);
        this.renderNotebook();
    }

    private runNotebookCell(cellId: string): void {
        this.syncNotebookCells();
        const draft = this.notebookDraft;
        if (!draft) return;
        const cells = (draft.cells || []) as Array<Record<string, any>>;
        const cell = cells.find((item) => String(item.id) === cellId);
        if (!cell) return;
        const code = String(cell.source || '');
        if (!code.trim()) {
            window.alert(p7T('单元格代码为空'));
            return;
        }
        const payload: Record<string, unknown> = {
            action: 'run', code, cell_id: cellId,
        };
        if (draft.id) payload.id = draft.id;
        const dataText = this.value('nb-data');
        if (dataText) payload.data = this.source(dataText);
        else if (this.contracts.length) {
            payload.data = this.contractSource(this.contracts[0]);
        }
        this.setStatus('lab-nb-status',
            `运行 Cell ${cells.indexOf(cell) + 1}…`);
        this.options.onCommand('lab_notebook', payload);
    }

    private extractNotebookCell(cellId: string, kind: string): void {
        this.syncNotebookCells();
        const draft = this.notebookDraft;
        if (!draft) return;
        const cells = (draft.cells || []) as Array<Record<string, any>>;
        const cell = cells.find((item) => String(item.id) === cellId);
        if (!cell) return;
        let name = this.value('nb-extract-name');
        if (!name) {
            const answer = window.prompt(
                p7T(kind === 'strategy' ? '保存为个人策略名称' : '保存为个人指标名称'),
                'NotebookItem');
            if (!answer) return;
            name = answer.trim();
        }
        this.setStatus('lab-nb-status',
            `抽取为${kind === 'strategy' ? '策略' : '指标'}：${name}…`);
        this.options.onCommand('lab_notebook', {
            action: 'extract', kind, name, code: String(cell.source || ''),
            cell_id: cellId, ...(draft.id ? {id: draft.id} : {}),
        });
    }

    private notebookOutputHtml(output: Record<string, any> | null): string {
        if (!output) return '';
        const stdout = String(output.stdout || '').slice(0, 4000);
        if (!output.ok) {
            const trace = String(output.traceback || '').slice(0, 3000);
            return `<div class="desk-suite-hint">运行失败：${
                esc(String(output.error || '') || '未知错误')}</div>${
                stdout ? `<pre class="lab-report-preview">${
                    esc(stdout)}</pre>` : ''}${
                trace ? `<pre class="lab-report-preview">${
                    esc(trace)}</pre>` : ''}`;
        }
        const resultText = output.has_result
            ? JSON.stringify(output.result, null, 2).slice(0, 4000)
            : '';
        return `<div class="desk-suite-hint">运行成功 · ${
            num(output.duration_ms, 0)} ms</div>${
            stdout ? `<pre class="lab-report-preview">${
                esc(stdout)}</pre>` : ''}${
            resultText ? `<pre class="lab-report-preview">result = ${
                esc(resultText)}</pre>` : ''}`;
    }

    private renderNotebook(): void {
        const list = (this.data.notebookList || []) as Array<
            Record<string, any>>;
        const select = this.input('nb-select') as HTMLSelectElement | null;
        if (select) {
            const previous = select.value;
            select.innerHTML = '<option value="">（新建或选择）</option>'
                + list.map((item) => `<option value="${esc(String(item.id || ''))}">${
                    esc(String(item.name || item.id || ''))} · ${
                    num(item.n_cells, 0)} cells${
                    item.bound_run_id ? ` · ${esc(String(item.bound_run_id))}` : ''
                }</option>`).join('');
            if (previous && Array.from(select.options).some(
                (option) => option.value === previous)) {
                select.value = previous;
            } else if (this.notebookDraft?.id) {
                select.value = String(this.notebookDraft.id);
            }
        }
        const listBox = this.element.querySelector('#lab-nb-list');
        if (listBox) {
            const rows = list.map((item) => [
                esc(String(item.name || item.id || '')),
                `<span class="desk-muted">${esc(String(item.id || ''))}</span>`,
                num(item.n_cells, 0),
                esc(String(item.bound_run_id || item.bound_version_id || '—')),
                esc(String(item.updated_at || '')),
                `<button class="desk-suite-link" data-lab-run="nb-open"
                    data-notebook-id="${esc(String(item.id || ''))}">打开</button>`,
            ]);
            listBox.innerHTML = list.length ? `<section class="desk-suite-card">
                <h3>Notebook 列表 <span class="desk-muted">${
                    list.length} 个</span></h3>
                ${table(['名称', 'id', 'cell 数', '绑定', '更新时间', '操作'],
                    rows)}</section>` : '';
        }
        const cellsBox = this.element.querySelector('#lab-nb-cells');
        if (!cellsBox) return;
        const draft = this.notebookDraft;
        if (!draft) {
            cellsBox.innerHTML = `<section class="desk-suite-card">
                <div class="desk-suite-empty">选择 Notebook 打开，或点「新建」</div>
                </section>`;
            return;
        }
        const cells = (draft.cells || []) as Array<Record<string, any>>;
        const run = this.notebookRun as Record<string, any> | null;
        const boundLine = run
            ? `<div class="desk-suite-hint">绑定上下文：${
                esc(String(run.name || run.run_id || run.version_id || ''))}
                · params=${esc(JSON.stringify(run.params || {}).slice(0, 500))}
                · metrics=${esc(JSON.stringify(run.metrics || {}).slice(0, 300))}
                </div>` : '';
        const extract = (this.data.notebookExtract || null) as
            Record<string, any> | null;
        const extractLine = extract?.ok
            ? `<div class="desk-suite-hint">最近抽取：${
                esc(String(extract.kind || ''))} · ${
                esc(String(extract.path || extract.name || ''))}</div>` : '';
        const header = `<section class="desk-suite-card">
            <h3>当前 Notebook <span class="desk-muted">${
                esc(String(draft.name || 'notebook'))}${
                draft.id ? ` · ${esc(String(draft.id))}` : ' · 未保存'}
                ${
                draft.bound_run_id
                    ? ` · 绑定 ${esc(String(draft.bound_run_id))}` : ''}${
                draft.bound_version_id
                    ? ` · 快照 ${esc(String(draft.bound_version_id))}` : ''}
            </span></h3>
            ${boundLine}${extractLine}
        </section>`;
        const cellHtml = cells.map((cell, index) => {
            const id = esc(String(cell.id || ''));
            const output = (cell.output || null) as
                Record<string, any> | null;
            return `<section class="desk-suite-card">
                <h3>Cell ${index + 1} <span class="desk-muted">${
                    esc(String(cell.id || ''))}</span></h3>
                <label class="wide"><textarea data-nb-cell-source="${
                    id}" rows="6">${esc(String(cell.source || ''))}</textarea></label>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-lab-run="nb-cell-run"
                        data-cell-id="${id}">运行</button>
                    <button class="desk-tool" data-lab-run="nb-cell-extract"
                        data-kind="indicator" data-cell-id="${id}">存为指标</button>
                    <button class="desk-tool" data-lab-run="nb-cell-extract"
                        data-kind="strategy" data-cell-id="${id}">存为策略</button>
                    <button class="desk-tool danger" data-lab-run="nb-cell-delete"
                        data-cell-id="${id}">删除</button>
                </div>
                ${this.notebookOutputHtml(output)}
            </section>`;
        }).join('');
        cellsBox.innerHTML = header + (cellHtml || `<section class="desk-suite-card">
            <div class="desk-suite-empty">还没有 Cell，点「＋ 添加 Cell」</div>
            </section>`);
    }

    private loadQueue(): void {
        this.setStatus('lab-q-status', '读取任务队列…');
        this.options.onCommand('lab_job_queue', {action: 'list'});
        this.startQueuePolling();
    }

    private stopQueuePolling(): void {
        if (this.queueTimer !== null) {
            window.clearInterval(this.queueTimer);
            this.queueTimer = null;
        }
    }

    private startQueuePolling(): void {
        this.stopQueuePolling();
        const auto = this.input('q-auto') as HTMLInputElement | null;
        if (!auto || !auto.checked) return;
        this.queueTimer = window.setInterval(() => {
            if (this.tab === 'queue') {
                this.options.onCommand('lab_job_queue', {action: 'list'});
            }
        }, 2000);
    }

    private configureQueue(): void {
        const payload = {
            action: 'configure',
            max_concurrent: this.number('q-concurrency', 2),
            memory_budget_mb: this.number('q-memory', 2048),
        };
        this.setStatus('lab-q-status', '应用队列资源设置…');
        this.options.onCommand('lab_job_queue', payload);
    }

    private renderQueue(): void {
        const box = this.element.querySelector('#lab-q-out');
        const summary = this.element.querySelector('#lab-q-summary');
        const result = (this.data.queue || {}) as Record<string, any>;
        const config = (result.config || {}) as Record<string, any>;
        if (summary) {
            summary.innerHTML = result.config ? `
                <span>运行 <b>${num(config.running, 0)} / ${
                    num(config.max_concurrent, 0)}</b></span>
                <span>排队 <b>${num(config.queued, 0)}</b></span>
                <span>中断 <b>${num(config.interrupted, 0)}</b></span>
                <span>运行内存 <b>${num(config.running_memory_mb, 1)} MB</b></span>
                <span>总预算 <b>${num(config.memory_budget_mb, 0)} MB</b></span>
                <span>预留 <b>${num(config.reserved_memory_mb, 1)} MB</b></span>`
                : '<span>点「刷新队列」查看任务状态</span>';
        }
        if (!box) return;
        const jobs = Array.isArray(result.jobs)
            ? result.jobs as Array<Record<string, any>> : [];
        if (!jobs.length) {
            box.innerHTML = '<div class="desk-suite-empty">队列为空</div>';
            return;
        }
        const order: Record<string, number> = {
            running: 0, cancelling: 0, queued: 1, interrupted: 2,
            failed: 3, cancelled: 4, done: 5,
        };
        const sorted = [...jobs].sort((left, right) =>
            (order[String(left.status)] ?? 9)
            - (order[String(right.status)] ?? 9)
            || Number(right.created || 0) - Number(left.created || 0));
        const rows = sorted.map((job) => {
            const status = String(job.status || '');
            const cls = status === 'done' ? 'good'
                : (status === 'failed' ? 'bad'
                    : (['running', 'cancelling', 'queued', 'interrupted']
                        .includes(status) ? 'live' : 'muted'));
            const badge = `<span class="desk-suite-state ${cls}">${
                esc(status)}</span>`;
            const id = esc(String(job.id || ''));
            let actions = '—';
            if (['queued', 'running', 'cancelling'].includes(status)) {
                actions = `<button class="desk-suite-link danger"
                    data-lab-run="queue-cancel" data-job-id="${id}">取消</button>`;
            } else if (['interrupted', 'failed', 'cancelled']
                .includes(status)) {
                actions = `<button class="desk-suite-link"
                    data-lab-run="queue-resume" data-job-id="${id}">恢复</button>`;
            }
            return [
                badge, esc(String(job.name || '')),
                `${num(job.progress, 0)}%`, num(job.memory_mb, 1),
                job.queue_position ? String(job.queue_position) : '—',
                `${num(job.elapsed, 1)}s`,
                esc(String(job.stage || job.error || '')), actions,
            ];
        });
        box.innerHTML = `<section class="desk-suite-card">
            <h3>任务列表 <span class="desk-muted">${jobs.length} 个</span></h3>
            ${table(['状态', '任务', '进度', '内存 MB', '排队', '耗时',
                '阶段 / 错误', '操作'], rows)}
        </section>`;
    }

    private scanPayload(): Record<string, unknown> | null {
        const path = this.value('sc-path');
        if (!path) return null;
        const params = this.value('sc-params')
            .split(',').map((item) => item.trim()).filter(Boolean);
        return {
            scan: this.source(path),
            param_cols: params.length ? params : null,
            objective: this.value('sc-objective') || null,
            maximize: this.value('sc-maximize') !== '0',
            distance: this.number('sc-distance', 1),
        };
    }

    private sendScan(): void {
        const payload = this.scanPayload();
        if (!payload) {
            window.alert(p7T('先填扫描结果 CSV'));
            return;
        }
        this.scanCellIndex = -1;
        this.setStatus('lab-sc-status', '分析中…');
        this.options.onCommand('lab_scan', payload);
    }

    private openScanCell(element: HTMLElement): void {
        const raw = Number(element.dataset.scanCell);
        if (!Number.isFinite(raw) || raw < 0) return;
        this.scanCellIndex = raw;
        const payload = this.scanPayload();
        if (!payload) {
            this.renderScan();
            return;
        }
        this.setStatus('lab-sc-status', `展开单格 #${raw}…`);
        this.options.onCommand('lab_scan', {...payload, row: raw});
    }

    private scanCellHtml(result: Record<string, any>): string {
        const rawCell = result.cell as Record<string, any> | undefined;
        const cell = rawCell && Number(rawCell.index) === this.scanCellIndex
            ? rawCell : null;
        if (!cell) {
            return `<section class="desk-suite-card"><div class="desk-suite-hint">
                点击热力图格子可展开单格分析：全部指标 / 排名 /
                邻居均值（后端按该格重算）。</div></section>`;
        }
        const params = (cell.params || {}) as Record<string, any>;
        const paramText = Object.keys(params)
            .map((key) => `${key}=${String(params[key] ?? '—')}`).join(', ');
        const metrics = (cell.metrics || {}) as Record<string, any>;
        const metricRows = Object.keys(metrics).map((key) => [
            esc(key), esc(String(metrics[key] ?? '—')),
        ]);
        return `<section class="desk-suite-card">
            <h3>单格分析 #${esc(String(cell.index ?? ''))}
                <span class="desk-muted">${esc(paramText)}</span></h3>
            <div class="desk-suite-kv">
                <span>${esc(String(cell.objective || '目标'))}
                    <b>${num(cell.value, 4)}</b></span>
                <span>排名 <b>${num(cell.rank, 0)} / ${
                    num(cell.n_rows, 0)}</b></span>
                <span>邻居均值 <b>${num(cell.neighbor_mean, 4)}</b></span>
                <span>邻居数 <b>${num(cell.neighbor_count, 0)}</b></span>
            </div>
            ${table(['指标', '值'], metricRows)}
        </section>`;
    }

    private contractSource(contract: LabContract): Record<string, string> {
        return contract.path ? { path: contract.path }
            : { name: contract.name };
    }

    private sendColumns(force = true): void {
        const contract = this.contracts[0];
        if (!contract) {
            if (force) window.alert(p7T('先点「＋ 添加合约」选数据'));
            return;
        }
        const key = contract.path || contract.name;
        if (!force && key === this.columnsSource && this.data.columns) return;
        this.columnsSource = key;
        this.setStatus('lab-fa-status', '读取列…');
        this.options.onCommand('lab_columns', { data: this.contractSource(contract) });
    }

    private analysisData(contracts: LabContract[]): Record<string, unknown> | null {
        if (!contracts.length) return null;
        const paths: Record<string, string> = {};
        for (const contract of contracts) {
            paths[contract.name] = contract.path || contract.name;
        }
        return { paths };
    }

    private analysisPrice(): string {
        let price = this.value('fa-price');
        if (!price) {
            const numeric = ((this.data.columns || {}) as Record<string, any>)
                .numeric as string[] | undefined;
            price = (numeric || []).find((item) => /close/i.test(item))
                || (numeric || [])[0] || 'close';
            const select = this.input('fa-price') as HTMLSelectElement | null;
            if (select && Array.from(select.options).some(
                (option) => option.value === price)) {
                select.value = price;
            }
        }
        return price || 'close';
    }

    /** 运行因子分析：多合约 × 多因子 × 多持有期，一次出报告和图表 ✓ */
    private sendAnalyze(refresh = false, contracts = this.contracts,
                        factors = this.factorSpecs(),
                        horizons = this.horizonValues()): void {
        const data = this.analysisData(contracts);
        if (!data) {
            window.alert(p7T('先填数据 CSV / LocalDatas 名，或点「＋ 添加合约」'));
            return;
        }
        if (!factors.length) {
            window.alert(p7T('先添加因子指标或因子表达式'));
            return;
        }
        const payload: Record<string, unknown> = {
            data,
            price: this.analysisPrice(),
            factors,
            horizons,
            n_groups: this.number('fa-groups', 5),
            ic_window: this.number('fa-window', 60),
            lag: this.number('fa-lag', 0),
            method: this.value('fa-method') || 'spearman',
            threshold: this.number('fa-threshold', 0.8) || 0.8,
            theme: this.theme,
            refresh,
        };
        this.setStatus('lab-fa-status',
            `分析 ${factors.length} 个因子 × ${horizons.length} 个持有期…`);
        this.options.onCommand('lab_analyze', payload);
    }

    private horizonValues(): number[] {
        const values = this.value('fa-horizons')
            .split(/[,，]/).map((item) => Number(item.trim()))
            .filter((item) => Number.isFinite(item) && item > 0);
        return values.length ? values : [1];
    }

    private sendFactor(): void {
        // 默认先跑第一个合约，避免一下子把全部合约 × 因子 × horizon 跑满 ✓
        this.mergeAnalysisNext = false;
        this.summaryTopN = 0;
        this.summaryHorizon = 1;
        this.sendAnalyze(false, this.contracts.slice(0, 1));
    }

    private sendFactorCombine(): void {
        if (!this.contracts.length) {
            window.alert(p7T('先到因子评估页添加合约'));
            return;
        }
        if (this.factors.length < 2) {
            window.alert(p7T('多因子合成至少需要 2 个因子'));
            return;
        }
        const data = this.analysisData(this.contracts);
        if (!data) return;
        const payload = {
            data,
            factors: this.factorSpecs(),
            horizon: this.number('fc-horizon', 1),
            method: this.value('fc-method') || 'icir',
            train_ratio: Number(this.value('fc-train')) || 0.6,
            n_groups: this.number('fc-groups', 5),
            orthogonalize: this.checked('fc-orth'),
        };
        this.setStatus('lab-fc-combine-status', '合成中（训练段算权重）…');
        this.options.onCommand('lab_factor_combine', payload);
    }

    private sendSignalStudy(): void {
        if (!this.contracts.length) {
            window.alert(p7T('先到因子评估页添加合约'));
            return;
        }
        const data = this.analysisData(this.contracts);
        if (!data) return;
        const payload: Record<string, unknown> = {
            data,
            name: this.value('sg-name'),
            horizon: this.number('sg-horizon', 1),
            n_groups: this.number('sg-groups', 5),
            ratios: this.value('sg-ratios') || '0.6,0.2,0.2',
            purge: this.checked('sg-purge'),
            method: this.value('sg-method') || 'spearman',
            ic_window: this.number('sg-window', 0),
            cost: Number(this.value('sg-cost')) || 0,
            direction: this.value('sg-direction') || 'auto',
            long_short: this.checked('sg-long-short'),
            timing_window: this.number('sg-timing', 60),
            price: this.value('sg-price') || 'close',
            publish: this.checked('sg-publish'),
            theme: this.theme,
        };
        if (this.checked('sg-use-factors')) {
            if (this.factors.length < 2) {
                window.alert(p7T('多因子需要至少 2 个因子（先到因子评估页添加）'));
                return;
            }
            payload.factors = this.factorSpecs();
            payload.combine = this.value('sg-combine') || 'equal';
        } else {
            const expression = this.value('sg-expression');
            if (!expression) {
                window.alert(p7T('填因子表达式'));
                return;
            }
            payload.expression = expression;
        }
        this.setStatus('lab-sg-status',
            'Signal 研究中（切分 + 分位 + 多空）…');
        this.options.onCommand('lab_signal_study', payload);
    }

    private signalCurveSvg(records: Array<Record<string, any>>): string {
        const returns = records
            .map((row) => Number(row.long_short_net))
            .filter((value) => Number.isFinite(value));
        if (returns.length < 2) return '';
        let equity = 1;
        const points: number[] = [1];
        for (const value of returns) {
            equity *= 1 + value;
            points.push(equity);
        }
        const low = Math.min(...points);
        const high = Math.max(...points);
        const span = high - low || 1;
        const width = 620;
        const height = 140;
        const pad = 8;
        const coords = points.map((value, index) => {
            const x = pad + (index / (points.length - 1)) * (width - pad * 2);
            const y = height - pad - ((value - low) / span) * (height - pad * 2);
            return `${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
        return `<svg viewBox="0 0 ${width} ${height}" class="lab-signal-curve"
            style="width:100%;height:150px;color:var(--desk-accent,#3b82f6)">
            <polyline fill="none" stroke="currentColor" stroke-width="1.8"
                points="${coords}"/></svg>`;
    }

    private renderSignalStudy(): void {
        const box = this.element.querySelector('#lab-sg-out');
        if (!box) return;
        const result = (this.data.signalStudy || {}) as Record<string, any>;
        if (!result.key) {
            box.innerHTML = '';
            return;
        }
        const summary = (result.summary || {}) as Record<string, any>;
        const splits = (result.splits || {}) as Record<string, any>;
        const splitRows = ['train', 'valid', 'test', 'all']
            .filter((key) => splits[key])
            .map((key) => {
                const item = (splits[key] || {}) as Record<string, any>;
                return [
                    esc(key), num(item.n_dates, 0),
                    num(item.rank_ic_mean, 4), num(item.rank_icir, 3),
                    num(item.ic_mean, 4), num(item.icir, 3),
                    num(item.positive_rank_ic_ratio, 3),
                    num(item.long_short_mean, 4),
                    num(item.long_short_sharpe, 3),
                    num(item.long_short_max_drawdown, 4),
                    num(item.turnover_mean, 3),
                ];
            });
        const groups = (result.groups || {}) as Record<
            string, Record<string, number>>;
        const groupSet = new Set<string>();
        for (const key of Object.keys(groups || {})) {
            for (const name of Object.keys(groups[key] || {})) {
                groupSet.add(name);
            }
        }
        const groupNames = Array.from(groupSet).sort((left, right) =>
            Number(left.replace(/\D/g, '')) - Number(right.replace(/\D/g, '')));
        const groupRows = ['train', 'valid', 'test', 'all']
            .filter((key) => groups[key])
            .map((key) => [
                esc(key),
                ...groupNames.map((name) => num(groups[key]?.[name], 5)),
            ]);
        const weights = (result.weights || {}) as Record<string, number>;
        const factorIcs = (result.factor_ics || {}) as Record<string,
            Record<string, any>>;
        const weightNames = Object.keys(weights || {});
        const weightRows = weightNames.map((name) => [
            esc(name), num(weights[name], 4),
            num(factorIcs[name]?.rank_ic_mean, 4),
            num(factorIcs[name]?.rank_icir, 3),
            num(factorIcs[name]?.n, 0),
        ]);
        const verdict = (result.verdict || {}) as Record<string, any>;
        const passed = Boolean(verdict.passed);
        const badge = `<span class="desk-suite-state ${
            passed ? 'good' : 'bad'}">${passed ? '通过' : '未通过'}</span>`;
        const reasons = ((verdict.reasons || []) as string[])
            .map((item) => esc(item)).join('；');
        const latest = (result.latest || {}) as Record<string, any>;
        const latestValues = (latest.values || {}) as Record<string, number>;
        const latestRows = Object.keys(latestValues || {}).map((key) => [
            esc(key), num(latestValues[key], 4),
        ]);
        const portfolio = Array.isArray(result.portfolio)
            ? result.portfolio as Array<Record<string, any>> : [];
        const curve = this.signalCurveSvg(portfolio);
        const bounds = (result.split_bounds || []) as Array<
            Record<string, any>>;
        const boundHtml = bounds.map((item) => `<span>${
            esc(item.name || '')} <b>${
            esc(item.start || '—')} → ${esc(item.end || '—')}</b>
            （${num(item.n_dates, 0)} 根 · purge ${num(item.purge, 0)}）</span>`)
            .join('');
        box.innerHTML = `
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>Signal 判定 ${badge} <span class="desk-muted">${
                    esc(result.name || '')} · ${esc(result.mode || '')} · 方向 ${
                    num(result.direction, 0)}</span></h3>
                <div class="desk-suite-kv">
                    <span>验证切分 <b>${esc(verdict.split || '—')}</b></span>
                    <span>Rank IC <b>${num(summary.rank_ic_mean, 4)}</b></span>
                    <span>Rank ICIR <b>${num(summary.rank_icir, 3)}</b></span>
                    <span>IC <b>${num(summary.ic_mean, 4)}</b></span>
                    <span>单调性 <b>${num(verdict.monotonicity, 3)}</b></span>
                    <span>多空均值 <b>${num(summary.long_short_mean, 4)}</b></span>
                    <span>多空夏普 <b>${num(summary.long_short_sharpe, 3)}</b></span>
                    <span>多空回撤 <b>${num(summary.long_short_max_drawdown, 4)}</b></span>
                    <span>换手 <b>${num(summary.turnover_mean, 3)}</b></span>
                    <span>成本 <b>${num(summary.cost_total, 5)}</b></span>
                </div>
                ${reasons ? `<div class="desk-suite-hint">${reasons}</div>`
                    : '<div class="desk-suite-hint">Rank IC / ICIR / 单调性均达标 ✓</div>'}
                ${curve ? `<h3 style="margin-top:12px">多空净值（最近 500 期）</h3>${curve}` : ''}
            </section>
            <section class="desk-suite-card">
                <h3>训练 / 验证 / 测试 <span class="desk-muted">切分处按 h purge</span></h3>
                <div class="desk-suite-kv">${boundHtml}</div>
                ${table(['切分', '日期数', 'Rank IC', 'Rank ICIR', 'IC', 'ICIR',
                    'IC&gt;0', '多空均值', '多空夏普', '多空回撤', '换手'],
                    splitRows)}
                <h3 style="margin-top:12px">分位组未来收益</h3>
                ${table(['切分', ...groupNames], groupRows, '样本不足')}
            </section>
        </div>
        <section class="desk-suite-card">
            <h3>因子权重 / 最新信号 <span class="desk-muted">${
                result.snapshot_id ? `快照 ${esc(result.snapshot_id)}` : '未发布快照'}${
                result.ledger_run_id ? ` · 台账 ${esc(result.ledger_run_id)}` : ''}</span></h3>
            ${weightRows.length ? table(
                ['因子', '权重', '训练 Rank IC', '训练 Rank ICIR', '样本'],
                weightRows) : ''}
            <div class="desk-suite-kv">
                <span>最新日期 <b>${esc(latest.date || '—')}</b></span>
                <span>多头 <b>${esc((latest.long || []).join(', ') || '—')}</b></span>
                <span>空头 <b>${esc((latest.short || []).join(', ') || '—')}</b></span>
            </div>
            ${latestRows.length ? table(['标的', '最新因子值'], latestRows) : ''}
            <div class="desk-suite-hint">因子值：${
                esc(result.values_file || '')} · 组合：${
                esc(result.portfolio_file || '')} · 分组：${
                esc(result.groups_file || '')}</div>
        </section>`;
    }

    private renderFactorCombine(): void {
        const box = this.element.querySelector('#lab-fc-combine-out');
        if (!box) return;
        const result = (this.data.factorCombine || {}) as
            Record<string, any>;
        if (!result.weights) {
            box.innerHTML = '';
            return;
        }
        const weights = (result.weights || {}) as Record<string, number>;
        const ics = (result.factor_ics || {}) as Record<string, any>;
        const rows = Object.keys(weights).map((name) => {
            const info = (ics[name] || {}) as Record<string, any>;
            return [esc(name), num(weights[name], 4),
                num(info.ic_mean, 4), num(info.icir, 3)];
        });
        const summary = (result.summary || {}) as Record<string, any>;
        const oos = (result.oos_summary || {}) as Record<string, any>;
        const model = (result.model || {}) as Record<string, any>;
        const modelLine = model.kind
            ? `<div class="desk-suite-hint">模型：${
                esc(model.kind)} · 训练样本 ${num(model.n_train, 0)}
                · 特征 ${num(model.n_features, 0)}</div>`
            : '';
        const decay = ((result.decay || []) as Array<Record<string, any>>)
            .map((item) => `lag${num(item.lag, 0)}=${num(item.ic, 4)}`)
            .join(' · ');
        const extraLine = decay
            ? `<div class="desk-suite-hint">IC 衰减：${esc(decay)}
               · 半衰期：${result.half_life === null ? '>5' : num(result.half_life, 0)}
               · 因子拥挤度：${num(result.crowding, 3)}</div>`
            : '';
        box.innerHTML = `<section class="desk-suite-card">
            <h3>合成因子 <span class="desk-muted">${
                esc(result.method || '')} · ${num(result.n_factors, 0)} 个因子</span></h3>
            <div class="desk-suite-kv">
                <span>全样本 IC <b>${num(summary.ic_mean, 4)}</b></span>
                <span>全样本 ICIR <b>${num(summary.icir, 3)}</b></span>
                <span>样本外 IC <b>${num(oos.ic_mean, 4)}</b></span>
                <span>样本外 ICIR <b>${num(oos.icir, 3)}</b></span>
            </div>
            ${modelLine}
            ${extraLine}
            ${table(['因子', '权重', '训练 IC', '训练 ICIR'], rows)}
            <div class="desk-suite-buttons">
                <button class="desk-tool primary"
                    data-lab-run="combined-to-portfolio">
                    带入组合回测</button>
            </div>
            <div class="desk-suite-hint">合成分数：${
                esc(result.signal_file || '')}</div>
        </section>`;
    }

    private sendFactorCorr(): void {
        const contract = this.contracts[0];
        if (!contract) {
            window.alert(p7T('先点「＋ 添加合约」选数据'));
            return;
        }
        // 相关性去重 = 用户选择的价格列 + 因子值（不是原始 KLine 列）✓
        if (!this.factors.length) {
            window.alert(p7T('先添加因子指标，再做相关性去重'));
            return;
        }
        const price = this.value('fa-price') || 'close';
        this.setStatus('lab-fa-status', '计算价格 + 因子相关性…');
        this.options.onCommand('lab_factor_corr', {
            data: this.contractSource(contract),
            factors: this.factorSpecs(),
            price,
            price_name: price,
            threshold: this.number('fa-threshold', 0.8) || 0.8,
        });
    }

    /** 工作流示例配置（把两条本地数据变成一条完整流水线 ✓） */
    private workflowTemplate(): string {
        return JSON.stringify({
            name: 'pp_l_mom',
            data: {paths: {pp2701: 'DCE_pp2701_60', l2701: 'DCE_l2701_60'}},
            label: 'Ref($close, -2) / Ref($close, -1) - 1',
            signal: 'CSRank(Ref($close, 20) / $close - 1)',
            portfolio: {topk: 1, n_drop: 1, rebalance: 60,
                        limit_threshold: 0.095},
            charts: ['ic', 'qq'],
        }, null, 2);
    }

    private fillWorkflowSample(): void {
        const box = this.element.querySelector('[data-lab="wf-config"]') as
            HTMLTextAreaElement | null;
        if (box) box.value = this.workflowTemplate();
        this.setStatus('lab-wf-run-status', '已填入示例（可改数据 / 因子）');
    }

    /** 工作流（qrun-lite）→ 指标 / 图表 / 台账 ✓ */
    private sendWorkflow(): void {
        const raw = this.value('wf-config');
        if (!raw) {
            window.alert(p7T('先填工作流配置（或点「填入示例」）'));
            return;
        }
        let config: unknown;
        try {
            config = JSON.parse(raw);
        } catch {
            window.alert(p7T('工作流配置不是合法 JSON'));
            return;
        }
        this.setStatus('lab-wf-run-status', '运行中…');
        this.options.onCommand('lab_workflow', {
            config,
            root: this.value('wf-root') || null,
            theme: this.theme,
        });
    }

    /** 组合回测（TopkDropout）→ 指标 / 图 7 / 台账 ✓ */
    private sendPortfolio(): void {
        if (!this.contracts.length) {
            window.alert(p7T('先到因子评估页添加合约'));
            return;
        }
        const data = this.analysisData(this.contracts);
        if (!data) {
            window.alert(p7T('合约数据为空'));
            return;
        }
        const limit = this.value('pf-limit');
        this.setStatus('lab-pf-status', '组合回测中…');
        const combined = (this.data.factorCombine || {}) as
            Record<string, any>;
        const factorSelect = this.input('pf-factor') as HTMLSelectElement | null;
        const factorIndexes = factorSelect
            ? Array.from(factorSelect.selectedOptions)
                .map((item) => Number(item.value))
                .filter((item) => Number.isInteger(item) && item >= 0)
            : [];
        const specs = this.factorSpecs();
        const selectedFactors = factorIndexes
            .map((index) => specs[index]).filter(Boolean);
        const payload: Record<string, unknown> = {
            data,
            factor: 'CSRank(Ref($close, 20) / $close - 1)',
            topk: this.number('pf-topk', 3),
            bottomk: this.number('pf-bottomk', 1),
            long_short: this.checked('pf-longshort'),
            max_weight: Number(this.value('pf-maxweight')) || 0,
            min_volume: Number(this.value('pf-minvolume')) || 0,
            capacity_participation: Number(this.value('pf-participation')) || 0.1,
            capital: Number(this.value('pf-capital')) || 0,
            n_drop: this.number('pf-ndrop', 1),
            rebalance: this.number('pf-rebalance', 1),
            open_cost: Number(this.value('pf-open')) || 0,
            close_cost: Number(this.value('pf-close')) || 0,
            limit_threshold: limit === '' ? null : Number(limit),
            periods: Number(this.value('pf-periods')) || 0,
            theme: this.theme,
            chart_height: 900,
        };
        if (selectedFactors.length) {
            payload.factors = selectedFactors;
        }
        if (combined.signal_file) {
            payload.signal_path = combined.signal_file;
        }
        this.options.onCommand('lab_portfolio', payload);
    }

    /** 因子页合约 / 表达式同步到组合页（不要求用户重新填路径）✓ */
    private syncPortfolioInputs(): void {
        const hints = this.element.querySelector('[data-lab="pf-contracts"]');
        if (hints) {
            hints.innerHTML = this.contracts.length
                ? this.contracts.map((item) => `<span class="desk-chip">${
                    esc(item.name)}</span>`).join('')
                : '<span class="muted">还没有合约 —— 先到因子评估添加</span>';
        }
        const select = this.input('pf-factor') as HTMLSelectElement | null;
        if (!select) return;
        const previous = select.value;
        const options = this.factors.map((factor, index) => {
            const label = factor.label + (factor.line
                ? ` · ${factor.line}` : '');
            return `<option value="${index}">${esc(label)}</option>`;
        });
        select.innerHTML = '<option value="">20 日反转（默认）</option>'
            + options.join('');
        if (previous && Array.from(select.options).some(
            (option) => option.value === previous)) {
            select.value = previous;
        } else if (this.factors.length) {
            select.options[1].selected = true;
        }
    }

    /** 面板因子图表（多合约 / 单合约都行；单合约自动跳过截面图 ✓） */
    private sendCharts(refresh: boolean): void {
        let data: Record<string, unknown>;
        if (this.contracts.length) {
            const paths: Record<string, string> = {};
            for (const contract of this.contracts) {
                paths[contract.name] = contract.path || contract.name;
            }
            data = { paths };
        } else {
            window.alert(p7T('先点「＋ 添加合约」选数据'));
            return;
        }
        const factor = this.value('fa-expr') || '';
        const rawIndex = this.value('fa-chart-factor');
        const index = rawIndex === '' ? -1 : Number(rawIndex);
        const selected = Number.isFinite(index) && index >= 0
            ? this.factors[index] : null;
        if (!factor && !selected) {
            window.alert(p7T('先在因子页选一个指标，或填因子表达式'));
            return;
        }
        const horizons = this.value('fa-horizon')
            .split(/[,，]/).map((item) => Number(item.trim()))
            .filter((item) => Number.isFinite(item) && item > 0);
        const payload: Record<string, unknown> = {
            data,
            factor,
            n_groups: this.number('fa-groups', 5),
            lag: this.number('fa-lag', 0),
            ic_window: this.number('fa-window', 60),
            theme: this.theme,
            refresh,
            horizon: horizons[0] || 1,
        };
        if (horizons.length > 1) payload.horizons = horizons;
        if (selected) {
            payload.factors = [{
                key: selected.key,
                label: selected.label,
                line: selected.line || null,
                params: selected.params,
            }];
        }
        this.setStatus('lab-charts-status', selected
            ? `生成图表：${selected.label}${selected.line
                ? ' · ' + selected.line : ''}…`
            : '生成图表中…');
        this.options.onCommand('lab_charts', payload);
    }

    private walkforwardPayload(): Record<string, unknown> | null {
        const mode = this.value('wf-mode') || 'returns';
        const payload: Record<string, unknown> = {
            mode,
            train: this.number('wf-train', 240),
            test: this.number('wf-test', 60),
            step: this.number('wf-step', 0) || null,
            mode_window: this.value('wf-window') || 'rolling',
        };
        if (mode === 'strategy') {
            const file = this.value('wf-file');
            const data = this.value('wf-data');
            if (!file || !data) return null;
            const raw = this.value('wf-params');
            if (raw) {
                try {
                    payload.params = JSON.parse(raw);
                } catch {
                    return null;
                }
            }
            payload.file = file;
            const spec = this.lastStrategySpec;
            const instruments = (spec?.instruments || {}) as
                Record<string, string>;
            if (Object.keys(instruments).length > 1) {
                payload.data_name = this.value('wf-name')
                    || Object.keys(instruments)[0];
                payload.data = instruments;
            } else {
                payload.data = {
                    [this.value('wf-name') || 'data']: this.source(data),
                };
            }
            if (this.checked('wf-optimize')) {
                const ranges = this.optimizeRowsToParams([
                    ...(this.factors[0]?.optimizeRows || []),
                    ...(this.strategyOptimizeRows || []),
                ]);
                if (Object.keys(ranges).length) {
                    payload.optimize_params = ranges;
                }
            }
        } else {
            const data = this.value('wf-returns');
            if (!data) return null;
            payload.returns = this.columnSpec(data, this.value('wf-column'));
        }
        return payload;
    }

    private sendWalkforward(): void {
        const payload = this.walkforwardPayload();
        if (!payload) {
            window.alert(p7T('WF 数据 / 参数不完整'));
            return;
        }
        this.setStatus('lab-wf-status', '运行中…');
        this.options.onCommand('lab_walkforward', payload);
    }

    // ------------------------------------------------------------ 补丁
    apply(patch: Record<string, any>): void {
        if (patch.type !== 'lab') return;
        const cmd = String(patch.cmd || '');
        const result = patch.result || {};
        if (result.error) {
            if (!this.settleDownstream(cmd)) this.hideWait();
            this.setStatus('lab-fa-status', `失败：${String(result.error)}`);
            return;
        }
        if (cmd === 'lab_columns') {
            this.data.columns = result;
            this.fillColumnSelects();
            this.setStatus('lab-fa-status',
                `列已读取：${(result.numeric || []).length} 个数值列 / `
                + `${result.rows || 0} 行`);
        } else if (cmd === 'lab_library') {
            this.data.library = result.items || this.data.library || [];
            if (result.results) this.data.libraryBatch = result.results;
            if (result.curves) this.data.libraryCurves = result.curves;
            this.renderExperiments();
        } else if (cmd === 'lab_job_start') {
            this.stopJobPolling();
            this.jobId = String(result.id || '');
            this.jobName = String(result.name || this.jobName);
            if (this.jobId) {
                this.jobId = String(result.id);
                this.jobTimer = window.setInterval(() => {
                    if (this.jobId) {
                        this.options.onCommand('lab_job_status',
                            {id: this.jobId});
                    }
                }, 600);
            }
        } else if (cmd === 'lab_job_status') {
            const status = String(result.status || '');
            if (status === 'done') {
                const name = this.jobName;
                this.stopJobPolling();
                this.hideWait();
                if (name === 'lab_downstream') {
                    const parts = (result.result || {}) as Record<string, any>;
                    this.data.overfit = parts.overfit || this.data.overfit;
                    this.data.scan = parts.scan || this.data.scan;
                    this.data.walkforward = parts.walkforward || this.data.walkforward;
                    this.renderOverfit();
                    this.renderScan();
                    this.renderWalkforward();
                    this.refreshDownstream();
                    this.requestVerdict();
                    this.setStatus('lab-fa-status', '一键跑后续完成');
                } else if (result.result) {
                    this.apply({type: 'lab', cmd: name,
                        result: result.result});
                }
            } else if (status === 'running' || status === 'cancelling') {
                if (this.reducedMotion()) {
                    const progress = Number(result.progress) || 0;
                    const stage = String(result.stage || '后台任务');
                    this.updateStaticCancel(stage, progress);
                    this.setStatus('lab-fa-status',
                        `${stage} ${progress}%`);
                } else {
                    this.setWaitProgress(Number(result.progress) || 0,
                        String(result.stage || ''));
                }
            } else if (status === 'failed' || status === 'cancelled') {
                this.stopJobPolling();
                this.hideWait();
                this.setStatus('lab-fa-status', status === 'cancelled'
                    ? '后台任务已取消'
                    : `后台任务失败${result.stage
                        ? `（${String(result.stage)}）` : ''}：${
                        String(result.error || '')}`);
            }
        } else if (cmd === 'lab_job_cancel') {
            this.setStatus('lab-fa-status', '已请求取消后台任务');
        } else if (cmd === 'lab_job_queue') {
            this.data.queue = result;
            const config = (result.config || {}) as Record<string, any>;
            this.setStatus('lab-q-status',
                `运行 ${num(config.running, 0)} / ${
                    num(config.max_concurrent, 0)} · 排队 ${
                    num(config.queued, 0)} · 中断 ${
                    num(config.interrupted, 0)} · 内存 ${
                    num(config.running_memory_mb, 1)}/${
                    num(config.memory_budget_mb, 0)} MB`);
            this.renderQueue();
            if (this.tab === 'queue') this.startQueuePolling();
        } else if (cmd === 'lab_contract_info') {
            const index = this.pendingContractIndex;
            this.pendingContractIndex = -1;
            const contract = this.contracts[index];
            if (contract) {
                const key = String(contract.path || contract.name || '');
                this.contractInfoCache[key] = result;
                this.openContractSettings(index);
            }
        } else if (cmd === 'lab_roll') {
            this.contracts.push({
                name: String(result.name
                    || `continuous_${String(result.key || '')}`),
                label: '连续合约', path: String(result.path || ''),
                source: '连续', rows: Number(result.rows) || 0,
                margin_rate: 0.05, fixed_commission: 0,
                percent_commission: 0, tick_commission: 0,
            });
            this.renderContractSelection();
            this.setStatus('lab-fa-status',
                `连续合约已加入：${result.rows || 0} 根`);
        } else if (cmd === 'lab_local_data') {
            this.applyLocalData(result);
        } else if (cmd === 'lab_local_tdx') {
            this.applyLocalTdx(result);
        } else if (cmd === 'lab_indicator_catalog') {
            this.applyFactorCatalog(result);
        } else if (cmd === 'lab_indicator_probe') {
            this.applyFactorProbe(result);
        } else if (cmd === 'lab_analyze') {
            if (this.mergeAnalysisNext) {
                this.mergeAnalysis(result);
                this.mergeAnalysisNext = false;
            } else {
                this.data.analysis = result;
                // 新一轮分析默认显示全部分层，避免上次「最优 2 条」残留 ✓
                this.summaryTopN = 0;
            }
            this.setStatus('lab-fa-status',
                `完成：${((result.factors || []) as unknown[]).length} 份报告 · `
                + `${((result.charts || []) as unknown[]).length} 组图表`);
            try {
                this.renderAnalysis();
            } catch (error) {
                console.warn('renderAnalysis failed', error);
                this.setStatus('lab-fa-status', `报告渲染失败：${String(error)}`);
            }
            try {
                this.renderAnalysisFilters();
                this.requestSummary();
                this.renderAnalysisCharts();
            } catch (error) {
                console.warn('renderAnalysisCharts failed', error);
                // 兜底：至少把后端返回的图表全部显示出来 ✓
                this.data.charts = {mode: 'analysis', groups: result.charts || []};
                try { this.renderCharts(); } catch { /* ignore */ }
                this.setStatus('lab-fa-status', `图表筛选失败：${String(error)}`);
            }
        } else if (cmd === 'lab_summary') {
            this.data.summaryChart = result;
            this.renderSummaryChart();
        } else if (cmd === 'lab_strategy_backtest') {
            this.hideWait();
            this.data.strategyResult = result;
            if (result.spec) this.lastStrategySpec = result.spec;
            this.setStatus('lab-fa-status',
                `策略已回测：${result.metrics?.trades ?? 0} 笔交易`);
            this.renderStrategyResult();
            this.requestVerdict();
            this.options.onCommand('lab_ledger', { action: 'list' });
            this.options.onCommand('lab_snapshot', { action: 'list' });
        } else if (cmd === 'lab_optimize_options') {
            this.optimizeCatalog = result;
            if (this.pendingOptimizeOptions) {
                this.pendingOptimizeOptions = false;
                this.openOptimizeOptions();
            }
        } else if (cmd === 'lab_strategy_optimize') {
            this.hideWait();
            this.data.strategyOptimize = result;
            this.setStatus('lab-fa-status',
                `参数优化完成：${JSON.stringify(result.params || {})}`);
            this.renderStrategyResult();
        } else if (cmd === 'lab_accounts') {
            this.data.accounts = result.items || [];
            if (Array.isArray(result.history)) {
                this.data.accountHistory = result.history;
            }
            const select = this.input('pf-account') as HTMLSelectElement | null;
            if (select) {
                select.innerHTML = '<option value="">当前账户</option>'
                    + ((result.items || []) as Array<Record<string, any>>)
                        .map((item) => `<option value="${esc(item.key)}">${
                            esc(item.label || item.key)}</option>`)
                        .join('');
                try {
                    const saved = window.localStorage.getItem(
                        'minibt.lab.account') || '';
                    if (saved && Array.from(select.options).some(
                        (option) => option.value === saved)) {
                        select.value = saved;
                    }
                } catch { /* ignore */ }
            }
        } else if (cmd === 'lab_account_capital') {
            this.data.accountCapital = result;
            this.recordAccountHistory(result);
            const value = result.balance ?? result.available;
            if (value !== null && value !== undefined) {
                const input = this.input('pf-capital') as HTMLInputElement | null;
                if (input) input.value = String(Math.round(Number(value)));
                this.setStatus('lab-pf-status',
                    `账户资金：${num(value, 0)}（${result.label || ''}）`);
            } else {
                this.setStatus('lab-pf-status', '账户暂无资金数据');
            }
        } else if (cmd === 'lab_signal') {
            this.data.signal = result;
            this.setStatus('lab-fa-status',
                `最新信号：${result.advice || '—'}`);
            this.renderSignal();
        } else if (cmd === 'lab_verdict') {
            this.data.verdict = result;
            this.refreshDownstream();
        } else if (cmd === 'lab_factor') {
            this.data.factor = result;
            const count = ((result.factors || []) as unknown[]).length || 1;
            this.setStatus('lab-fa-status', count > 1
                ? `完成：${count} 个因子（多因子）`
                : `完成：${result.name || ''} ${result.summary?.passed
                    ? '有效 ✓' : '无效 ✗'}`);
            this.renderFactor();
        } else if (cmd === 'lab_factor_combine') {
            this.data.factorCombine = result;
            this.setStatus('lab-fc-combine-status',
                `合成完成：样本外 IC ${num(result.oos_summary?.ic_mean, 4)}`);
            this.renderFactorCombine();
        } else if (cmd === 'lab_signal_study') {
            this.data.signalStudy = result;
            const testSplit = (result.splits || {}).test || result.summary || {};
            this.setStatus('lab-sg-status',
                `完成：${result.mode || ''} · 测试 Rank IC ${
                    num(testSplit.rank_ic_mean, 4)} · ${
                    result.verdict?.passed ? '通过' : '未通过'}`);
            this.renderSignalStudy();
        } else if (cmd === 'lab_factor_corr') {
            this.data.factorCorr = result;
            this.renderFactorCorr();
        } else if (cmd === 'lab_workflow') {
            this.data.workflow = result;
            this.setStatus('lab-wf-run-status',
                `完成：${((result.charts || []) as unknown[]).length} 张图 · `
                + `台账 ${result.ledger_run_id || '—'}`);
            this.renderWorkflow();
        } else if (cmd === 'lab_portfolio') {
            this.data.portfolio = result;
            this.setStatus('lab-pf-status',
                `完成：年化 ${num(result.metrics?.annual_return, 3)} · `
                + `回撤 ${num(result.metrics?.max_drawdown, 3)}`);
            this.renderPortfolio();
        } else if (cmd === 'lab_charts') {
            this.data.charts = result;
            const groups = Array.isArray(result.groups)
                ? result.groups as Array<Record<string, any>>
                : [{ horizon: result.horizon, ...result }];
            const total = groups.reduce((sum, group) =>
                sum + ((group.charts || []) as unknown[]).length, 0);
            this.setStatus('lab-charts-status',
                `已生成 ${total} 张（${groups.length > 1
                    ? `${groups.length} 组持有期` : result.mode || ''}）`);
            this.renderCharts();
        } else if (cmd === 'lab_walkforward') {
            this.data.walkforward = result;
            this.setStatus('lab-wf-status',
                `完成：${result.summary?.n_windows || 0} 个窗口`);
            this.renderWalkforward();
            this.refreshDownstream();
            this.requestVerdict();
            this.settleDownstream(cmd);
        } else if (cmd === 'lab_overfit') {
            this.data.overfit = result;
            this.setStatus('lab-of-status', `完成：${result.n_obs || 0} 个样本`);
            this.renderOverfit();
            this.refreshDownstream();
            this.requestVerdict();
            this.settleDownstream(cmd);
        } else if (cmd === 'lab_scan') {
            this.data.scan = result;
            if (result.cell) {
                this.scanCellIndex = Number(result.cell.index);
            } else if (!result.grid) {
                this.scanCellIndex = -1;
            }
            this.setStatus('lab-sc-status', `完成：${result.n_rows || 0} 组参数`);
            this.renderScan();
            this.refreshDownstream();
            this.requestVerdict();
            this.settleDownstream(cmd);
        } else if (cmd === 'lab_wizard') {
            if (result.stage) {
                // advance：把最新的五阶段状态一起带回来了 ✓
                this.data.wizard = result.status || this.data.wizard;
                this.setStatus('lab-wz-status', result.ok
                    ? `${result.label || result.stage}阶段通过 ✓`
                    : `${result.label || result.stage}未通过 ✗`);
            } else if (result.rows) {
                this.data.risk = result;
                this.setStatus('lab-wz-status',
                    `风险预算表已生成：${String(result.path || '').split(/[\\/]/).pop()}`);
            } else {
                this.data.wizard = result;
                this.setStatus('lab-wz-status', '已刷新');
            }
            this.renderWizard();
            this.renderExperiments();
        } else if (cmd === 'lab_pipeline') {
            this.data.pipeline = result;
            this.setStatus('lab-pl-status',
                result.action === 'reset' ? '已重置' : '已刷新');
            this.renderPipeline();
            this.renderExperiments();
        } else if (cmd === 'lab_allocation') {
            this.data.allocation = result;
            const text = `完成：年化 ${num(result.metrics?.annual_return, 3)}`;
            this.setStatus('lab-exp-alloc-status', text);
            this.setStatus('lab-alloc-status', text);
            this.renderAllocation();
            this.renderExperiments();
        } else if (cmd === 'lab_candidates') {
            this.data.candidates = result.candidates || [];
            if (result.action === 'report' && result.html) {
                this.printHtml(String(result.html));
                this.setStatus('lab-exp-template-status',
                    `检查单已生成：${result.path || ''}`);
            } else {
                this.setStatus('lab-exp-template-status',
                    `发布候选：${this.data.candidates.length} 个`);
            }
            this.renderExperiments();
        } else if (cmd === 'lab_templates') {
            if (result.templates) {
                this.data.templates = result.templates;
                const select = this.input('exp-template') as HTMLSelectElement | null;
                if (select) {
                    select.innerHTML = (result.templates as Array<
                        Record<string, any>>).map((item) =>
                        `<option value="${esc(item.id)}">${
                            esc(item.name)}</option>`).join('')
                        || '<option value="">（还没有模板）</option>';
                }
                const rollSelect = this.input('roll-template') as HTMLSelectElement | null;
                if (rollSelect) {
                    rollSelect.innerHTML = '<option value="">（无）</option>'
                        + (result.templates as Array<Record<string, any>>)
                            .filter((item) => item.kind === 'roll')
                            .map((item) => `<option value="${esc(item.id)}">${
                                item.is_default ? '★ ' : ''}${
                                esc(item.name)}</option>`).join('');
                    try {
                        const def = (result.templates as Array<
                            Record<string, any>>).find((item) =>
                            item.kind === 'roll' && item.is_default);
                        const saved = window.localStorage.getItem(
                            'minibt.lab.roll_template') || '';
                        if (def) {
                            rollSelect.value = String(def.id);
                        } else if (saved && Array.from(rollSelect.options).some(
                            (option) => option.value === saved)) {
                            rollSelect.value = saved;
                        }
                    } catch { /* ignore */ }
                }
                const budgetSelect = this.input('budget-template') as HTMLSelectElement | null;
                if (budgetSelect) {
                    budgetSelect.innerHTML = '<option value="">（无）</option>'
                        + (result.templates as Array<Record<string, any>>)
                            .filter((item) => item.kind === 'risk_budget')
                            .map((item) => `<option value="${esc(item.id)}">${
                                esc(item.name)}</option>`).join('');
                }
                this.setStatus('lab-exp-template-status',
                    `模板已更新：${(result.templates as unknown[]).length} 个`);
            } else {
                this.setStatus('lab-exp-template-status', '模板已保存');
                this.options.onCommand('lab_templates', { action: 'list' });
        this.options.onCommand('lab_candidates', { action: 'list' });
        this.options.onCommand('lab_library', { action: 'list' });
            }
            this.renderExperiments();
        } else if (cmd === 'lab_gpg') {
            if (this.gpgProgressTimer !== null) {
                this.stopGpgProgress();
                this.hideWait();
            }
            if (typeof result.log === 'string') {
                this.gpgLog = result.log;
                this.updateGpgLogView();
            }
            if (result.cancel_log_level
                && (result.cancel_log_level === 'INFO'
                    || result.cancel_log_level === 'WARN'
                    || result.cancel_log_level === 'ERROR')) {
                this.gpgEnvLevel = result.cancel_log_level;
                this.gpgEnvLevelFromEnv = Boolean(
                    result.cancel_log_level_env);
                try {
                    if (this.gpgUseEnvLevel
                        || !window.localStorage.getItem(
                            'minibt.lab.gpg_cancel_log_level')) {
                        this.gpgCancelLogLevel =
                            result.cancel_log_level;
                    }
                } catch { /* ignore */ }
                this.renderPortfolio();
            }
            if (Array.isArray(result.backups)) {
                this.gpgBackups = result.backups;
                this.renderPortfolio();
            }
            if (Array.isArray(result.keys)) {
                this.gpgKeys = result.keys;
                if (!this.gpgKey && this.gpgKeys.length) {
                    this.gpgKey = String(this.gpgKeys[0].key || '');
                }
                this.renderPortfolio();
            }
            if (result.ok && result.action === 'generate_key') {
                this.hideWait();
                this.setStatus('lab-pf-status', 'GPG 密钥已生成');
            }
            if (result.ok && result.action === 'restore_backup') {
                const key = result.restored || (result.keys || [])[0] || {};
                if (key.key) {
                    this.gpgKey = String(key.key);
                    this.gpgHighlightKey = String(key.key);
                    this.gpgHighlightFading = false;
                    if (this.gpgHighlightTimer !== null) {
                        window.clearTimeout(this.gpgHighlightTimer);
                    }
                    this.gpgHighlightTimer = window.setTimeout(() => {
                        if (this.reducedMotion()) {
                            this.gpgHighlightKey = '';
                            this.gpgHighlightFading = false;
                            this.gpgHighlightTimer = null;
                            this.renderPortfolio();
                            return;
                        }
                        this.gpgHighlightFading = true;
                        this.renderPortfolio();
                        this.gpgHighlightTimer = window.setTimeout(() => {
                            this.gpgHighlightKey = '';
                            this.gpgHighlightFading = false;
                            this.gpgHighlightTimer = null;
                            this.renderPortfolio();
                        }, 1000);
                    }, Math.max(500, this.gpgHighlightMs));
                }
                this.setStatus('lab-pf-status',
                    `GPG 备份已恢复 · 指纹 ${String(
                        key.fingerprint || key.key || '—')}`);
                this.renderPortfolio();
            }
            if (result.ok && result.action === 'delete_key') {
                this.hideWait();
                this.setStatus('lab-pf-status', 'GPG 密钥已删除');
                if (result.backup) {
                    const name = `gpg_backup_${this.gpgKey || 'key'}.asc`;
                    const download = (): boolean => this.saveTextFile(
                        String(result.backup), name, 'application/pgp-keys');
                    let ok = download();
                    if (!ok && window.confirm(p7T('备份下载失败，是否重试？'))) {
                        ok = download();
                    }
                    if (ok) {
                        window.alert(p7T(`GPG 备份已下载：${name}`));
                    } else {
                        const hint = result.backup_path
                            ? `
本地备份：${String(result.backup_path)}`
                            : '';
                        window.alert(p7T('GPG 备份下载失败，密钥已删除；'
                            + '请检查浏览器下载权限' + hint));
                    }
                }
            }
            if (result.zip_base64) {
                const binary = atob(String(result.zip_base64));
                const bytes = new Uint8Array(binary.length);
                for (let index = 0; index < binary.length; index += 1) {
                    bytes[index] = binary.charCodeAt(index);
                }
                const blob = new Blob([bytes], {type: 'application/zip'});
                const link = document.createElement('a');
                link.href = URL.createObjectURL(blob);
                link.download = 'account_equity_gpg.zip';
                link.click();
                URL.revokeObjectURL(link.href);
                this.setStatus('lab-pf-status', result.verified
                    ? 'GPG ZIP 已生成，签名校验通过'
                    : 'GPG ZIP 已生成，但签名校验失败');
            }
        } else if (cmd === 'lab_report') {
            this.data.report = result;
            this.setStatus('lab-exp-template-status',
                `报告已生成：${result.path || ''}`);
            this.renderExperiments();
        } else if (cmd === 'lab_reproduce') {
            this.hideWait();
            this.data.reproduced = result;
            this.setStatus('lab-exp-status',
                result.ok ? '实验复现完成' : '实验无法复现');
            this.renderExperiments();
        } else if (cmd === 'lab_notebook') {
            const action = String(result.action || '');
            if (action === 'list') {
                this.data.notebookList = result.items || [];
                this.renderNotebook();
            } else if (action === 'get') {
                this.notebookDraft = result.notebook || null;
                this.notebookRun = null;
                this.setStatus('lab-nb-status',
                    `已打开：${result.notebook?.name || ''}`);
                this.renderNotebook();
            } else if (action === 'save') {
                this.notebookDraft = result.notebook || this.notebookDraft;
                this.data.notebookList = result.items || [];
                this.setStatus('lab-nb-status',
                    `已保存：${result.notebook?.id || ''}`);
                this.renderNotebook();
            } else if (action === 'delete') {
                this.data.notebookList = result.items || [];
                if (this.notebookDraft?.id === result.deleted) {
                    this.notebookDraft = null;
                }
                this.setStatus('lab-nb-status', 'Notebook 已删除');
                this.renderNotebook();
            } else if (action === 'bind') {
                this.notebookDraft = result.notebook || this.notebookDraft;
                this.data.notebookList = result.items
                    || this.data.notebookList;
                this.notebookRun = result.run || null;
                this.setStatus('lab-nb-status',
                    `已绑定：${result.run?.run_id
                        || result.run?.version_id || ''}`);
                this.renderNotebook();
            } else if (action === 'run') {
                const cellId = String(result.cell_id || '');
                const output = (result.output || {}) as Record<string, any>;
                if (this.notebookDraft && cellId) {
                    const cells = (this.notebookDraft.cells || []) as Array<
                        Record<string, any>>;
                    const cell = cells.find((item) =>
                        String(item.id) === cellId);
                    if (cell) cell.output = output;
                }
                this.setStatus('lab-nb-status', output.ok
                    ? `Cell 运行完成 · ${num(output.duration_ms, 0)} ms`
                    : `Cell 运行失败：${String(output.error || '')}`);
                this.renderNotebook();
            } else if (action === 'extract') {
                this.data.notebookExtract = result;
                this.setStatus('lab-nb-status',
                    `已保存${result.kind === 'strategy' ? '策略' : '指标'}：${
                        result.path || result.name || ''}`);
                this.renderNotebook();
            } else {
                this.renderNotebook();
            }
        } else if (cmd === 'lab_apply_run') {
            this.data.applied = result;
            if (result.spec && typeof result.spec === 'object') {
                this.lastStrategySpec = result.spec;
                this.renderContext();
            }
            const files = (result.files || []) as unknown[];
            const conflicts = (result.conflicts || []) as unknown[];
            const write = (result.write || null) as
                Record<string, any> | null;
            this.setStatus('lab-exp-status', write
                ? `已写入 ${((write.written || []) as unknown[]).length}
                   个文件 · 冲突跳过 ${
                       ((write.conflicts_untouched || []) as unknown[]).length}`
                    .replace(/\s+/g, ' ')
                : `Apply run 就绪：${result.mode || ''} · ${
                    files.length} 个文件 · 冲突 ${conflicts.length}`);
            this.renderApplied();
        } else if (cmd === 'lab_batch') {
            this.hideWait();
            this.data.batch = result;
            this.setStatus('lab-exp-batch-status',
                `批量实验完成：${result.n || 0} 组`);
            this.options.onCommand('lab_ledger', { action: 'list' });
            this.renderExperiments();
        } else if (cmd === 'lab_ledger') {
            if (result.action === 'compare') {
                this.data.experimentCompare = result;
                this.setStatus('lab-exp-status',
                    '实验对比完成');
            } else {
                this.data.ledger = result;
                this.renderLedger();
                this.renderAllocation();
            }
            this.renderExperiments();
        } else if (cmd === 'lab_snapshot') {
            if (Array.isArray(result.items)) {
                this.data.snapshots = result.items;
                this.setStatus('lab-exp-status',
                    `研究快照：${(result.items as unknown[]).length} 个`);
                this.renderExperiments();
            }
        } else if (cmd === 'lab') {
            this.data.endpoints = result.endpoints || [];
            this.data.dataNames = result.data_names || this.data.dataNames;
            this.fillDataNames();
        }
    }

    private fillDataNames(): void {
        const list = this.element.querySelector('#lab-data-names');
        if (list) {
            list.innerHTML = ((this.data.dataNames || []) as string[])
                .map((name) =>
                    `<option value="${esc(name)}"></option>`).join('');
        }
        const hint = this.element.querySelector('#lab-root-hint');
        if (hint) {
            const count = ((this.data.endpoints || []) as unknown[]).length;
            hint.textContent = count ? `后端 ${count} 个端点` : '';
        }
    }

    // ------------------------------------------------------------ 渲染：工作流
    private renderWorkflow(): void {
        const box = this.element.querySelector('#lab-wf-run-out');
        if (!box) return;
        const result = (this.data.workflow || {}) as Record<string, any>;
        const summary = (result.summary || {}) as Record<string, any>;
        const metrics = (result.metrics || summary.metrics || {}) as
            Record<string, any>;
        if (!result.key) {
            box.innerHTML = '';
            return;
        }
        const cards: Array<[string, string]> = [
            ['年化收益', num(metrics.annual_return, 4)],
            ['夏普', num(metrics.sharpe, 3)],
            ['最大回撤', num(metrics.max_drawdown, 4)],
            ['信息比率', num(metrics.information_ratio, 3)],
            ['IC 均值', num(metrics.ic_mean, 4)],
            ['换手', num(metrics.turnover_mean, 3)],
            ['成本合计', num(metrics.cost_total, 4)],
            ['天数', num(metrics.n_days, 0)],
        ];
        if (metrics.wf_oos_sharpe !== undefined) {
            cards.push(['WF 样本外夏普', num(metrics.wf_oos_sharpe, 3)]);
        }
        const charts = (result.charts || []) as Array<Record<string, any>>;
        const fileMode = window.location.protocol === 'file:';
        const frames = charts.map((item) => {
            const source = fileMode
                ? `file:///${String(item.file || '').replace(/\\/g, '/')}`
                : String(item.url || '');
            return `<figure class="lab-chart">
                <figcaption>${esc(item.title || item.key)}</figcaption>
                <iframe src="${esc(source)}" loading="lazy"></iframe>
            </figure>`;
        }).join('');
        box.innerHTML = `
        <section class="desk-suite-card">
            <h3>工作流结果 <span class="desk-muted">${
                esc(summary.name || result.key)}</span></h3>
            <div class="desk-suite-kv">${cards.map(([label, value]) =>
                `<span>${esc(label)} <b>${esc(value)}</b></span>`).join('')}</div>
            <div class="desk-suite-kv">
                <span>模式 <b>${esc(summary.mode || '')}</b></span>
                <span>预测段 <b>${esc(summary.predict_target || '—')}</b></span>
                <span>台账 <b>${esc(result.ledger_run_id || '—')}</b></span>
            </div>
            <div class="desk-suite-kv">
                ${summary.optimize
                    ? `<span>最优参数 <b>${esc(JSON.stringify(
                        summary.optimize.best || {}))}</b></span>`
                    : ''}
                ${summary.walk_forward
                    ? `<span>WF 窗口 <b>${num(
                        summary.walk_forward.n_windows, 0)}</b></span>
                       <span>WF 样本外 <b>${num(
                        summary.walk_forward.sharpe, 3)}</b></span>`
                    : ''}
                ${summary.allocation
                    ? `<span>多策略 <b>${esc(
                        summary.allocation.method || '')}</b></span>`
                    : ''}
                ${summary.rl
                    ? `<span>RL <b>${esc(summary.rl.mode || '')}</b></span>`
                    : ''}
            </div>
            <div class="desk-suite-hint">
                输出：${esc(result.output || '')}
            </div>
        </section>
        <section class="desk-suite-card">
            <h3>图表 <span class="desk-muted">${
                (charts || []).length} 张</span></h3>
            <div class="lab-chart-grid">${frames}</div>
        </section>`;
    }

    // ------------------------------------------------------------ 渲染：组合回测
    private renderPortfolio(): void {
        const box = this.element.querySelector('#lab-pf-out');
        if (!box) return;
        const result = (this.data.portfolio || {}) as Record<string, any>;
        const metrics = (result.metrics || {}) as Record<string, any>;
        if (!((this.data.accountHistory || []) as unknown[]).length) {
            try {
                const raw = window.localStorage.getItem(
                    'minibt.lab.account_history') || '';
                const saved = raw ? JSON.parse(raw) : [];
                if (Array.isArray(saved)) this.data.accountHistory = saved;
            } catch { /* ignore */ }
        }
        if (!result.key) {
            box.innerHTML = '';
            return;
        }
        const cards: Array<[string, string]> = [
            ['净收益', num(metrics.net_return, 4)],
            ['毛收益', num(metrics.gross_return, 4)],
            ['年化收益', num(metrics.annual_return, 4)],
            ['夏普', num(metrics.sharpe, 3)],
            ['最大回撤', num(metrics.max_drawdown, 4)],
            ['信息比率', num(metrics.information_ratio, 3)],
            ['基准收益', num(metrics.bench_return, 4)],
            ['超额收益', num(metrics.excess_return, 4)],
            ['平均换手', num(metrics.turnover_mean, 3)],
            ['成本合计', num(metrics.cost_total, 4)],
            ['日胜率', num(metrics.win_rate, 3)],
            ['平均持仓', num(metrics.avg_positions, 1)],
            ['最大权重', num(metrics.max_weight, 3)],
            ['估算容量', num(metrics.capacity_total, 0)],
            ['交易日', num(metrics.n_days, 0)],
        ];
        const summary = (result.summary || {}) as Record<string, any>;
        const config = (summary.config || {}) as Record<string, any>;
        const files = ((result.files || {}).csv || []) as string[];
        const attribution = ((result.attribution || summary.attribution || [])
            ) as Array<Record<string, any>>;
        const attributionRows = attribution.map((row) => [
            esc(row.instrument || ''),
            num(row.contribution, 5),
            num(row.avg_weight, 3),
        ]);
        const risk = (result.risk || {}) as Record<string, any>;
        const monthlyRows = ((risk.monthly || []) as Array<
            Record<string, any>>).map((row) => [
            esc(row.period || ''), num(row.net, 4), num(row.bench, 4),
            num(row.excess, 4), num(row.cost, 4),
        ]);
        const drawdownRows = ((risk.drawdowns || []) as Array<
            Record<string, any>>).map((row) => [
            esc(row.date || ''), num(row.drawdown, 4),
        ]);
        const charts = (result.charts || []) as Array<Record<string, any>>;
        const fileMode = window.location.protocol === 'file:';
        const chartHeight = 900;
        const frames = charts.map((item) => {
            const source = fileMode
                ? `file:///${String(item.file || '').replace(/\\/g, '/')}`
                : String(item.url || '');
            return `<figure class="lab-chart">
                <figcaption>${esc(item.title || item.key)}</figcaption>
                <iframe src="${esc(source)}" loading="lazy"
                    style="height:${chartHeight}px"></iframe>
            </figure>`;
        }).join('');
        box.innerHTML = `
        <section class="desk-suite-card">
            <h3>回测结果 <span class="desk-muted">${esc(result.key || '')}</span></h3>
            <div class="desk-suite-kv">${cards.map(([label, value]) =>
                `<span>${esc(label)} <b>${esc(value)}</b></span>`).join('')}</div>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-lab-run="pf-print">打印 / 导出 PDF</button>
            </div>
            <div class="desk-suite-kv">
                <span>因子 <b>${esc(summary.factor || '')}</b></span>
                <span>topk / n_drop <b>${num(config.topk, 0)} / ${
                    num(config.n_drop, 0)}</b></span>
                <span>台账 <b>${esc(result.ledger_run_id || '—')}</b></span>
            </div>
            <div class="desk-suite-hint">
                CSV：${files.map((item) => esc(
                    String(item).split(/[\\/]/).pop())).join(' · ')
                    || '—'}
            </div>
        </section>
        <section class="desk-suite-card">
            <h3>收益归因 <span class="desk-muted">权重 × 标的收益贡献</span></h3>
            ${table(['合约', '收益贡献', '平均权重'], attributionRows,
                '没有持仓归因（可能没有交易）')}
        </section>
        <section class="desk-suite-card">
            <h3>风险归因 <span class="desk-muted">月度 / 回撤</span></h3>
            ${table(['月份', '净收益', '基准', '超额', '成本'], monthlyRows,
                '没有月度数据')}
            ${table(['日期', '回撤'], drawdownRows, '没有回撤数据')}
        </section>
        ${((result.session_stats || summary.session_stats || []) as Array<
            Record<string, any>>).length
            ? `<section class="desk-suite-card">
                <h3>时段收益 <span class="desk-muted">夜盘 / 日盘</span></h3>
                ${table(['时段', '点数', '区间收益', '均值', '波动', '胜率'],
                    ((result.session_stats || summary.session_stats || []) as
                        Array<Record<string, any>>).map((row) => [
                        esc(row.session || ''), num(row.count, 0),
                        num(row.total_return, 4), num(row.mean, 6),
                        num(row.volatility, 6), num(row.win_rate, 3)]))}
                ${((result.session_by_instrument
                    || summary.session_by_instrument || []) as Array<
                    Record<string, any>>).length
                    ? table(['品种', '时段', '点数', '区间收益', '胜率'],
                        ((result.session_by_instrument
                            || summary.session_by_instrument || []) as Array<
                            Record<string, any>>).map((row) => [
                            esc(row.instrument || ''), esc(row.session || ''),
                            num(row.count, 0), num(row.total_return, 4),
                            num(row.win_rate, 3)]))
                    : ''}
                ${this.sessionMonthlyHeatmap(
                    (result.session_monthly
                        || summary.session_monthly || []) as Array<
                        Record<string, any>>)}
            </section>` : ''}
        ${((this.data.accountCapital || {}).accounts || []).length
            ? `<section class="desk-suite-card">
                <h3>账户资金明细 <span class="desk-muted">${
                    ((this.data.accountCapital || {}).accounts || []).length} 个账户</span></h3>
                ${table(['账户', '权益', '可用'],
                    (((this.data.accountCapital || {}).accounts || []) as Array<
                        Record<string, any>>).map((row) => [
                        esc(row.label || row.key || ''),
                        num(row.balance, 2), num(row.available, 2)]))}
                ${this.libraryChart((((this.data.accountCapital || {}).accounts
                    || []) as Array<Record<string, any>>).map((row) => ({
                    name: String(row.label || row.key || ''),
                    metrics: { balance: row.balance },
                })), 'balance', '账户权益对比')}
                ${this.accountHistoryFilter()}
                ${this.accountHistorySvg()}
            </section>` : ''}
        <section class="desk-suite-card">
            <h3>组合报告 <span class="desk-muted">图 7 · 7 个 pane</span></h3>
            <div class="lab-chart-grid">${frames}</div>
        </section>`;
    }

    // ------------------------------------------------------------ 渲染：因子图表
    // ------------------------------------------------------------ 渲染：合并分析
    private selectedValues(name: string): string[] {
        const box = this.element.querySelector(`[data-lab="${name}"]`);
        if (!box) return [];
        return Array.from(box.querySelectorAll<HTMLInputElement>(
            'input[type="checkbox"]'))
            .filter((input) => input.checked)
            .map((input) => String(input.value));
    }

    private fillMultiSelect(name: string, values: string[]): void {
        const box = this.element.querySelector(`[data-lab="${name}"]`);
        if (!box) return;
        const previous = new Set(Array.from(box.querySelectorAll<HTMLInputElement>(
            'input[type="checkbox"]')).filter((input) => input.checked)
            .map((input) => String(input.value)));
        const defaultFirst = name !== 'chart-horizons';
        const chosen = previous.size ? previous
            : new Set(defaultFirst ? values.slice(0, 1) : values);
        box.innerHTML = values.map((value) =>
            `<label class="inline"><input type="checkbox"
                value="${esc(value)}"${chosen.has(value) ? ' checked' : ''}>
                ${esc(value)}</label>`).join('');
    }

    private renderAnalysis(): void {
        const box = this.element.querySelector('#lab-fa-out');
        if (!box) return;
        const analysis = (this.data.analysis || {}) as Record<string, any>;
        const reports = (analysis.factors || []) as Array<Record<string, any>>;
        const rows = reports.map((report) => {
            const summary = (report.summary || {}) as Record<string, any>;
            const passed = Boolean(summary.passed);
            return [
                esc(report.name || ''),
                num(report.horizon, 0),
                esc(report.mode || ''),
                num(summary.ic_mean, 4),
                num(summary.icir, 3),
                num(summary.long_short_mean, 4),
                `<span class="desk-suite-state ${
                    passed ? 'good' : 'bad'}">${
                    passed ? '有效' : '无效'}</span>`,
            ];
        });
        const contracts = ((analysis.contracts || []) as string[]);
        box.innerHTML = `<section class="desk-suite-card">
            <h3>因子分析结果 <span class="desk-muted">${
                contracts.length > 1 ? '截面' : '时序'} · ${
                esc(analysis.price || 'close')}</span></h3>
            <div class="desk-suite-kv">
                <span>合约 <b>${esc(contracts.join(' / ') || '单文件')}</b></span>
                <span>持有期 <b>${esc(((analysis.horizons || []) as unknown[])
                    .join(', '))}</b></span>
                <span>报告 <b>${reports.length}</b></span>
            </div>
            ${table(['因子', '持有期', '模式', 'IC 均值', 'ICIR',
                     '多空均值', '判定'], rows, '分析结果为空')}
            ${reports.some((report) => {
                const summary = (report.summary || {}) as Record<string, any>;
                return summary.ic_mean === null
                    || summary.ic_mean === undefined;
            }) ? `<div class="desk-suite-hint">部分因子无法计算 IC
                （因子值为常数 / 有效样本不足）；下方图表也可能为空，
                请检查因子或更换参数后重新运行。</div>` : ''}
            <div class="desk-suite-buttons">
                <button class="desk-tool"
                        data-lab-run="strategy-config">策略 config 设置</button>
                <button class="desk-tool primary"
                        data-lab-run="strategy-backtest">生成策略并回测</button>
            </div>
        </section>`;
        if (analysis.correlation) {
            this.data.factorCorr = analysis.correlation;
            this.renderFactorCorr();
        }
    }

    private selectedFactorSpecs(): Array<Record<string, unknown>> {
        const analysis = (this.data.analysis || {}) as Record<string, any>;
        const reports = (analysis.factors || []) as Array<Record<string, any>>;
        const names: string[] = [];
        for (const report of reports) {
            const name = String(report.name || '');
            if (name && !names.includes(name)) names.push(name);
        }
        const selected = new Set(this.selectedValues('chart-factors'));
        return this.factorSpecs()
            .filter((_spec, index) => selected.has(names[index] || ''));
    }

    /** 汇总累计收益图：合约 × 因子 × 分组（默认第一合约 / 第一因子 / 5 组）✓ */
    private requestSummary(): void {
        const analysis = (this.data.analysis || {}) as Record<string, any>;
        const factors = this.selectedFactorSpecs();
        if (!factors.length) {
            this.data.summaryChart = null;
            this.renderSummaryChart();
            return;
        }
        const names = new Set(this.selectedValues('chart-contracts'));
        const contracts = this.contracts.filter(
            (contract) => names.has(contract.name));
        const data = this.analysisData(contracts);
        if (!data) return;
        const horizon = this.summaryHorizon || 1;
        this.options.onCommand('lab_summary', {
            data,
            price: analysis.price || this.analysisPrice(),
            factors,
            horizon,
            top_n: this.summaryTopN,
            n_groups: this.number('fa-groups', 5),
            theme: this.theme,
            refresh: true,
        });
    }

    private renderSummaryChart(): void {
        const box = this.element.querySelector('#lab-summary-chart');
        if (!box) return;
        const result = (this.data.summaryChart || {}) as Record<string, any>;
        if (!result.file && !result.url) {
            box.innerHTML = '';
            return;
        }
        const fileMode = window.location.protocol === 'file:';
        const source = fileMode
            ? `file:///${String(result.file || '').replace(/\\/g, '/')}`
            : String(result.url || '');
        const topOptions = ['<option value="0">全部</option>'];
        for (let index = 1; index <= 10; index += 1) {
            topOptions.push(`<option value="${index}"${
                this.summaryTopN === index ? ' selected' : ''}>${index}</option>`);
        }
        const actualGroups = (result.actual_groups || []) as number[];
        const groupNote = Number(result.top_n)
            ? ` · 仅显示前 ${result.top_n} 条`
            : (actualGroups.length
                && Number(result.n_groups)
                && actualGroups.length < Number(result.n_groups)
                ? ` · 实际 ${actualGroups.length} 组（因子有效值不足）`
                : '');
        const horizonOptions = [1, 2, 3, 5, 10].map((value) =>
            `<option value="${value}"${
                this.summaryHorizon === value ? ' selected' : ''}>${
                value}</option>`).join('');
        box.innerHTML = `<section class="desk-suite-card">
            <h3>累计收益汇总
                <span class="desk-muted">${Number(result.n_curves) || 0} 条曲线 ·
                    h=${esc(String(result.horizon ?? ''))}${groupNote}</span>
                <label class="lab-summary-control">持有期
                    <select class="lab-summary-top" data-lab="summary-horizon">
                        ${horizonOptions}
                    </select></label>
                <label class="lab-summary-control">最优分层
                    <select class="lab-summary-top" data-lab="summary-top">
                        ${topOptions.join('')}
                    </select></label></h3>
            <figure class="lab-summary-chart">
                <iframe src="${esc(source)}" loading="lazy"></iframe>
            </figure>
        </section>`;
        box.querySelector('[data-lab="summary-horizon"]')?.addEventListener(
            'change', (event) => {
                this.summaryHorizon = Number(
                    (event.target as HTMLSelectElement).value) || 1;
                this.requestSummary();
            });
        box.querySelector('[data-lab="summary-top"]')?.addEventListener(
            'change', (event) => {
                this.summaryTopN = Number(
                    (event.target as HTMLSelectElement).value) || 0;
                this.requestSummary();
            });
    }

    /** op_config 除 params 外的设置 → OptimizeConfig 字段 ✓ */
    private optimizeOptionsPayload(): Record<string, unknown> {
        const targets = String(this.optimizeOptions.target || '')
            .split(/[,，]/).map((item) => item.trim())
            .filter((item) => item !== '');
        const target = targets.length > 1 ? targets
            : (targets[0] || 'sharpe');
        const weightsText = String(this.optimizeOptions.weights || '').trim();
        let weights: number | number[] | null = null;
        if (weightsText) {
            const values = weightsText.split(/[,，]/)
                .map((item) => Number(item.trim()))
                .filter((item) => Number.isFinite(item));
            weights = values.length > 1 ? values
                : (values[0] ?? null);
        }
        return {
            target,
            method: this.optimizeOptions.method,
            weights,
            config: {
                n_trials: Number(this.optimizeOptions.n_trials) || 100,
                sampler: this.optimizeOptions.sampler,
                pruner: this.optimizeOptions.pruner,
            },
            n_jobs: Number(this.optimizeOptions.n_jobs) || 1,
        };
    }

    /** op_config 除 params 外的设置弹窗（策略级，不跟单个因子走）✓ */
    private openOptimizeOptions(): void {
        if (!this.lastStrategySpec) {
            window.alert(p7T('先生成策略'));
            return;
        }
        if (!this.optimizeCatalog) {
            this.pendingOptimizeOptions = true;
            this.setStatus('lab-fa-status', '读取 OPTTargetType / 优化器选项…');
            this.options.onCommand('lab_optimize_options', {});
            return;
        }
        this.element.querySelector('[data-lab="opt-options-mask"]')?.remove();
        const mask = document.createElement('div');
        mask.className = 'lab-opt-mask';
        mask.dataset.lab = 'opt-options-mask';
        mask.innerHTML = `<div class="lab-opt-dialog" role="dialog"
                aria-label="优化器设置">
            <div class="lab-opt-head">
                <b>优化器设置</b>
                <button class="desk-tool" data-opt-options-cancel>关闭</button>
            </div>
            <div class="desk-suite-hint">
                这里对应 OptimizeConfig 中除 params 外的字段；
                多目标时 target / weights 用逗号分隔。
            </div>
            <div class="lab-opt-form">
                <label>优化目标 target
                    <span class="lab-opt-target-row">
                        <input data-opt-target
                            value="${esc(this.optimizeOptions.target)}"
                            placeholder="sharpe 或 sharpe,max_drawdown">
                        <button class="desk-tool" data-opt-target-pick>选择目标</button>
                    </span>
                </label>
                <label>优化方法 method
                    <select data-opt-method>
                        <option value="grid"${this.optimizeOptions.method === 'grid'
                            ? ' selected' : ''}>grid（网格）</option>
                        <option value="optuna"${this.optimizeOptions.method === 'optuna'
                            ? ' selected' : ''}>optuna（贝叶斯）</option>
                    </select>
                </label>
                <label>权重 weights
                    <input data-opt-weights
                        value="${esc(this.optimizeOptions.weights)}"
                        placeholder="1,-1（可空）">
                </label>
                <label>并行线程 n_jobs
                    <input type="number" data-opt-njobs
                        value="${this.optimizeOptions.n_jobs}"
                        placeholder="1；-1 = 全部核心">
                </label>
                <label>试验次数 n_trials
                    <input type="number" data-opt-ntrials
                        value="${this.optimizeOptions.n_trials}"
                        placeholder="100">
                </label>
                <label>采样器 sampler
                    <select data-opt-sampler>
                        ${((this.optimizeCatalog?.samplers || []) as string[])
                            .map((item) => `<option value="${esc(item)}"${
                                item === this.optimizeOptions.sampler
                                    ? ' selected' : ''}>${esc(item)}</option>`)
                            .join('')}
                    </select>
                </label>
                <label>剪枝器 pruner
                    <select data-opt-pruner>
                        ${((this.optimizeCatalog?.pruners || []) as string[])
                            .map((item) => `<option value="${esc(item)}"${
                                item === this.optimizeOptions.pruner
                                    ? ' selected' : ''}>${esc(item)}</option>`)
                            .join('')}
                    </select>
                </label>
            </div>
            <div class="lab-opt-foot">
                <span class="desk-muted">保存后重新生成策略 / 信号优化生效</span>
                <button class="desk-tool primary" data-opt-options-save>保存</button>
            </div>
        </div>`;
        this.element.appendChild(mask);
        mask.querySelector('[data-opt-options-cancel]')?.addEventListener(
            'click', () => mask.remove());
        mask.addEventListener('click', (event) => {
            if (event.target === mask) mask.remove();
        });
        mask.querySelector('[data-opt-options-save]')?.addEventListener(
            'click', () => {
                const input = (name: string): HTMLInputElement =>
                    (mask.querySelector(`[data-opt-${name}]`) as HTMLInputElement);
                const target = String(input('target').value || '').trim();
                if (!target) {
                    window.alert(p7T('优化目标不能为空'));
                    return;
                }
                this.optimizeOptions = {
                    target,
                    method: (mask.querySelector('[data-opt-method]') as HTMLSelectElement)
                        .value as 'grid' | 'optuna',
                    weights: String(input('weights').value || '').trim(),
                    n_trials: Number(input('ntrials').value) || 100,
                    sampler: String((mask.querySelector('[data-opt-sampler]') as HTMLSelectElement).value || 'NSGAIISampler'),
                    pruner: String((mask.querySelector('[data-opt-pruner]') as HTMLSelectElement).value || 'HyperbandPruner'),
                    n_jobs: Number(input('njobs').value) || 1,
                };
                if (this.lastStrategySpec) {
                    this.lastStrategySpec.optimize = {
                        ...this.optimizeOptionsPayload(),
                        params: (this.lastStrategySpec.optimize
                            || {}).params || {},
                    };
                }
                mask.remove();
                this.setStatus('lab-fa-status', '优化器设置已保存');
            });
        mask.querySelector('[data-opt-target-pick]')?.addEventListener(
            'click', () => this.openOptimizeTargetPicker(mask));
    }

    /** OPTTargetType 多选弹窗；选完自动填 target / weights=1 / method=optuna ✓ */
    private openOptimizeTargetPicker(parent: HTMLElement): void {
        const targets = (this.optimizeCatalog?.targets || []) as string[];
        if (!targets.length) {
            window.alert(p7T('目标列表还没有加载'));
            return;
        }
        this.element.querySelector('[data-lab="opt-target-mask"]')?.remove();
        const selected = new Set(String(this.optimizeOptions.target || '')
            .split(/[,，]/).map((item) => item.trim())
            .filter(Boolean));
        const mask = document.createElement('div');
        mask.className = 'lab-opt-mask';
        mask.dataset.lab = 'opt-target-mask';
        mask.innerHTML = `<div class="lab-opt-dialog" role="dialog"
                aria-label="选择优化目标">
            <div class="lab-opt-head">
                <b>选择优化目标（OPTTargetType）</b>
                <button class="desk-tool" data-opt-target-cancel>关闭</button>
            </div>
            <div class="desk-suite-hint">
                可多选；选定后 target 自动填入，weights 默认全部为 1，
                method 自动切到 optuna。
            </div>
            <div class="lab-opt-target-grid">
                ${targets.map((item) => `<label class="lab-opt-target-item">
                    <input type="checkbox" value="${esc(item)}"${
                        selected.has(item) ? ' checked' : ''}>
                    <span>${esc(item)}</span>
                </label>`).join('')}
            </div>
            <div class="lab-opt-foot">
                <span class="desk-muted">至少选择一个目标</span>
                <button class="desk-tool primary" data-opt-target-save>确定</button>
            </div>
        </div>`;
        this.element.appendChild(mask);
        mask.querySelector('[data-opt-target-cancel]')?.addEventListener(
            'click', () => mask.remove());
        mask.addEventListener('click', (event) => {
            if (event.target === mask) mask.remove();
        });
        mask.querySelector('[data-opt-target-save]')?.addEventListener(
            'click', () => {
                const values = Array.from(mask.querySelectorAll<HTMLInputElement>(
                    'input[type="checkbox"]:checked'))
                    .map((item) => item.value);
                if (!values.length) {
                    window.alert(p7T('至少选择一个优化目标'));
                    return;
                }
                this.optimizeOptions.target = values.join(',');
                this.optimizeOptions.weights = values.map(() => '1').join(',');
                this.optimizeOptions.method = 'optuna';
                const targetInput = parent.querySelector<HTMLInputElement>(
                    '[data-opt-target]');
                const weightsInput = parent.querySelector<HTMLInputElement>(
                    '[data-opt-weights]');
                const methodSelect = parent.querySelector<HTMLSelectElement>(
                    '[data-opt-method]');
                if (targetInput) targetInput.value = this.optimizeOptions.target;
                if (weightsInput) weightsInput.value = this.optimizeOptions.weights;
                if (methodSelect) methodSelect.value = 'optuna';
                mask.remove();
                this.setStatus('lab-fa-status',
                    `已选择 ${values.length} 个优化目标（weights=1, method=optuna）`);
            });
    }

    /** 优化行 → op_config 的 params（只含勾选项）✓ */
    private optimizeRowsToParams(
        rows?: OptimizeParamRow[] | null,
    ): Record<string, unknown> {
        const params: Record<string, unknown> = {};
        for (const row of rows || []) {
            if (!row.enabled) continue;
            if (row.kind === 'int' || row.kind === 'float') {
                const start = Number(row.start);
                const end = Number(row.end);
                const step = Number(row.step)
                    || (row.kind === 'int' ? 1 : 0.1);
                params[row.key] = [start, end, step];
                continue;
            }
            const values = String(row.values || '')
                .split(',').map((item) => item.trim())
                .filter((item) => item !== '')
                .map((item) => {
                    const text = item.replace(/^['"]|['"]$/g, '');
                    if (text.toLowerCase() === 'true') return 'True';
                    if (text.toLowerCase() === 'false') return 'False';
                    const number = Number(text);
                    return Number.isFinite(number) ? number : text;
                });
            if (values.length >= 2) params[row.key] = values;
        }
        return params;
    }

    private factorOptimizeParams(
        factor?: FactorSelection,
    ): Record<string, unknown> {
        return this.optimizeRowsToParams(factor?.optimizeRows);
    }

    private strategyOptimizeParams(): Record<string, unknown> {
        return this.optimizeRowsToParams(this.strategyOptimizeRows);
    }

    /**
     * 等待遮罩：生成策略 / 参数优化期间禁止其它操作 ✓
     *
     * 视觉和 PI「技能」搜索共用 `wait-mask.ts`（进度条 + 已等待秒数 ✓）
     */
    private showWait(title: string, detail: string,
                     cancelable = false): void {
        if (this.reducedMotion()) return;
        this.hideWait();
        this.wait = showWaitMask({
            title, detail, cancelable,
            onCancel: cancelable ? () => this.cancelJob() : undefined,
        });
        this.waitMask = this.wait.element;
    }

    private hideWait(): void {
        this.wait?.close();
        this.wait = null;
        this.waitMask = null;
        document.querySelector('[data-lab-static-cancel]')?.remove();
    }

    private setWaitProgress(progress: number, stage = ''): void {
        this.wait?.setProgress(progress);
        if (stage) this.wait?.setDetail(`当前步骤：${stage}`);
    }

    /** 强制遮罩完成布局 / 绘制，再执行会阻塞的同步命令 ✓ */
    private runAfterPaint(action: () => void): void {
        // 强制一次布局，再延迟发命令：pywebview 的同步 bridge
        // 会阻塞 JS 线程，只有先让浏览器画完才能看到进度遮罩 ✓
        const mask = this.waitMask;
        if (mask) {
            void mask.offsetHeight;
            mask.style.opacity = '1';
        }
        window.setTimeout(action, 150);
    }

    /** 启动后台 lab 任务 + 轮询状态 ✓ */
    private startJob(name: string, payload: Record<string, unknown>,
                     title: string, detail: string): void {
        this.jobName = name;
        this.showWait(title, detail, true);
        if (this.reducedMotion()) this.showStaticCancel(title);
        this.options.onCommand('lab_job_start', {name, payload});
    }

    private showStaticCancel(title: string): void {
        document.querySelector('[data-lab-static-cancel]')?.remove();
        const box = document.createElement('div');
        box.dataset.labStaticCancel = '1';
        box.className = 'lab-static-cancel';
        box.innerHTML = `<div class="lab-static-body">
            <span data-static-text>${esc(title)} · ${
                this.text('进行中', 'running')}</span>
            <div class="lab-static-bar"><span></span></div>
            <div class="lab-static-legend">
                <button data-static-legend="生成"><i class="gen"></i>生成</button>
                <button data-static-legend="删除"><i class="del"></i>删除</button>
                <button data-static-legend=""><i class="other"></i>其他</button>
            </div>
            </div>
            <button class="desk-tool" data-static-cancel>${
                this.text('取消', 'Cancel')}</button>`;
        box.querySelector('[data-static-cancel]')?.addEventListener(
            'click', () => this.cancelJob());
        box.querySelectorAll<HTMLElement>('[data-static-legend]')
            .forEach((button) => button.addEventListener('click', () => {
                this.gpgLogSearch = button.dataset.staticLegend || '';
                try {
                    window.localStorage.setItem(
                        'minibt.lab.gpg_stage_filter',
                        this.gpgLogSearch);
                } catch { /* ignore */ }
                this.options.onCommand('lab_gpg', {action: 'log'});
                this.setStatus('lab-pf-status',
                    `GPG 日志筛选：${this.gpgLogSearch || '其他'}`);
            }));
        document.body.appendChild(box);
    }

    private updateStaticCancel(stage: string, progress: number): void {
        const label = document.querySelector<HTMLElement>(
            '[data-lab-static-cancel] [data-static-text]');
        if (label) {
            label.textContent = `${stage} · ${Math.round(progress)}%`;
        }
        const bar = document.querySelector<HTMLElement>(
            '[data-lab-static-cancel] .lab-static-bar span');
        if (bar) {
            bar.style.width = `${Math.min(100,
                Math.max(0, progress))}%`;
            bar.style.background = /delete|删除/.test(stage)
                ? '#ef5350'
                : (/generate|生成/.test(stage) ? '#f6c343' : '#2962ff');
        }
    }

    private stopJobPolling(): void {
        if (this.jobTimer !== null) {
            window.clearInterval(this.jobTimer);
            this.jobTimer = null;
        }
        this.jobId = '';
    }

    private cancelJob(): void {
        if (!this.jobId) return;
        this.options.onCommand('lab_job_cancel', {id: this.jobId});
        this.setStatus('lab-fa-status', '正在取消后台任务…');
    }

    /** 一键跑后续：每收到一个结果就减 1，全部完成才关遮罩 ✓ */
    private settleDownstream(cmd: string): number {
        if (!this.downstreamPending || ![
            'lab_overfit', 'lab_scan', 'lab_walkforward',
        ].includes(cmd)) {
            return this.downstreamPending;
        }
        this.downstreamPending = Math.max(0, this.downstreamPending - 1);
        if (this.downstreamPending === 0) {
            this.hideWait();
            this.setStatus('lab-fa-status', '一键跑后续完成');
        }
        return this.downstreamPending;
    }

    private openContractSettings(index: number): void {
        const contract = this.contracts[index];
        if (!contract) return;
        const key = String(contract.path || contract.name || '');
        const cached = this.contractInfoCache[key];
        if (!cached) {
            this.pendingContractIndex = index;
            this.options.onCommand('lab_contract_info', {
                data: this.contractSource(contract),
            });
            this.setStatus('lab-charts-status', '读取合约参数中…');
            return;
        }
        const values = {
            margin_rate: Number(contract.margin_rate ?? cached.margin_rate ?? 0.05),
            price_tick: Number(contract.price_tick ?? cached.price_tick ?? 0.01),
            volume_multiple: Number(contract.volume_multiple
                ?? cached.volume_multiple ?? 1),
            fixed_commission: Number(contract.fixed_commission ?? 0),
            percent_commission: Number(contract.percent_commission ?? 0),
            tick_commission: Number(contract.tick_commission ?? 0),
        };
        this.element.querySelector('[data-lab="contract-mask"]')?.remove();
        const mask = document.createElement('div');
        mask.className = 'lab-opt-mask';
        mask.dataset.lab = 'contract-mask';
        mask.innerHTML = `<div class="lab-opt-dialog" role="dialog"
                aria-label="合约参数">
            <div class="lab-opt-head">
                <b>${esc(contract.label || contract.name)} · 合约参数</b>
                <span>
                    <button class="desk-tool" data-contract-reset>还原</button>
                    <button class="desk-tool" data-contract-cancel>关闭</button>
                </span>
            </div>
            <div class="desk-suite-hint">
                自动读取 price_tick / volume_multiple；缺失时按股票默认
                0.01 / 1。合约设置会写入生成策略。
            </div>
            <div class="lab-opt-form">
                <label>保证金率 margin_rate
                    <input type="number" step="0.001" data-contract-margin
                        value="${values.margin_rate}"></label>
                <label>最小波动 price_tick
                    <input type="number" step="0.001" data-contract-tick
                        value="${values.price_tick}"></label>
                <label>合约乘数 volume_multiple
                    <input type="number" step="1" data-contract-multiple
                        value="${values.volume_multiple}"></label>
                <label>固定手续费 fixed
                    <input type="number" step="0.01" data-contract-fixed
                        value="${values.fixed_commission}"></label>
                <label>比例手续费 percent
                    <input type="number" step="0.00001" data-contract-percent
                        value="${values.percent_commission}"></label>
                <label>按 tick 手续费
                    <input type="number" step="0.01" data-contract-tickfee
                        value="${values.tick_commission}"></label>
            </div>
            <div class="lab-opt-foot">
                <span class="desk-muted">只有非 0 的手续费字段会生效</span>
                <button class="desk-tool primary" data-contract-save>保存</button>
            </div>
        </div>`;
        this.element.appendChild(mask);
        mask.querySelector('[data-contract-cancel]')?.addEventListener(
            'click', () => mask.remove());
        mask.addEventListener('click', (event) => {
            if (event.target === mask) mask.remove();
        });
        mask.querySelector('[data-contract-reset]')?.addEventListener(
            'click', () => {
                const reset = {
                    margin_rate: Number(cached.margin_rate ?? 0.05),
                    price_tick: Number(cached.price_tick ?? 0.01),
                    volume_multiple: Number(cached.volume_multiple ?? 1),
                    fixed_commission: 0, percent_commission: 0,
                    tick_commission: 0,
                };
                const fields: Array<[string, number]> = [
                    ['margin', reset.margin_rate], ['tick', reset.price_tick],
                    ['multiple', reset.volume_multiple], ['fixed', 0],
                    ['percent', 0], ['tickfee', 0],
                ];
                for (const [name, value] of fields) {
                    const input = mask.querySelector<HTMLInputElement>(
                        `[data-contract-${name}]`);
                    if (input) input.value = String(value);
                }
                delete this.prefs.contracts[this.contractKey(contract)];
                this.savePrefs();
            });
        mask.querySelector('[data-contract-save]')?.addEventListener(
            'click', () => {
                const read = (name: string): number => Number(
                    (mask.querySelector(`[data-contract-${name}]`) as HTMLInputElement).value) || 0;
                contract.margin_rate = read('margin');
                contract.price_tick = read('tick') || 0.01;
                contract.volume_multiple = read('multiple') || 1;
                contract.fixed_commission = read('fixed');
                contract.percent_commission = read('percent');
                contract.tick_commission = read('tickfee');
                this.prefs.contracts[this.contractKey(contract)] = {
                    margin_rate: contract.margin_rate,
                    price_tick: contract.price_tick,
                    volume_multiple: contract.volume_multiple,
                    fixed_commission: contract.fixed_commission,
                    percent_commission: contract.percent_commission,
                    tick_commission: contract.tick_commission,
                };
                this.savePrefs();
                mask.remove();
                this.renderContractSelection();
                this.setStatus('lab-charts-status', '合约参数已保存');
            });
    }

    private openStrategyConfig(): void {
        const current = this.strategyConfig;
        this.element.querySelector('[data-lab="strategy-config-mask"]')?.remove();
        const mask = document.createElement('div');
        mask.className = 'lab-opt-mask';
        mask.dataset.lab = 'strategy-config-mask';
        mask.innerHTML = `<div class="lab-opt-dialog" role="dialog"
                aria-label="策略 Config">
            <div class="lab-opt-head">
                <b>策略 Config</b>
                <button class="desk-tool" data-config-cancel>关闭</button>
            </div>
            <div class="desk-suite-hint">
                与 minibt 默认 Config 相同的值不会写进生成策略。
            </div>
            <div class="lab-opt-form">
                <label>初始资金 value
                    <input type="number" step="1000" data-config-value
                        value="${current.value}"></label>
                <label>保证金率 margin_rate
                    <input type="number" step="0.001" data-config-margin
                        value="${current.margin_rate}"></label>
                <label>滑点 slip_point
                    <input type="number" step="0.01" data-config-slip
                        value="${current.slip_point}"></label>
                <label>最小启动 min_start_length
                    <input type="number" step="1" data-config-start
                        value="${current.min_start_length}"></label>
                <label class="inline"><input type="checkbox"
                    data-config-print${current.print_account ? ' checked' : ''}>
                    打印账户</label>
                <label class="inline"><input type="checkbox"
                    data-config-plot${current.isplot ? ' checked' : ''}>
                    生成图表</label>
            </div>
            <div class="lab-opt-foot">
                <span class="desk-muted">这些设置会在生成策略时生效</span>
                <button class="desk-tool primary" data-config-save>保存</button>
            </div>
        </div>`;
        this.element.appendChild(mask);
        mask.querySelector('[data-config-cancel]')?.addEventListener(
            'click', () => mask.remove());
        mask.addEventListener('click', (event) => {
            if (event.target === mask) mask.remove();
        });
        mask.querySelector('[data-config-save]')?.addEventListener('click',
            () => {
                const number = (name: string): number => Number(
                    (mask.querySelector(`[data-config-${name}]`) as HTMLInputElement).value) || 0;
                this.strategyConfig = {
                    value: number('value') || 1000000,
                    margin_rate: number('margin') || 0.05,
                    slip_point: number('slip'),
                    min_start_length: number('start'),
                    print_account: (mask.querySelector('[data-config-print]') as HTMLInputElement).checked,
                    isplot: (mask.querySelector('[data-config-plot]') as HTMLInputElement).checked,
                };
                mask.remove();
                this.setStatus('lab-fa-status', '策略 Config 已保存');
            });
    }

    private strategyConfigOverrides(): Record<string, unknown> {
        const defaults: Record<string, unknown> = {
            value: 1000000, margin_rate: 0.05, slip_point: 0,
            min_start_length: 0, print_account: true, isplot: true,
        };
        const out: Record<string, unknown> = {};
        for (const [key, value] of Object.entries(this.strategyConfig)) {
            if (value !== defaults[key]) out[key] = value;
        }
        return out;
    }

    /** 从当前因子分析结果生成策略并跑 Bt 回测 ✓ */

    private sendStrategyBacktest(): void {
        const analysis = (this.data.analysis || {}) as Record<string, any>;
        if (!analysis.data) {
            window.alert(p7T('先运行因子分析'));
            return;
        }
        const factors = this.selectedFactorSpecs();
        if (!factors.length) {
            window.alert(p7T('先选择至少一个因子'));
            return;
        }
        const contracts = this.contracts.filter((contract) =>
            this.selectedValues('chart-contracts').includes(contract.name));
        const data = this.analysisData(contracts);
        if (!data || !(data as Record<string, any>).paths) {
            window.alert(p7T('请选择至少一个合约'));
            return;
        }
        const paths = (data as Record<string, any>).paths as
            Record<string, string>;
        const horizons = this.selectedValues('chart-horizons')
            .map((item) => Number(item))
            .filter((item) => Number.isFinite(item) && item > 0);
        const horizon = horizons[0]
            || Number(((analysis.horizons || []) as unknown[])[0]) || 1;
        const reports = (analysis.factors || []) as Array<Record<string, any>>;
        const selectedNames = new Set(this.selectedValues('chart-factors'));
        const report = reports.find((item) =>
            selectedNames.has(String(item.name || ''))
            && Number(item.horizon) === horizon) || reports[0] || {};
        const ic = Number((report.summary || {}).primary_ic);
        const direction = Number.isFinite(ic) && ic < 0 ? -1 : 1;
        const factorSpec = factors[0];
        const factor = this.factors.find((item) =>
            item.key === String(factorSpec.key || '')
            && (!factorSpec.line
                || String(item.line || '') === String(factorSpec.line)))
            || this.factors[0];
        const spec: Record<string, any> = {
            name: `Generated_${String(analysis.key || 'factor')}`,
            instruments: paths,
            factor: factorSpec,
            factors: factors,
            factor_method: 'icir',
            factor_train_ratio: 0.6,
            horizon,
            n_groups: this.number('fa-groups', 5),
            price: analysis.price || this.analysisPrice(),
            long_short: true,
            direction,
            topk: 1,
            bottomk: 1,
            rebalance: horizon,
            // 只写「◎ 优化参数」里勾选的参数；没勾选 = 不优化 ✓
            contract_settings: Object.fromEntries(this.contracts.map((item) => {
                const settings: Record<string, number> = {};
                for (const key of ['margin_rate', 'price_tick',
                    'volume_multiple', 'fixed_commission',
                    'percent_commission', 'tick_commission']) {
                    const value = (item as Record<string, any>)[key];
                    if (typeof value === 'number' && Number.isFinite(value)) {
                        settings[key] = value;
                    }
                }
                return [item.name, settings];
            })),
            config: this.strategyConfigOverrides(),
            optimize: {
                ...this.optimizeOptionsPayload(),
                params: {
                    ...this.factorOptimizeParams(factor),
                    ...this.strategyOptimizeParams(),
                },
            },
        };
        this.lastStrategySpec = spec;
        this.data.strategyOptimize = null;
        // 新策略不要沿用上一轮的下游结论 ✓
        this.data.overfit = null;
        this.data.scan = null;
        this.data.walkforward = null;
        this.data.verdict = null;
        this.data.signal = null;
        this.optimizeRows = null;
        this.strategyOptimizeRows = null;
        this.setStatus('lab-fa-status', '生成策略并回测中…');
        this.startJob('lab_strategy_backtest', {spec},
            '生成策略并回测',
            '正在加载数据 / 计算因子目标仓位 / 跑 Bt 回测…');
    }

    private renderContext(): void {
        const box = this.element.querySelector('[data-lab="lab-context"]');
        if (!box) return;
        const contracts = this.contracts.map((item) => item.name);
        const factors = this.factors.map((item) => item.label
            + (item.line ? ` · ${item.line}` : ''));
        const spec = this.lastStrategySpec;
        box.innerHTML = `<span>数据 <b>${
            contracts.length ? contracts.join(', ') : '未选择'}</b></span>
            <span>因子 <b>${
            factors.length ? factors.join(', ') : '未选择'}</b></span>
            <span>策略 <b>${
            spec?.name || '未生成'}</b></span>`;
    }

    private renderSignal(): void {
        const box = this.element.querySelector('#lab-signal-out');
        if (!box) return;
        const result = (this.data.signal || {}) as Record<string, any>;
        const signals = (result.signals || []) as Array<
            Record<string, any>>;
        if (!signals.length) {
            box.innerHTML = '';
            return;
        }
        const rows = signals.map((row) => [
            esc(row.instrument || ''),
            row.target > 0 ? '<span class="desk-suite-state good">多</span>'
                : (row.target < 0
                    ? '<span class="desk-suite-state bad">空</span>'
                    : '<span class="desk-suite-state muted">空仓</span>'),
            num(row.latest_price, 3),
            num(row.lots ?? row.suggested_lots, 0),
            num(row.margin_per_lot, 2),
            esc(row.reason || ''),
        ]);
        box.innerHTML = `<section class="desk-suite-card">
            <h3>最新信号 <span class="desk-suite-muted">${
                esc(result.as_of || '')} · ${esc(result.advice || '')}</span></h3>
            ${table(['合约', '方向', '最新价', '建议手数', '每手保证金', '依据'],
                rows)}
        </section>`;
    }

    private renderStrategyResult(): void {
        const box = this.element.querySelector('#lab-strategy-out');
        if (!box) return;
        const result = (this.data.strategyResult || {}) as
            Record<string, any>;
        if (!result.path) {
            box.innerHTML = '';
            return;
        }
        const metrics = (result.metrics || {}) as Record<string, any>;
        box.innerHTML = `<section class="desk-suite-card">
            <h3>生成策略回测
                <span class="desk-suite-state good">完成</span></h3>
            <div class="desk-suite-kv">
                <span>交易笔数 <b>${num(metrics.trades, 0)}</b></span>
                <span>收益 <b>${num(metrics.return_pct, 4)}</b></span>
                <span>夏普 <b>${num(metrics.sharpe, 3)}</b></span>
                <span>最大回撤 <b>${num(metrics.drawdown, 4)}</b></span>
                <span>胜率 <b>${num(metrics.winrate, 3)}</b></span>
            </div>
            <div class="desk-suite-hint">策略文件：${
                esc(result.path || '')}</div>
            <div class="desk-suite-buttons">
                <button class="desk-tool"
                        data-lab-run="strategy-optimize-settings">策略参数优化</button>
                <button class="desk-tool"
                        data-lab-run="optimize-options">优化器设置</button>
                <button class="desk-tool primary"
                        data-lab-run="strategy-optimize">信号参数优化</button>
                <button class="desk-tool"
                        data-lab-run="fill-downstream">带入后续页面</button>
                <button class="desk-tool primary"
                        data-lab-run="run-downstream">一键跑后续</button>
                <button class="desk-tool"
                        data-lab-run="open-strategy">在本地图表打开策略</button>
                <button class="desk-tool"
                        data-lab-run="strategy-overlay">叠到图表</button>
                <button class="desk-tool primary"
                        data-lab-run="latest-signal">最新信号 / 建议仓位</button>
            </div>
            <div data-lab="research-layers"></div>
            ${this.renderStrategyOptSummary()}
            <div data-lab="downstream">
                ${this.renderDownstreamSummary()}
            </div>
            <div id="lab-signal-out"></div>
        </section>`;
        this.renderContext();
        this.renderResearchLayers();
    }

    /** 策略结果卡里的统一下游结论：过拟合 / 扫描 / WF / 综合判定 ✓ */
    private renderDownstreamSummary(): string {
        const of = (this.data.overfit || {}) as Record<string, any>;
        const scan = (this.data.scan || {}) as Record<string, any>;
        const wf = (this.data.walkforward || {}) as Record<string, any>;
        const dsr = (of.dsr || {}) as Record<string, any>;
        const pbo = (of.pbo || null) as Record<string, any> | null;
        const plateau = (scan.plateau || {}) as Record<string, any>;
        const wfSummary = (wf.summary || {}) as Record<string, any>;
        const verdict = (this.data.verdict || {}) as Record<string, any>;
        const ready = [Boolean(dsr.dsr), Boolean(plateau.verdict),
            Boolean(wfSummary.n_windows)].filter(Boolean).length;
        const risk = String(of.risk || '');
        const riskClass = LAB_RISK_CLASS[risk] || 'muted';
        const scanVerdict = String(plateau.verdict || '');
        const scanClass = scanVerdict === 'plateau' ? 'good'
            : (scanVerdict === 'spike' ? 'bad' : 'live');
        const scanLabel = scanVerdict === 'plateau' ? '平原（可接受）'
            : (scanVerdict === 'spike' ? '尖峰（过拟合）'
                : (scanVerdict ? '一般 / 未知' : '未运行'));
        const state = String(verdict.verdict || 'pending');
        const stateClass = state === 'pass' ? 'good'
            : (state === 'watch' ? 'live' : (state === 'fail' ? 'bad' : 'muted'));
        return `<div class="lab-downstream-head">
            <b>下游综合结论</b>
            <span class="desk-suite-state ${stateClass}">
                ${esc(verdict.label || '待判定')}</span>
            <span class="desk-muted">${ready} / 3 项已运行</span>
        </div>
        <div class="lab-downstream-verdict">
            ${verdict.checks
                ? `${num(verdict.n_passed, 0)} / ${num(verdict.n_checks, 0)} 条门槛通过
                   ${verdict.n_missing ? `· ${num(verdict.n_missing, 0)} 项缺失` : ''}
                   · ${esc(verdict.next || '')}`
                : '过拟合 / 参数扫描 / WF 全部完成后，自动给出是否可进模拟盘的结论。'}
        </div>
        <div class="lab-downstream-grid">
            <div class="lab-downstream-item">
                <span class="lab-downstream-title">过拟合</span>
                ${dsr.dsr === undefined
                    ? '<span class="desk-suite-state muted">未运行</span>'
                    : `<span class="desk-suite-state ${riskClass}">
                        ${esc(risk || '未知')}风险</span>
                       <span>DSR <b>${num(dsr.dsr, 3)}</b></span>
                       <span>PBO <b>${pbo ? num(pbo.pbo, 3) : '—'}</b></span>`}
            </div>
            <div class="lab-downstream-item">
                <span class="lab-downstream-title">参数扫描</span>
                <span class="desk-suite-state ${scanClass}">
                    ${esc(scanLabel)}</span>
                ${plateau.verdict
                    ? `<span>最优 <b>${num(plateau.best_value, 4)}</b></span>
                       <span>邻居比 <b>${num(plateau.ratio, 3)}</b></span>`
                    : ''}
            </div>
            <div class="lab-downstream-item">
                <span class="lab-downstream-title">Walk-forward</span>
                ${wfSummary.n_windows === undefined
                    ? '<span class="desk-suite-state muted">未运行</span>'
                    : `<span>窗口 <b>${num(wfSummary.n_windows, 0)}</b></span>
                       <span>OOS 夏普 <b>${num(wfSummary.sharpe, 2)}</b></span>
                       <span>回撤 <b>${num(wfSummary.max_drawdown, 3)}</b></span>`}
            </div>
        </div>`;
    }

    /** 后端只做门槛判定，前端不重算 DSR / PBO ✓ */
    private requestVerdict(): void {
        const backtest = (this.data.strategyResult || {}) as
            Record<string, any>;
        if (!backtest.path) return;
        this.options.onCommand('lab_verdict', {
            backtest: backtest.metrics || backtest,
            overfit: this.data.overfit,
            scan: this.data.scan,
            walkforward: this.data.walkforward,
            portfolio: this.data.portfolio,
        });
    }

    private refreshDownstream(): void {
        const box = this.element.querySelector('[data-lab="downstream"]');
        if (box) box.innerHTML = this.renderDownstreamSummary();
    }

    /** 在本地图表打开当前生成策略：切数据页 + 编辑器打开源码 ✓ */
    private openStrategyLocal(): void {
        const result = (this.data.strategyResult || {}) as
            Record<string, any>;
        const path = String(result.path || '');
        if (!path) {
            window.alert(p7T('先生成策略并回测'));
            return;
        }
        const spec = (result.spec || {}) as Record<string, any>;
        const instruments = (spec.instruments || {}) as
            Record<string, string>;
        const dataName = Object.keys(instruments)[0] || '';
        if (this.options.onOpenStrategy) {
            this.options.onOpenStrategy(path, dataName);
            this.setStatus('lab-fa-status',
                `已在本地图表打开：${path.split(/[\\/]/).pop() || path}`);
        } else {
            window.alert(p7T('当前页面不支持打开本地图表'));
        }
    }

    /** 指定因子的参数 → 优化设置行（未设置 = 该因子不优化 ✓） */
    private buildOptimizeRows(factor: FactorSelection): OptimizeParamRow[] {
        const params = (factor.params || {}) as Record<string, unknown>;
        const meta = factor.paramMeta || {};
        const saved = new Map((factor.optimizeRows || []).map((row) =>
            [row.key, row]));
        return Object.entries(params).map(([key, value]) => {
            const info = (meta[key] || {}) as Record<string, any>;
            const inferred = typeof value === 'boolean' ? 'bool'
                : (typeof value === 'number'
                    ? (Number.isInteger(value) ? 'int' : 'float') : 'str');
            const rawType = String(info.type || inferred).toLowerCase();
            const kind: OptimizeParamRow['kind'] = rawType === 'bool'
                ? 'bool' : (rawType === 'int' ? 'int'
                    : (rawType === 'float' ? 'float' : 'values'));
            const number = Number(value);
            const base = Number.isFinite(number) ? number : 0;
            const metaMin = Number(info.min);
            const metaMax = Number(info.max);
            const start = Number.isFinite(metaMin) ? metaMin
                : (kind === 'int' ? Math.max(1, Math.floor(base * 0.5))
                    : base * 0.5);
            const end = Number.isFinite(metaMax) ? metaMax
                : (kind === 'int' ? Math.max(start + 1, Math.ceil(base * 1.5))
                    : base * 1.5);
            const step = Number(info.step) || (kind === 'int' ? 1
                : (end > start ? (end - start) / 5 : 0.1));
            const old = saved.get(key);
            return {
                key,
                kind: old?.kind || kind,
                type: rawType,
                value,
                enabled: old ? old.enabled : false,
                start: old?.start || String(start),
                end: old?.end || String(end),
                step: old?.step || String(step),
                values: old?.values || (kind === 'bool'
                    ? 'True,False' : String(value)),
                note: `默认 ${JSON.stringify(value)}`,
            };
        });
    }

    /** 策略级额外参数（horizon / n_groups / topk / bottomk / rebalance）✓ */
    private strategyOptimizeRowsBuild(): OptimizeParamRow[] {
        const spec = this.lastStrategySpec;
        if (!spec) return [];
        const factor = {
            key: '__strategy__', label: '策略参数', kind: 'series' as const,
            params: {
                    horizon: spec.horizon,
                    n_groups: spec.n_groups,
                    topk: spec.topk,
                    bottomk: spec.bottomk,
                    rebalance: spec.rebalance,
                }, paramMeta: {}, optimizeRows: this.strategyOptimizeRows || [],
        } as FactorSelection;
        return this.buildOptimizeRows(factor);
    }

    /** 参数优化设置弹窗：因子参数 / 策略额外参数 ✓ */
    private openOptimizeSettings(index: number,
                                 target: 'factor' | 'strategy' = 'factor'): void {
        const factor = target === 'strategy'
            ? undefined : this.factors[index];
        if (target === 'factor' && !factor) return;
        if (factor?.kind === 'expression') {
            window.alert(p7T('表达式因子没有可优化的指标参数'));
            return;
        }
        const rows = target === 'strategy'
            ? this.strategyOptimizeRowsBuild()
            : this.buildOptimizeRows(factor as FactorSelection);
        const title = target === 'strategy' ? '策略参数优化'
            : `${factor?.label || ''} · 参数优化`;
        if (!rows.length) {
            window.alert(p7T('该因子没有可优化的参数（无参数指标）'));
            return;
        }
        this.optimizeRows = rows;
        this.element.querySelector('[data-lab="opt-mask"]')?.remove();
        const mask = document.createElement('div');
        mask.className = 'lab-opt-mask';
        mask.dataset.lab = 'opt-mask';
        mask.innerHTML = `<div class="lab-opt-dialog" role="dialog"
                aria-label="参数优化设置">
            <div class="lab-opt-head">
                <b>${esc(title)}</b>
                <span>
                    <button class="desk-tool" data-opt-reset>还原</button>
                    <button class="desk-tool" data-opt-cancel>关闭</button>
                </span>
            </div>
            <div class="desk-suite-hint">
                勾选才参与优化；未勾选的参数保留当前默认值。
                整数 / 小数用「起 / 止 / 步」，常量用逗号分隔（如
                <code>1,2</code>、<code>'a','b'</code>）；布尔值可直接填
                <code>True,False</code>。
            </div>
            <div class="lab-opt-rows">
                ${rows.map((row, index) => this.optimizeRowHtml(row, index))
                    .join('')}
            </div>
            <div class="lab-opt-foot">
                <span class="desk-muted">布尔值按常量 True / False 参与优化</span>
                <button class="desk-tool primary" data-opt-save>保存设置</button>
            </div>
        </div>`;
        this.element.appendChild(mask);
        const refresh = (): void => {
            mask.querySelectorAll<HTMLElement>('[data-opt-index]')
                .forEach((row) => {
                    const index = Number(row.dataset.optIndex);
                    const item = this.optimizeRows?.[index];
                    if (!item) return;
                    const checked = !!row.querySelector<HTMLInputElement>(
                        '[data-opt-enable]')?.checked;
                    const enabled = checked;
                    const kind = row.querySelector<HTMLSelectElement>(
                        '[data-opt-kind]')?.value || item.kind;
                    item.kind = kind as OptimizeParamRow['kind'];
                    row.querySelectorAll<HTMLElement>('[data-opt-field]')
                        .forEach((field) => {
                            (field as HTMLInputElement).disabled = !enabled;
                        });
                    const range = row.querySelector<HTMLElement>(
                        '[data-opt-range]');
                    const values = row.querySelector<HTMLElement>(
                        '[data-opt-values-wrap]');
                    const constant = kind === 'values' || kind === 'bool';
                    if (range) range.style.display = constant ? 'none' : '';
                    if (values) values.style.display = constant ? '' : 'none';
                });
        };
        mask.addEventListener('change', (event) => {
            const target = event.target as HTMLElement;
            const row = target.closest<HTMLElement>('[data-opt-index]');
            const index = Number(row?.dataset.optIndex);
            const item = this.optimizeRows?.[index];
            if (!item || !row) return;
            if (target.matches('[data-opt-enable]')) {
                item.enabled = (target as HTMLInputElement).checked;
            } else if (target.matches('[data-opt-kind]')) {
                item.kind = (target as HTMLSelectElement)
                    .value as OptimizeParamRow['kind'];
            } else if (target.matches('[data-opt-start]')) {
                item.start = (target as HTMLInputElement).value;
            } else if (target.matches('[data-opt-end]')) {
                item.end = (target as HTMLInputElement).value;
            } else if (target.matches('[data-opt-step]')) {
                item.step = (target as HTMLInputElement).value;
            } else if (target.matches('[data-opt-values]')) {
                item.values = (target as HTMLInputElement).value;
            }
            refresh();
        });
        mask.querySelector('[data-opt-reset]')?.addEventListener('click',
            () => {
                if (target === 'strategy') {
                    this.strategyOptimizeRows = [];
                } else if (factor) {
                    factor.optimizeRows = [];
                    this.persistFactor(factor);
                }
                mask.remove();
                this.openOptimizeSettings(index, target);
                this.setStatus('lab-fa-status', '已还原默认参数设置');
            });
        mask.querySelector('[data-opt-cancel]')?.addEventListener('click',
            () => mask.remove());
        mask.addEventListener('click', (event) => {
            if (event.target === mask) mask.remove();
        });
        mask.querySelector('[data-opt-save]')?.addEventListener('click',
            () => {
                const selected = (this.optimizeRows || [])
                    .filter((row) => row.enabled);
                if (!selected.length) {
                    window.alert(p7T('请至少勾选一个要优化的参数'));
                    return;
                }
                if (target === 'strategy') {
                    this.strategyOptimizeRows = this.optimizeRows || [];
                } else if (factor) {
                    factor.optimizeRows = this.optimizeRows || [];
                    this.persistFactor(factor);
                }
                mask.remove();
                this.renderFactorSelection();
                this.setStatus('lab-fa-status',
                    `${target === 'strategy' ? '策略参数' : factor?.label || '因子'}：已设置 ${selected.length} 个优化参数`);
            });
        refresh();
    }

    private optimizeRowHtml(row: OptimizeParamRow, index: number): string {
        const disabled = '';
        const fieldDisabled = !row.enabled ? ' disabled' : '';
        const constant = row.kind === 'values' || row.kind === 'bool';
        const options = [
            ['int', '整数区间'], ['float', '小数区间'], ['values', '常量列表'],
            ['bool', '布尔常量'],
        ].map(([value, label]) => `<option value="${value}"${
            row.kind === value ? ' selected' : ''}>${label}</option>`).join('');
        return `<div class="lab-opt-row" data-opt-index="${index}">
            <label class="lab-opt-check">
                <input type="checkbox" data-opt-enable${
                    row.enabled ? ' checked' : ''}${disabled}>
                <b>${esc(row.key)}</b>
            </label>
            <span class="lab-opt-note">${esc(row.note)}</span>
            <div class="lab-opt-fields">
                <select data-opt-kind data-opt-field${fieldDisabled}>
                    ${options}
                </select>
                <span data-opt-range class="lab-opt-range"${
                    constant ? ' style="display:none"' : ''}>
                    <label>起 <input type="number" step="any"
                        data-opt-start data-opt-field value="${
                            esc(row.start)}"${fieldDisabled}></label>
                    <label>止 <input type="number" step="any"
                        data-opt-end data-opt-field value="${
                            esc(row.end)}"${fieldDisabled}></label>
                    <label>步 <input type="number" step="any"
                        data-opt-step data-opt-field value="${
                            esc(row.step)}"${fieldDisabled}></label>
                </span>
                <span data-opt-values-wrap class="lab-opt-values"${
                    constant ? '' : ' style="display:none"'}>
                    <input data-opt-values data-opt-field
                        value="${esc(row.values)}"
                        placeholder="1,2 或 'a','b'"${fieldDisabled}>
                </span>
            </div>
        </div>`;
    }

    private sendStrategyOptimize(): void {
        if (!this.lastStrategySpec) {
            window.alert(p7T('先生成策略'));
            return;
        }
        this.setStatus('lab-fa-status', '信号参数优化中（Cython）…');
        const specFactor = (this.lastStrategySpec.factor || {}) as
            Record<string, any>;
        const targetFactor = this.factors.find((factor) =>
            factor.key === String(specFactor.key || '')
            && (!specFactor.line
                || String(factor.line || '') === String(specFactor.line)))
            || this.factors[0];
        const rows = [
            ...(targetFactor?.optimizeRows || []),
            ...(this.strategyOptimizeRows || []),
        ];
        const specs: Record<string, unknown> = {};
        for (const row of rows) {
            if (!row.enabled) continue;
            specs[row.key] = {
                enabled: true,
                kind: row.kind,
                start: row.start,
                end: row.end,
                step: row.step,
                values: row.values,
            };
        }
        if (!Object.keys(specs).length) {
            window.alert(p7T('请先在因子「◎」或「策略参数优化」里勾选参数'));
            return;
        }
        // 让重新写出的生成策略 op_config 只包含当前勾选参数 ✓
        this.lastStrategySpec.optimize = {
            ...this.optimizeOptionsPayload(),
            params: {
                ...this.factorOptimizeParams(targetFactor),
                ...this.strategyOptimizeParams(),
            },
        };
        const payload: Record<string, unknown> = {
            spec: this.lastStrategySpec,
            method: this.optimizeOptions.method,
            perf_matrix: true,
            param_specs: specs,
        };
        this.startJob('lab_strategy_optimize', payload,
            '信号参数优化',
            'Cython 网格搜索中，试验组数较多时请耐心等待…');
    }

    private renderStrategyOptSummary(): string {
        const result = (this.data.strategyOptimize || {}) as
            Record<string, any>;
        if (!result.params && !result.best_score) return '';
        const params = Object.entries(result.params || {})
            .map(([key, value]) => `${key}=${String(value)}`).join(', ');
        return `<div class="desk-suite-hint">
            信号优化：${esc(params || '—')} ·
            最佳 ${esc(String(result.target || 'sharpe'))}=
            ${num(result.best_score, 4)} · ${num(result.n_trials, 0)} 组
        </div>`;
    }

    /** 把策略回测 / 优化产物填入过拟合、扫描、WF 页面 ✓ */
    private fillDownstream(): void {
        const backtest = (this.data.strategyResult || {}) as
            Record<string, any>;
        const optimize = (this.data.strategyOptimize || {}) as
            Record<string, any>;
        const spec = (backtest.spec || {}) as Record<string, any>;
        const set = (name: string, value: string): void => {
            const input = this.input(name) as HTMLInputElement | null;
            if (input && value) input.value = value;
        };
        // 多目标优化：trials.csv 的指标列是 values_0 / values_1 …，
        // 单目标才是 sharpe / win_rate 等；按 optimize.target 选列 ✓
        const targets = Array.isArray(optimize.target)
            ? optimize.target as string[]
            : (optimize.target ? [String(optimize.target)] : ['sharpe']);
        const firstTrial = ((optimize.trials || []) as Array<
            Record<string, any>>)[0] || {};
        const trialColumn = ['value', 'values_0', ...targets, 'sharpe']
            .find((key) => key in firstTrial)
            || (targets.length > 1 ? 'values_0' : (targets[0] || 'sharpe'));
        set('of-returns', String(backtest.returns_file || ''));
        set('of-trial-path', String(optimize.trials_file || ''));
        set('of-trial-column', optimize.trials_file ? trialColumn : '');
        set('of-perf', String(optimize.perf_file || ''));
        set('sc-path', String(optimize.trials_file || ''));
        // 只把实际被优化的参数写进扫描；单合约 trials 列名是 params_xxx，
        // 多合约联合优化列名是 xxx → 从返回的 trials 首行取真实列名 ✓
        const optimizedParams = Object.keys(optimize.params || {});
        const trialKeys = Object.keys(firstTrial).filter((key) =>
            optimizedParams.some((name) => key === name
                || key === `params_${name}`));
        const scanParams = trialKeys.length ? trialKeys
            : optimizedParams.map((name) => `params_${name}`);
        set('sc-params', scanParams.join(','));
        set('sc-objective', trialColumn);
        set('wf-mode', 'strategy');
        set('wf-file', String(backtest.path || ''));
        const instruments = (spec.instruments || {}) as
            Record<string, string>;
        const first = Object.keys(instruments)[0] || '';
        set('wf-name', first);
        set('wf-data', first ? String(instruments[first]) : '');
        if (optimize.params) {
            set('wf-params', JSON.stringify(optimize.params));
        }
        this.setStatus('lab-fa-status',
            '已把回测 / 优化产物带入过拟合、扫描、WF 页面');
    }

    /** 一键跑：过拟合 → 参数扫描 → WF（使用 fillDownstream 填好的路径）✓ */
    private runDownstream(): void {
        this.fillDownstream();
        const optimize = (this.data.strategyOptimize || {}) as
            Record<string, any>;
        if (!optimize.trials_file) {
            window.alert(p7T('先做一次信号参数优化'));
            return;
        }
        const required = ['of-returns', 'of-trial-path', 'sc-path',
            'wf-file', 'wf-data'];
        const missing = required.find((name) => !this.value(name));
        if (missing) {
            window.alert(p7T(`后续数据不完整：${missing}`));
            return;
        }
        const overfit = this.overfitPayload();
        const scan = this.scanPayload();
        const walk = this.walkforwardPayload();
        if (!overfit || !scan || !walk) {
            window.alert(p7T('后续数据 / 参数不完整'));
            return;
        }
        this.setStatus('lab-fa-status',
            '一键跑后续运行中：过拟合 → 参数扫描 → WF…');
        this.startJob('lab_downstream', {
            parts: {overfit, scan, walkforward: walk},
        }, '一键跑后续',
        '正在依次运行：过拟合 → 参数扫描 → Walk-forward…');
    }

    private renderAnalysisFilters(): void {
        const analysis = (this.data.analysis || {}) as Record<string, any>;
        // 筛选列表用页面已选合约（可能比本次分析的更多），方便勾选后重新生成 ✓
        const contracts = this.contracts.length
            ? this.contracts.map((contract) => contract.name)
            : ((analysis.contracts || []) as string[]);
        const reports = (analysis.factors || []) as Array<Record<string, any>>;
        const factors = Array.from(new Set(
            reports.map((report) => String(report.name || '')))).filter(Boolean);
        const horizons = ((analysis.horizons || []) as unknown[])
            .map((item) => String(item));
        this.fillMultiSelect('chart-contracts', contracts);
        this.fillMultiSelect('chart-factors', factors);
        this.fillMultiSelect('chart-horizons', horizons);
    }

    private renderAnalysisCharts(): void {
        const analysis = (this.data.analysis || {}) as Record<string, any>;
        const groups = (analysis.charts || []) as Array<Record<string, any>>;
        if (!groups.length) {
            this.renderCharts();
            return;
        }
        const factors = new Set(this.selectedValues('chart-factors'));
        // ★ 分组复选框只决定“重新生成哪些 horizon”，不隐藏其它分组：
        //   旧结果里未勾选的 horizon 仍然保留并显示 ✓
        let filtered = groups.filter((group) =>
            !factors.size || factors.has(String(group.factor || '')));
        // 后端旧版本可能用 indicator key 当 factor，导致筛选全不匹配；
        // 只要用户不是“全部取消”，就回退显示全部图表，避免空白页 ✓
        if (!filtered.length && factors.size) {
            filtered = groups;
            this.setStatus('lab-charts-status',
                '筛选没有匹配到图表，已显示全部结果');
        }
        this.data.charts = { mode: 'analysis', groups: filtered };
        this.renderCharts();
    }

    /** 合并“只重算勾选分组”的返回：未勾选的旧图表 / 报告保留 ✓ */
    private mergeAnalysis(result: Record<string, any>): void {
        const old = (this.data.analysis || {}) as Record<string, any>;
        const keyOf = (item: Record<string, any>): string =>
            `${String(item.factor ?? item.name ?? '')}|${
                String(item.horizon ?? '')}`;
        const oldCharts = (old.charts || []) as Array<Record<string, any>>;
        const newCharts = (result.charts || []) as Array<Record<string, any>>;
        const replaced = new Set(newCharts.map(keyOf));
        const oldReports = (old.factors || []) as Array<Record<string, any>>;
        const newReports = (result.factors || []) as Array<Record<string, any>>;
        const reportKey = (item: Record<string, any>): string =>
            `${String(item.name ?? '')}|${String(item.horizon ?? '')}`;
        const replacedReports = new Set(newReports.map(reportKey));
        const merged: Record<string, any> = {
            ...old,
            ...result,
            contracts: result.contracts || old.contracts,
            horizons: Array.from(new Set([
                ...((old.horizons || []) as unknown[]),
                ...((result.horizons || []) as unknown[]),
            ])),
            charts: oldCharts.filter((item) => !replaced.has(keyOf(item)))
                .concat(newCharts),
            factors: oldReports.filter(
                (item) => !replacedReports.has(reportKey(item)))
                .concat(newReports),
        };
        this.data.analysis = merged;
    }

    private regenerateAnalysis(): void {
        const analysis = (this.data.analysis || {}) as Record<string, any>;
        if (!analysis.charts) {
            window.alert(p7T('先运行因子分析'));
            return;
        }
        const names = new Set(this.selectedValues('chart-contracts'));
        if (((analysis.contracts || []) as unknown[]).length && !names.size) {
            window.alert(p7T('至少选择一个合约'));
            return;
        }
        const contracts = names.size
            ? this.contracts.filter((contract) => names.has(contract.name))
            : [];
        const horizons = this.selectedValues('chart-horizons')
            .map((item) => Number(item))
            .filter((item) => Number.isFinite(item) && item > 0);
        this.mergeAnalysisNext = true;
        this.sendAnalyze(true, contracts, this.factorSpecs(),
                         horizons.length ? horizons : this.horizonValues());
    }

    private renderCharts(): void {
        const box = this.element.querySelector('#lab-fa-charts');
        if (!box) return;
        const result = (this.data.charts || {}) as Record<string, any>;
        const groups = Array.isArray(result.groups)
            ? result.groups as Array<Record<string, any>>
            : [{ horizon: result.horizon, ...result }];
        const fileMode = window.location.protocol === 'file:';
        const sections = groups.map((group) => {
            const charts = (group.charts || []) as Array<Record<string, any>>;
            if (!charts.length) {
                const note = String(group.note || '');
                if (!note) return '';
                return `<section class="desk-suite-card">
                    <h3>因子图表
                        <span class="desk-muted">${
                            group.factor ? `${esc(String(group.factor))} · ` : ''
                        }h=${esc(String(group.horizon ?? '—'))}</span></h3>
                    <div class="desk-suite-empty">${esc(note)}</div>
                </section>`;
            }
            const cards = charts.map((item) => {
                const source = fileMode
                    ? `file:///${String(item.file || '').replace(/\\/g, '/')}`
                    : String(item.url || '');
                return `<figure class="lab-chart">
                    <figcaption>${esc(item.title || item.key)}</figcaption>
                    <iframe src="${esc(source)}" loading="lazy"></iframe>
                </figure>`;
            }).join('');
            return `<section class="desk-suite-card">
                <h3>因子图表
                    <span class="desk-muted">${
                        group.factor ? `${esc(String(group.factor))} · ` : ''}h=${
                        esc(String(group.horizon ?? '—'))} ·
                        ${esc(group.mode || '')} ·
                        ${esc(group.key || '')}</span></h3>
                <div class="lab-chart-grid">${cards}</div>
            </section>`;
        }).filter(Boolean).join('');
        box.innerHTML = sections || '<div class="desk-suite-empty">'
            + '先点「运行因子分析」生成报告和图表。</div>';
    }

    // ------------------------------------------------------------ 渲染：因子
    private renderFactor(): void {
        const box = this.element.querySelector('#lab-fa-out');
        if (!box) return;
        const payload = (this.data.factor || {}) as Record<string, any>;
        const list = (payload.factors || []) as Array<Record<string, any>>;
        if (list.length > 1) {
            this.renderFactorMulti(payload);
            return;
        }
        const result = list[0] || payload;
        if (!result.ic) {
            box.innerHTML = '';
            return;
        }
        const summary = (result.summary || {}) as Record<string, any>;
        const passed = Boolean(summary.passed);
        const badge = `<span class="desk-suite-state ${
            passed ? 'good' : 'bad'}">${passed ? '有效' : '无效'}</span>`;
        const icRows = ((result.ic || []) as Array<Record<string, any>>)
            .map((row) => [
                num(row.horizon, 0), num(row.ic, 4), num(row.icir, 3),
                num(row.positive_ratio, 3), num(row.n, 0), num(row.t_stat, 2),
            ]);
        const layered = (result.layered || {}) as Record<string, number[]>;
        const horizons = Object.keys(layered);
        const size = Math.max(0,
            ...horizons.map((key) => (layered[key] || []).length));
        const layerRows = Array.from({ length: size }, (_unused, index) => [
            String(index + 1),
            ...horizons.map((key) => num((layered[key] || [])[index], 5)),
        ]);
        const monotonic = (result.monotonicity || {}) as Record<
            string, number | null>;
        const reasons = (summary.reasons || []) as string[];
        const templateBox = this.element.querySelector('#lab-template-list');
        if (templateBox) templateBox.innerHTML = this.templateListHtml();
        box.innerHTML = `
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>判定 ${badge}</h3>
                <div class="desk-suite-kv">
                    <span>因子 <b>${esc(result.name || '')}</b></span>
                    <span>主 horizon <b>${num(summary.primary_horizon, 0)}</b></span>
                    <span>IC <b>${num(summary.primary_ic, 4)}</b></span>
                    <span>ICIR <b>${num(summary.primary_icir, 3)}</b></span>
                    <span>单调性 <b>${num(summary.monotonicity, 3)}</b></span>
                    <span>换手 <b>${num(summary.turnover, 3)}</b></span>
                </div>
                <div class="desk-suite-hint">${reasons.length
                    ? reasons.map((item) => esc(item)).join('；')
                    : '三条门槛全部通过 ✓'}</div>
                <h3 style="margin-top:12px">IC / ICIR / 衰减</h3>
                ${table(['horizon', 'IC', 'ICIR', 'IC&gt;0 占比', '样本', 't'],
                    icRows)}
            </section>
            <section class="desk-suite-card">
                <h3>分层收益（档位 → 未来收益）</h3>
                ${table(['档位', ...horizons.map((key) => `h=${key}`)],
                    layerRows, '样本不足，无法分层')}
                <div class="desk-suite-kv">
                    ${horizons.map((key) => `<span>h=${esc(key)} 单调性 <b>${
                        num(monotonic[key], 3)}</b></span>`).join('')}
                </div>
            </section>
        </div>`;
    }

    /** 多因子：逐条摘要 + 因子相关性矩阵（同一套门槛 ✓） */
    private renderFactorMulti(result: Record<string, any>): void {
        const box = this.element.querySelector('#lab-fa-out');
        if (!box) return;
        const factors = (result.factors || []) as Array<Record<string, any>>;
        const rows = factors.map((item) => {
            const summary = (item.summary || {}) as Record<string, any>;
            const passed = Boolean(summary.passed);
            return [
                esc(item.name || ''),
                num(summary.primary_horizon, 0),
                num(summary.primary_ic, 4),
                num(summary.primary_icir, 3),
                num(summary.monotonicity, 3),
                num(summary.turnover, 3),
                `<span class="desk-suite-state ${passed ? 'good' : 'bad'}">${
                    passed ? '有效' : '无效'}</span>`,
            ];
        });
        const corr = (result.correlation || null) as Record<string, any> | null;
        let corrHtml = '<div class="desk-suite-empty">因子值不足，'
            + '算不出相关性。</div>';
        if (corr) {
            const labels = Array.isArray(corr.labels)
                ? corr.labels as string[] : [];
            // 后端旧版本可能把 ndarray 序列化成字符串 → 防御性兜底 ✓
            const matrix = Array.isArray(corr.matrix)
                ? corr.matrix as Array<Array<number | null>> : [];
            const head = `<tr><th>—</th>${
                labels.map((item) => `<th>${esc(item)}</th>`).join('')}</tr>`;
            const body = matrix.map((row, index) => `<tr><th>${
                esc(labels[index])}</th>${row.map((value) => {
                    const ratio = Math.max(-1, Math.min(1, Number(value) || 0));
                    const color = ratio >= 0
                        ? `rgba(38,166,154,${0.08 + ratio * 0.5})`
                        : `rgba(239,83,80,${0.08 + (-ratio) * 0.5})`;
                    return `<td style="background:${color}">${
                        num(value, 3)}</td>`;
                }).join('')}</tr>`).join('');
            const pairs = Array.isArray(corr.pairs)
                ? corr.pairs as Array<Record<string, any>> : [];
            const pairHtml = pairs.length
                ? table(['左', '右', 'r'], pairs.map((pair) => [
                    esc(pair.left), esc(pair.right), num(pair.corr, 3),
                ]))
                : '<div class="desk-suite-hint">没有超过阈值的因子对 ✓</div>';
            corrHtml = `<div class="desk-suite-table-wrap">
                <table class="desk-suite-table heatmap">
                    <thead>${head}</thead><tbody>${body}</tbody>
                </table></div>${pairHtml}`;
        }
        box.innerHTML = `
        <section class="desk-suite-card">
            <h3>多因子评估 <span class="desk-suite-state live">${
                factors.length} 个因子</span></h3>
            <div class="desk-suite-hint">
                每个「指标 / Line」独立算 IC；|IC| / |ICIR| / 单调性仍按单因子
                门槛判定。相关性 ≥ 阈值说明信息重复，考虑删掉一个。
            </div>
            ${table(['因子', '主 horizon', 'IC', 'ICIR', '单调性', '换手', '判定'],
                rows)}
            <h3 style="margin-top:12px">因子相关性 <span class="desk-muted">${
                num(corr?.threshold, 2)}</span></h3>
            ${corrHtml}
        </section>`;
    }

    private renderFactorCorr(): void {
        const box = this.element.querySelector('#lab-fc-out');
        if (!box) return;
        const result = (this.data.factorCorr || {}) as Record<string, any>;
        const labels = Array.isArray(result.labels)
            ? result.labels as string[] : [];
        const matrix = Array.isArray(result.matrix)
            ? result.matrix as Array<Array<number | null>> : [];
        if (!labels.length) {
            box.innerHTML = '';
            return;
        }
        const head = `<tr><th>—</th>${
            labels.map((item) => `<th>${esc(item)}</th>`).join('')}</tr>`;
        const body = matrix.map((row, index) => `<tr><th>${
            esc(labels[index])}</th>${row.map((value) => {
                const ratio = Math.max(-1, Math.min(1, Number(value) || 0));
                const color = ratio >= 0
                    ? `rgba(38,166,154,${0.08 + ratio * 0.5})`
                    : `rgba(239,83,80,${0.08 + (-ratio) * 0.5})`;
                return `<td style="background:${color}">${
                    num(value, 3)}</td>`;
            }).join('')}</tr>`).join('');
        const pairs = (result.pairs || []) as Array<Record<string, any>>;
        box.innerHTML = `<section class="desk-suite-card">
            <h3>相关系数矩阵 <span class="desk-muted">阈值 ${
                num(result.threshold, 2)}</span></h3>
            <div class="desk-suite-table-wrap">
                <table class="desk-suite-table heatmap">
                    <thead>${head}</thead><tbody>${body}</tbody>
                </table>
            </div>
            <h3 style="margin-top:12px">高相关因子对</h3>
            ${table(['左', '右', 'r'], pairs.map((row) => [
                esc(row.left), esc(row.right), num(row.corr, 3),
            ]), '没有超过阈值的因子对 ✓')}
        </section>`;
    }

    // ------------------------------------------------------------ 渲染：Walk-forward
    private renderWalkforward(): void {
        const box = this.element.querySelector('#lab-wf-out');
        if (!box) return;
        const result = (this.data.walkforward || {}) as Record<string, any>;
        const summary = (result.summary || {}) as Record<string, any>;
        if (!summary || summary.n_windows === undefined) {
            box.innerHTML = '';
            return;
        }
        const oos = (result.oos || []) as number[];
        const windows = (result.windows || []) as Array<Record<string, any>>;
        const stability = (result.stability || []) as Array<
            Record<string, any>>;
        box.innerHTML = `
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>样本外摘要 <span class="desk-muted">${
                    esc(result.mode || '')}</span></h3>
                <div class="desk-suite-kv">
                    <span>窗口 <b>${num(summary.n_windows, 0)}</b></span>
                    <span>样本 <b>${num(summary.n_obs, 0)}</b></span>
                    <span>夏普 <b>${num(summary.sharpe, 2)}</b></span>
                    <span>回撤 <b>${num(summary.max_drawdown, 3)}</b></span>
                    <span>累计收益 <b>${num(summary.total_return, 3)}</b></span>
                    <span>正收益窗口 <b>${
                        num(summary.positive_window_ratio, 3)}</b></span>
                </div>
                ${this.sparkline(oos)}
                <div class="desk-suite-hint">
                    曲线 = 各测试窗收益按顺序拼接（样本外净值）。
                </div>
            </section>
            <section class="desk-suite-card">
                <h3>参数稳定性</h3>
                ${table(['参数', '均值', '标准差', 'min', 'max', 'cv'],
                    stability.map((row) => [
                        esc(row.param), num(row.mean, 4), num(row.std, 4),
                        num(row.min, 4), num(row.max, 4), num(row.cv, 3),
                    ]), '窗口没有返回参数（固定参数策略）')}
            </section>
        </div>
        <section class="desk-suite-card">
            <h3>窗口明细</h3>
            ${table(['#', '训练', '测试', '夏普', '收益', '参数'],
                windows.map((row) => [
                    num(row.window, 0),
                    esc(`${row.train_start_time ?? row.train_start ?? ''} ~ `
                        + `${row.train_end_time ?? row.train_end ?? ''}`),
                    esc(`${row.test_start_time ?? row.test_start ?? ''} ~ `
                        + `${row.test_end_time ?? row.test_end ?? ''}`),
                    num(row.sharpe, 3), num(row.total_return, 4),
                    esc(JSON.stringify(row.params || {})),
                ]), '还没有窗口')}
        </section>`;
    }

    /** 迷你净值曲线（样本外收益 → 累计曲线 ✓） */
    private sparkline(values: number[]): string {
        const clean = values.filter((item) => Number.isFinite(item));
        if (clean.length < 2) return '';
        const width = 640;
        const height = 140;
        const pad = 8;
        let equity = 1;
        const points = clean.map((item) => (equity *= 1 + item));
        const min = Math.min(...points);
        const max = Math.max(...points);
        const span = max - min || 1;
        const step = (width - pad * 2) / (points.length - 1);
        const coords = points.map((item, index) => {
            const x = pad + index * step;
            const y = height - pad
                - ((item - min) / span) * (height - pad * 2);
            return `${x.toFixed(1)},${y.toFixed(1)}`;
        }).join(' ');
        return `<svg viewBox="0 0 ${width} ${height}" class="lab-spark"
            preserveAspectRatio="none"><polyline points="${coords}"
            fill="none" stroke="currentColor" stroke-width="1.6"/></svg>`;
    }

    // ------------------------------------------------------------ 渲染：过拟合
    private renderOverfit(): void {
        const box = this.element.querySelector('#lab-of-out');
        if (!box) return;
        const result = (this.data.overfit || {}) as Record<string, any>;
        if (!result.dsr) {
            box.innerHTML = '';
            return;
        }
        const dsr = (result.dsr || {}) as Record<string, any>;
        const pbo = (result.pbo || null) as Record<string, any> | null;
        const ci = (result.ci || null) as Record<string, any> | null;
        const risk = String(result.risk || '未知');
        const badge = `<span class="desk-suite-state ${
            LAB_RISK_CLASS[risk] || 'muted'}">${esc(risk)}风险</span>`;

        const cells: Array<[string, string]> = [
            ['年化夏普', num(dsr.sharpe_annual, 3)],
            ['单期夏普', num(dsr.sharpe_period, 4)],
            ['PSR', num(dsr.psr, 3)],
            ['DSR', num(dsr.dsr, 3)],
            ['运气基准（年化）', num(dsr.sr_benchmark_annual, 3)],
            ['尝试次数 N', num(dsr.n_trials, 0)],
        ];
        const summary = cells.map(([label, value]) =>
            `<span>${esc(label)} <b>${esc(value)}</b></span>`).join('');

        const pboLine = pbo
            ? `<div class="desk-suite-kv">
                   <span>PBO <b>${num(pbo.pbo, 3)}</b></span>
                   <span>切分 <b>${num(pbo.n_splits, 0)}</b></span>
                   <span>组合 <b>${num(pbo.n_combos, 0)}</b></span>
                   <span>样本外中位排名 <b>${num(pbo.median_oos_rank, 3)}</b></span>
               </div>
               <div class="desk-suite-hint">${
                    Number(pbo.pbo) <= 0.1
                        ? 'PBO ≤ 0.10：样本内最优在样本外大概率仍在前列 ✓'
                        : 'PBO 偏高：样本内最优在样本外容易掉队，先简化参数 / 补样本外 ✗'
               }</div>`
            : '<div class="desk-suite-hint">没给收益率矩阵 → 不算 PBO。</div>';

        const ciLine = ci
            ? `<div class="desk-suite-kv">
                   <span>bootstrap 夏普 <b>${num(ci.estimate, 3)}</b></span>
                   <span>95% 区间 <b>${num(ci.low, 3)} ~ ${num(ci.high, 3)}</b></span>
                   <span>重采样 <b>${num(ci.n_boot, 0)}</b></span>
               </div>`
            : '';

        const verdict = dsr.significant
            ? '<span class="desk-suite-state good">DSR 显著</span>'
            : '<span class="desk-suite-state bad">DSR 不显著</span>';

        box.innerHTML = `
            <div class="desk-suite-grid">
                <section class="desk-suite-card">
                    <h3>显著性 ${verdict} ${badge}</h3>
                    <div class="desk-suite-kv">${summary}</div>
                    <div class="desk-suite-hint">
                        DSR ≥ 0.95 才算显著；本次样本 ${num(result.n_obs, 0)} 个。
                    </div>
                </section>
                <section class="desk-suite-card">
                    <h3>过拟合概率（PBO）</h3>
                    ${pboLine}
                    ${ciLine}
                </section>
            </div>`;
    }

    // ------------------------------------------------------------ 渲染：参数扫描
    private renderScan(): void {
        const box = this.element.querySelector('#lab-sc-out');
        if (!box) return;
        const result = (this.data.scan || {}) as Record<string, any>;
        if (!result.plateau) {
            box.innerHTML = '';
            return;
        }
        const plateau = (result.plateau || {}) as Record<string, any>;
        const verdict = String(plateau.verdict || 'unknown');
        const cls = verdict === 'plateau' ? 'good'
            : (verdict === 'spike' ? 'bad' : 'live');
        const label = verdict === 'plateau' ? '平原（可接受）'
            : (verdict === 'spike' ? '尖峰（过拟合）' : '一般 / 未知');
        const best = (result.best || {}) as Record<string, any>;
        const params = (result.param_cols || []) as string[];
        const objective = String(result.objective || '目标');
        const bestText = params
            .map((name) => `${name}=${String(best[name] ?? '—')}`).join(', ');

        const topRows = ((result.top || []) as Array<Record<string, any>>)
            .map((row, index) => [
                String(index + 1),
                esc(params.map((name) => `${name}=${row[name]}`).join(', ')),
                num(row[objective], 4),
            ]);

        box.innerHTML = `
            <div class="desk-suite-grid">
                <section class="desk-suite-card">
                    <h3>判定 <span class="desk-suite-state ${cls}">${
                        esc(label)}</span></h3>
                    <div class="desk-suite-kv">
                        <span>最优 <b>${esc(bestText)}</b></span>
                        <span>目标值 <b>${num(plateau.best_value, 4)}</b></span>
                        <span>邻居均值 <b>${num(plateau.neighbor_mean, 4)}</b></span>
                        <span>比值 <b>${num(plateau.ratio, 3)}</b></span>
                        <span>邻居数 <b>${num(plateau.n_neighbors, 0)}</b></span>
                    </div>
                    <div class="desk-suite-hint">
                        比值 = 邻居均值 / 最优值。≥ 0.5 平原，&lt; 0.3 尖峰。
                    </div>
                    <h3 style="margin-top:12px">前 ${topRows.length} 名</h3>
                    ${table(['#', '参数', objective], topRows)}
                </section>
                <section class="desk-suite-card">
                    <h3>参数热力图 <span class="desk-muted">${
                        esc(params.slice(0, 2).join(' × '))}</span></h3>
                    ${this.scanHeatmap(result)}
                </section>
            </div>`;
        const cellBox = this.element.querySelector('#lab-sc-cell');
        if (cellBox) cellBox.innerHTML = this.scanCellHtml(result);
    }

    /** 两个参数 → 热力图；点击格子可展开单格 ✓ */
    private scanHeatmap(result: Record<string, any>): string {
        const grid = result.grid as Record<string, any> | undefined;
        if (grid && Array.isArray(grid.xs) && Array.isArray(grid.ys)
                && Array.isArray(grid.values)) {
            return this.scanGridHeatmap(grid);
        }
        const rows = (result.rows || []) as Array<Record<string, any>>;
        const params = (result.param_cols || []) as string[];
        const objective = String(result.objective || '');
        if (rows.length < 2 || params.length < 2 || !objective) {
            return '<div class="desk-suite-empty">'
                + '至少要有 2 个参数列才能画热力图。</div>';
        }
        const xName = params[0];
        const yName = params[1];
        const sortValues = (values: string[]): string[] =>
            values.sort((left, right) => {
                const a = Number(left);
                const b = Number(right);
                if (Number.isFinite(a) && Number.isFinite(b)) return a - b;
                return left.localeCompare(right);
            });
        const xs = sortValues(Array.from(new Set(
            rows.map((row) => String(row[xName])))));
        const ys = sortValues(Array.from(new Set(
            rows.map((row) => String(row[yName])))));
        const gridMap = new Map<string, {value: number; index: number}>();
        rows.forEach((row, index) => {
            const value = Number(row[objective]);
            if (!Number.isFinite(value)) return;
            gridMap.set(`${String(row[yName])}|${String(row[xName])}`,
                {value, index});
        });
        const all = Array.from(gridMap.values()).map((item) => item.value);
        if (!all.length) {
            return '<div class="desk-suite-empty">扫描表里没有可用的目标值。</div>';
        }
        const low = Math.min(...all);
        const high = Math.max(...all);
        const span = high - low || 1;
        const body = ys.map((y) => `<tr><th>${esc(y)}</th>${
            xs.map((x) => {
                const cell = gridMap.get(`${y}|${x}`);
                if (!cell) {
                    return '<td class="muted">—</td>';
                }
                const ratio = (cell.value - low) / span;
                const color = `rgba(38,166,154,${0.12 + ratio * 0.68})`;
                return `<td data-scan-cell="${cell.index}"
                    style="background:${color};cursor:pointer">${
                    num(cell.value, 3)}</td>`;
            }).join('')}</tr>`).join('');
        return `<div class="desk-suite-table-wrap">
            <table class="desk-suite-table heatmap">
                <thead><tr><th>${esc(yName)} | ${esc(xName)}</th>${
                    xs.map((x) => `<th>${esc(x)}</th>`).join('')}</tr></thead>
                <tbody>${body}</tbody>
            </table></div>`;
    }

    private scanGridHeatmap(grid: Record<string, any>): string {
        const xs = (grid.xs || []) as Array<string | number>;
        const ys = (grid.ys || []) as Array<string | number>;
        const values = (grid.values || []) as Array<Array<number | null>>;
        const cells = Array.isArray(grid.cells)
            ? grid.cells as Array<Record<string, any>> : [];
        const cellMap = new Map<string, Record<string, any>>();
        for (const cell of cells) {
            cellMap.set(`${String(cell.y ?? '')}|${String(cell.x ?? '')}`,
                cell);
        }
        const all = values
            .flatMap((row) => row || [])
            .map((value) => Number(value))
            .filter((value) => Number.isFinite(value));
        if (!xs.length || !ys.length || !all.length) {
            return '<div class="desk-suite-empty">'
                + '扫描表里没有可用的目标值。</div>';
        }
        const low = Math.min(...all);
        const high = Math.max(...all);
        const span = high - low || 1;
        const body = ys.map((y, yi) => `<tr><th>${esc(String(y))}</th>${
            xs.map((x, xi) => {
                const raw = values[yi]?.[xi];
                const value = Number(raw);
                if (raw === null || raw === undefined
                        || !Number.isFinite(value)) {
                    return '<td class="muted">—</td>';
                }
                const ratio = (value - low) / span;
                const color = `rgba(38,166,154,${0.12 + ratio * 0.68})`;
                const cell = cellMap.get(`${String(y)}|${String(x)}`);
                const index = cell && cell.index !== undefined
                    ? Number(cell.index) : -1;
                const active = index >= 0 && index === this.scanCellIndex;
                const attrs = index >= 0
                    ? ` data-scan-cell="${index}"` : '';
                const outline = active
                    ? 'outline:2px solid var(--desk-accent,#3b82f6);'
                        + 'outline-offset:-2px;' : '';
                const title = cell
                    ? Object.keys(cell.params || {})
                        .map((key) => `${key}=${String(
                            cell.params[key] ?? '')}`).join(', ')
                    : '';
                return `<td${attrs} style="background:${color};`
                    + `cursor:pointer;${outline}" title="${
                        esc(title)}">${num(value, 3)}</td>`;
            }).join('')}</tr>`).join('');
        return `<div class="desk-suite-table-wrap">
            <table class="desk-suite-table heatmap">
                <thead><tr><th>${esc(String(grid.y ?? ''))} | ${
                    esc(String(grid.x ?? ''))}</th>${
                    xs.map((x) => `<th>${esc(String(x))}</th>`).join('')}
                </tr></thead><tbody>${body}</tbody>
            </table></div>`;
    }

    // ------------------------------------------------------------ 渲染：实验与发布
    private loadExperiments(force = false): void {
        if (!force && this.data.ledger && this.data.pipeline
            && this.data.wizard) {
            this.renderExperiments();
            return;
        }
        this.setStatus('lab-exp-status', '读取实验与发布状态…');
        this.options.onCommand('lab_ledger', { action: 'list' });
        this.options.onCommand('lab_snapshot', { action: 'list' });
        const state = (this.data.researchLayers || {}) as Record<string, any>;
        this.options.onCommand('research_layer', {
            action: 'list',
            ...(state.symbol ? { symbol: String(state.symbol) } : {}),
            ...(state.local
                ? { local: true, page: String(state.page || '') }
                : (state.page ? { page: String(state.page) } : {})),
            cell: Number(state.cell || 0) || 0,
        });
        this.options.onCommand('lab_pipeline', { action: 'status' });
        this.options.onCommand('lab_wizard', { action: 'status' });
        this.options.onCommand('lab_templates', { action: 'list' });
    }

    private runBatchExperiments(): void {
        if (!this.lastStrategySpec) {
            window.alert(p7T('先生成策略并回测'));
            return;
        }
        const select = this.input('batch-horizons') as HTMLSelectElement | null;
        const horizons = select
            ? Array.from(select.selectedOptions).map((item) =>
                Number(item.value)).filter((item) => item > 0)
            : [1];
        if (!horizons.length) {
            window.alert(p7T('至少选择一个持有期'));
            return;
        }
        const groups = this.number('batch-groups', 5);
        const specs = horizons.map((horizon) => ({
            ...this.lastStrategySpec,
            name: `${String(this.lastStrategySpec?.name || 'Strategy')}_h${horizon}_g${groups}`,
            horizon,
            n_groups: groups,
            rebalance: horizon,
        }));
        this.showWait('批量实验',
            `正在跑 ${specs.length} 组策略回测…`);
        this.runAfterPaint(() => this.options.onCommand(
            'lab_batch', { specs }));
    }

    private printHtml(html: string): void {
        const win = window.open('', '_blank');
        if (!win) {
            window.alert(p7T('浏览器阻止了新窗口，请允许弹窗'));
            return;
        }
        win.document.write(html);
        win.document.close();
        win.focus();
        win.print();
    }

    private updatePdfLogoPreview(): void {
        const preview = this.element.querySelector<HTMLImageElement>(
            '[data-pdf-logo-preview]');
        const box = this.element.querySelector<HTMLElement>(
            '[data-pdf-logo-box]');
        if (!preview || !box) return;
        const width = this.value('pdf-logo-width') || '42mm';
        const height = this.value('pdf-logo-height') || '10mm';
        preview.src = this.pdfLogoData || this.value('pdf-logo');
        preview.style.objectFit = this.value('pdf-logo-fit') || 'contain';
        preview.style.objectPosition = this.value('pdf-logo-align') || 'center';
        box.style.width = width;
        box.style.height = height;
    }

    /** 账户权益采样历史：每次带入账户时记一条，最多 200 条 ✓ */
    private recordAccountHistory(result: Record<string, any>): void {
        if (Array.isArray(result.history)) {
            this.data.accountHistory = result.history;
            try {
                window.localStorage.setItem('minibt.lab.account_history',
                    JSON.stringify(result.history));
            } catch { /* ignore */ }
            return;
        }
        const rows = (result.accounts || []) as Array<Record<string, any>>;
        if (!rows.length && result.balance !== undefined) {
            rows.push({ label: result.label || '账户',
                balance: result.balance });
        }
        if (!rows.length) return;
        const history = (this.data.accountHistory || []) as Array<
            Record<string, any>>;
        history.push({
            time: new Date().toISOString(),
            accounts: rows.map((row) => ({
                key: String(row.key || row.label || ''),
                label: String(row.label || row.key || ''),
                balance: Number(row.balance),
            })),
        });
        this.data.accountHistory = history.slice(-200);
        try {
            window.localStorage.setItem('minibt.lab.account_history',
                JSON.stringify(this.data.accountHistory));
        } catch { /* ignore */ }
    }

    private accountHistoryNames(): string[] {
        return Array.from(new Set(((this.data.accountHistory || []) as Array<
            Record<string, any>>).flatMap((item) =>
            ((item.accounts || []) as Array<Record<string, any>>)
                .map((row) => String(row.label || row.key || '')))));
    }

    private refreshFlashPresetButtons(): void {
        this.element.querySelectorAll<HTMLElement>(
            '[data-lab-run="gpg-flash-preset"]').forEach((button) => {
                const active = Number(button.dataset.duration)
                    === this.gpgFlashDurationMs;
                button.classList.toggle('lab-flash-active', active);
                const direction = this.gpgFlashDirectionOverride === 'auto'
                    ? themeMode(this.theme)
                    : this.gpgFlashDirectionOverride;
                button.classList.toggle('lab-flash-light',
                    active && direction === 'light');
                button.classList.toggle('lab-flash-dark',
                    active && direction === 'dark');
                button.classList.toggle('lab-flash-left',
                    active && direction === 'left');
                button.classList.toggle('lab-flash-right',
                    active && direction === 'right');
                button.setAttribute('aria-pressed', String(active));
            });
    }

    private resetEscScope(scope: 'template' | 'log'): void {
        this.gpgEscConfirmSkips[scope] = false;
        try {
            window.sessionStorage.removeItem(
                `minibt.lab.gpg_esc_skip_${scope}`);
        } catch { /* ignore */ }
        this.refreshEscStatus();
        this.refreshResetStatus();
        this.setStatus('lab-pf-status',
            scope === 'template' ? '模板 ESC 免提示已重置'
                : '日志 ESC 免提示已重置');
    }

    private refreshEscStatus(): void {
        const label = this.element.querySelector<HTMLElement>(
            '[data-gpg-esc-status]');
        if (label) {
            label.textContent = `ESC 免提示：模板 ${
                this.gpgEscConfirmSkips.template ? '开' : '关'} / 日志 ${
                this.gpgEscConfirmSkips.log ? '开' : '关'}`;
        }
    }

    private setShakeDirection(value: string): void {
        this.gpgShakeDirectionOverride =
            value === 'left' || value === 'right' ? value : 'auto';
        if (this.gpgShakeDirectionOverride !== 'auto') {
            this.gpgShakeDirection = this.gpgShakeDirectionOverride;
        } else {
            this.gpgShakeDirection = themeMode(this.theme) === 'light' ? 'right' : 'left';
        }
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_shake_direction',
                this.gpgShakeDirectionOverride);
        } catch { /* ignore */ }
        this.renderPortfolio();
    }

    private setShakePx(value: number): void {
        const previous = this.gpgShakePx;
        this.gpgShakePx = Math.min(20, Math.max(1, Number(value) || 3));
        this.gpgShakeDirection = this.gpgShakeDirectionOverride !== 'auto'
            ? this.gpgShakeDirectionOverride
            : (this.gpgShakePx >= previous ? 'right' : 'left');
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_shake_px',
                String(this.gpgShakePx));
        } catch { /* ignore */ }
        this.applyShakeSetting();
        this.element.querySelectorAll<HTMLElement>(
            '[data-lab-run="gpg-shake-preset"]').forEach((button) =>
            button.classList.toggle('lab-range-active',
                Number(button.dataset.px) === this.gpgShakePx));
    }

    private hideConflictDropLine(): void {
        document.querySelector<HTMLElement>('[data-conflict-drop-line]')
            ?.style.setProperty('display', 'none');
    }

    private applyShakeSetting(): void {
        document.documentElement.style.setProperty(
            '--lab-shake-px', `${this.gpgShakePx}px`);
    }

    private localStamp(): string {
        const date = new Date();
        const pad = (value: number): string =>
            String(value).padStart(2, '0');
        return `${date.getFullYear()}${pad(date.getMonth() + 1)}${
            pad(date.getDate())}T${pad(date.getHours())}${
            pad(date.getMinutes())}${pad(date.getSeconds())}`;
    }

    private applyRotateAmplitude(): void {
        document.documentElement.style.setProperty(
            '--lab-rotate-amplitude',
            `${this.gpgResetRotateDeg * 3.6}deg`);
    }

    private setResetRotate(value: number): void {
        const raw = Number(value) || 0;
        this.gpgResetRotateDeg = Math.min(30, Math.max(0, raw));
        if (raw !== this.gpgResetRotateDeg) {
            this.setStatus('lab-pf-status',
                '旋转幅度限制在 0 ~ 30°');
            const input = this.input('gpg-reset-rotate') as
                HTMLInputElement | null;
            if (input) {
                input.classList.remove('lab-input-shake');
                void input.offsetWidth;
                input.classList.add('lab-input-shake');
                window.setTimeout(() => input.classList.remove(
                    'lab-input-shake'), 320);
            }
        }
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_reset_rotate_deg',
                String(this.gpgResetRotateDeg));
        } catch { /* ignore */ }
        this.applyRotateAmplitude();
        this.element.querySelectorAll<HTMLElement>(
            '[data-lab-run="gpg-reset-rotate-preset"]')
            .forEach((button) => button.classList.toggle(
                'lab-range-active',
                Number(button.dataset.deg) === this.gpgResetRotateDeg));
    }

    private resetRotate(): string {
        const span = this.gpgResetRotateDeg;
        return `${(Math.random() * span * 2 - span).toFixed(1)}deg`;
    }

    private refreshResetStatus(): void {
        const label = this.element.querySelector<HTMLElement>(
            '[data-gpg-reset-status]');
        if (label) {
            label.innerHTML = `<span data-gpg-reset-icon class="lab-reset-switch ${
                this.gpgResetConfirmSkip ? 'lab-reset-on' : 'lab-reset-off'
            }" style="--lab-reset-rotate:${this.resetRotate()}">${
                this.gpgResetConfirmSkip
                ? '🔕' : '🔔'}</span> 重置免提示：${
                this.gpgResetConfirmSkip ? '已开启' : '未开启'}`;
        }
    }

    private cacheKeyVersions(): number[] {
        const all = Array.from({length: this.gpgCacheKeyVersion},
            (_, index) => index + 1);
        const ordered = [...this.gpgCacheKeyOrder.filter((value) =>
            all.includes(value)), ...all.filter((value) =>
            !this.gpgCacheKeyOrder.includes(value))];
        const unique = Array.from(new Set(ordered));
        return unique.filter((version) => this.gpgShowDisabledCacheKeys
            || !this.gpgDisabledCacheKeys.includes(version));
    }

    private moveCacheKey(version: number, delta: number): void {
        const order = [...this.cacheKeyVersions()];
        const index = order.indexOf(version);
        const to = index + delta;
        if (index < 0 || to < 0 || to >= order.length) return;
        [order[index], order[to]] = [order[to], order[index]];
        this.gpgCacheKeyOrder = order;
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_cache_key_order',
                JSON.stringify(order));
        } catch { /* ignore */ }
        this.renderPortfolio();
    }

    private setCacheKeyVersion(version: number): void {
        if (this.gpgDisabledCacheKeys.includes(version)) {
            this.setStatus('lab-pf-status', `缓存密钥 v${version} 已禁用`);
            return;
        }
        this.gpgCacheKeyVersion = Math.min(99, Math.max(1,
            Math.round(version)));
        this.saveSignatureCache();
        this.renderPortfolio();
        this.setStatus('lab-pf-status',
            `签名缓存密钥：v${this.gpgCacheKeyVersion}`);
    }

    private scheduleUndoLogPage(value: number): void {
        if (this.gpgUndoLogPageTimer !== null) {
            window.clearTimeout(this.gpgUndoLogPageTimer);
        }
        this.gpgUndoLogPageTimer = window.setTimeout(() => {
            this.gpgUndoLogPage = Math.max(0, Math.min(
                this.undoLogPageCount() - 1,
                Math.round(value || 1) - 1));
            this.gpgUndoLogPageTimer = null;
            this.renderPortfolio();
            this.animateUndoLogPage();
        }, 250);
    }

    private animateUndoLogPage(): void {
        const pre = this.element.querySelector<HTMLElement>(
            '[data-gpg-undo-log]');
        if (!pre) return;
        pre.classList.remove('lab-page-flip', 'lab-page-flip-left',
            'lab-page-flip-right');
        void pre.offsetWidth;
        pre.classList.add('lab-page-flip',
            `lab-page-flip-${this.gpgPageFlipDirection}`);
        window.setTimeout(() => {
            pre.classList.remove('lab-page-flip', 'lab-page-flip-left',
                'lab-page-flip-right');
        }, 260);
    }

    private undoLogPageCount(): number {
        return Math.max(1, Math.ceil(this.gpgUndoMigrationLog.length
            / this.gpgUndoLogPageSize));
    }

    private undoMigrationText(): string {
        if (!this.gpgUndoMigrationLog.length) return '没有迁移记录';
        this.gpgUndoLogPage = Math.min(this.gpgUndoLogPage,
            this.undoLogPageCount() - 1);
        const start = this.gpgUndoLogPage * this.gpgUndoLogPageSize;
        return this.gpgUndoMigrationLog
            .slice(start, start + this.gpgUndoLogPageSize)
            .map((row) =>
                `${row.at || ''} ${row.kind} v${row.from} → v${row.to}`)
            .join(String.fromCharCode(10));
    }

    private shortcutHistoryText(): string {
        const rows = this.gpgMigrationLog
            .filter((row) => {
                if (String(row.kind) !== 'shortcut') return false;
                const date = String(row.at || '').slice(0, 10);
                if (this.gpgShortcutHistoryFrom
                    && date < this.gpgShortcutHistoryFrom) return false;
                if (this.gpgShortcutHistoryTo
                    && date > this.gpgShortcutHistoryTo) return false;
                return true;
            }).slice(-5);
        if (!rows.length) return '没有快捷键配置版本记录';
        return rows.map((row) =>
            `${row.at || ''}  v${row.from} → v${row.to}`)
            .join(String.fromCharCode(10));
    }

    private setFocusRingMs(value: number): void {
        this.gpgFocusRingMs = Math.min(2000, Math.max(50,
            Math.round(Number(value) || 280)));
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_focus_ring_ms',
                String(this.gpgFocusRingMs));
        } catch { /* ignore */ }
        this.applyFocusRingSetting();
        this.element.querySelectorAll<HTMLElement>(
            '[data-lab-run="gpg-focus-ring-preset"]').forEach((button) =>
            button.classList.toggle('lab-range-active',
                Number(button.dataset.ms) === this.gpgFocusRingMs));
    }

    private playFocusBeep(): void {
        if (!this.gpgFocusBeep) return;
        try {
            const Ctor = (window as unknown as {
                AudioContext?: typeof AudioContext;
                webkitAudioContext?: typeof AudioContext;
            });
            const Audio = Ctor.AudioContext || Ctor.webkitAudioContext;
            if (!Audio) return;
            const context = new Audio();
            const tone = (frequency: number, offset: number,
                          volume: number, wave: OscillatorType): void => {
                const gain = context.createGain();
                gain.gain.value = volume;
                gain.connect(context.destination);
                const oscillator = context.createOscillator();
                oscillator.type = wave;
                oscillator.frequency.value = frequency;
                oscillator.connect(gain);
                oscillator.start(context.currentTime + offset);
                oscillator.stop(context.currentTime + offset + 0.08);
            };
            tone(this.gpgBeepFreq, 0, this.gpgBeepVolume,
                this.gpgBeepWave);
            if (this.gpgBeepDouble) {
                tone(this.gpgBeepFreq2,
                    this.gpgBeepGapMs / 1000, this.gpgBeepVolume2,
                    this.gpgBeepWave2);
            }
            window.setTimeout(() => void context.close(), 300);
        } catch { /* ignore */ }
    }

    private logUndoMigration(kind: string, from: number, to: number): void {
        this.gpgUndoMigrationLog.push({
            at: new Date().toISOString(), kind, from, to,
        });
        this.gpgUndoMigrationLog = this.gpgUndoMigrationLog.slice(-20);
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_undo_migration_log',
                JSON.stringify(this.gpgUndoMigrationLog));
        } catch { /* ignore */ }
    }

    private setBoundaryPx(value: number): void {
        this.gpgBoundaryPx = Math.min(20, Math.max(1,
            Math.round(Number(value) || 4)));
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_boundary_px',
                String(this.gpgBoundaryPx));
        } catch { /* ignore */ }
        this.applyBoundarySetting();
        this.element.querySelectorAll<HTMLElement>(
            '[data-lab-run="gpg-boundary-preset"]').forEach((button) =>
            button.classList.toggle('lab-range-active',
                Number(button.dataset.px) === this.gpgBoundaryPx));
    }

    private applyBoundarySetting(): void {
        document.documentElement.style.setProperty(
            '--lab-boundary-px', `${this.gpgBoundaryPx}px`);
    }

    private applyFocusRingSetting(): void {
        document.documentElement.style.setProperty(
            '--lab-focus-ring-duration', `${this.gpgFocusRingMs}ms`);
    }

    private sha256(text: string): string {
        const cached = this.undoSignatureCache.get(text);
        if (cached) return cached;
        const bytes = new TextEncoder().encode(text);
        const K = [
            0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5,
            0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
            0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
            0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
            0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc,
            0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
            0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
            0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
            0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
            0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
            0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3,
            0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
            0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5,
            0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
            0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
            0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2,
        ];
        const H = [0x6a09e667, 0xbb67ae85, 0x3c6ef372,
            0xa54ff53a, 0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19];
        const length = bytes.length;
        const blocks = Math.ceil((length + 9) / 64);
        const padded = new Uint8Array(blocks * 64);
        padded.set(bytes);
        padded[length] = 0x80;
        const view = new DataView(padded.buffer);
        const bits = length * 8;
        view.setUint32(padded.length - 8, Math.floor(bits / 0x100000000));
        view.setUint32(padded.length - 4, bits >>> 0);
        const w = new Uint32Array(64);
        const rotr = (value: number, shift: number): number =>
            (value >>> shift) | (value << (32 - shift));
        for (let block = 0; block < blocks; block += 1) {
            const offset = block * 64;
            for (let index = 0; index < 16; index += 1) {
                w[index] = view.getUint32(offset + index * 4);
            }
            for (let index = 16; index < 64; index += 1) {
                const s0 = rotr(w[index - 15], 7)
                    ^ rotr(w[index - 15], 18) ^ (w[index - 15] >>> 3);
                const s1 = rotr(w[index - 2], 17)
                    ^ rotr(w[index - 2], 19) ^ (w[index - 2] >>> 10);
                w[index] = (w[index - 16] + s0 + w[index - 7] + s1)
                    >>> 0;
            }
            let [a, b, c, d, e, f, g, h] = H;
            for (let index = 0; index < 64; index += 1) {
                const S1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
                const ch = (e & f) ^ (~e & g);
                const temp1 = (h + S1 + ch + K[index] + w[index]) >>> 0;
                const S0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
                const maj = (a & b) ^ (a & c) ^ (b & c);
                const temp2 = (S0 + maj) >>> 0;
                h = g; g = f; f = e; e = (d + temp1) >>> 0;
                d = c; c = b; b = a; a = (temp1 + temp2) >>> 0;
            }
            H[0] = (H[0] + a) >>> 0;
            H[1] = (H[1] + b) >>> 0;
            H[2] = (H[2] + c) >>> 0;
            H[3] = (H[3] + d) >>> 0;
            H[4] = (H[4] + e) >>> 0;
            H[5] = (H[5] + f) >>> 0;
            H[6] = (H[6] + g) >>> 0;
            H[7] = (H[7] + h) >>> 0;
        }
        const digest = H.map((value) =>
            value.toString(16).padStart(8, '0')).join('');
        this.undoSignatureCache.set(text, digest);
        while (this.undoSignatureCache.size > 50) {
            const first = this.undoSignatureCache.keys().next().value;
            if (first === undefined) break;
            this.undoSignatureCache.delete(first);
        }
        this.saveSignatureCache();
        return digest;
    }

    private undoSignature(value: Record<string, any>): string {
        const text = Object.keys(value).sort()
            .map((key) => `${key}:${JSON.stringify(value[key])}`)
            .join(';');
        this.gpgSignatureAlgorithm = 'sha256';
        if (this.gpgSignaturePreference === 'fnv1a') {
            this.gpgSignatureAlgorithm = 'fnv1a';
            return this.legacyUndoSignature(value);
        }
        try {
            return this.sha256(text);
        } catch {
            this.gpgSignatureAlgorithm = 'fnv1a';
            return this.legacyUndoSignature(value);
        }
    }

    private cacheKey(version: number): string {
        return `minibt-gpg-cache-v${version}`;
    }

    private encodeCache(text: string): string {
        const version = this.gpgCacheKeyVersion;
        const bytes = new TextEncoder().encode(text);
        const key = this.cacheKey(version);
        const output = new Uint8Array(bytes.length);
        for (let index = 0; index < bytes.length; index += 1) {
            output[index] = bytes[index]
                ^ key.charCodeAt(index % key.length);
        }
        let binary = '';
        for (const byte of output) binary += String.fromCharCode(byte);
        return `v${version}:${btoa(binary)}`;
    }

    private decodeCache(text: string): string {
        if (text.startsWith('[')) return text;
        try {
            const match = /^v(\d+):(.*)$/.exec(text);
            const version = match ? Number(match[1]) : 1;
            const payload = match ? match[2] : text;
            const binary = atob(payload);
            const bytes = new Uint8Array(binary.length);
            const key = this.cacheKey(version);
            for (let index = 0; index < binary.length; index += 1) {
                bytes[index] = binary.charCodeAt(index)
                    ^ key.charCodeAt(index % key.length);
            }
            return new TextDecoder().decode(bytes);
        } catch {
            return '[]';
        }
    }

    private loadSignatureCache(): void {
        try {
            const raw = window.localStorage.getItem(
                'minibt.lab.gpg_signature_cache') || '[]';
            const rows = JSON.parse(this.decodeCache(raw));
            if (Array.isArray(rows)) {
                this.undoSignatureCache = new Map(rows
                    .filter((row) => Array.isArray(row) && row.length === 2)
                    .map((row) => [String(row[0]), String(row[1])] as [string, string])
                    .slice(-50));
            }
        } catch { this.undoSignatureCache = new Map(); }
    }

    private saveSignatureCache(): void {
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_signature_cache',
                this.encodeCache(JSON.stringify(
                    Array.from(this.undoSignatureCache.entries())
                        .slice(-50))));
            window.localStorage.setItem(
                'minibt.lab.gpg_cache_key_version',
                String(this.gpgCacheKeyVersion));
        } catch { /* ignore */ }
    }

    private legacyUndoSignature(value: Record<string, any>): string {
        const text = Object.keys(value).sort()
            .map((key) => `${key}:${JSON.stringify(value[key])}`)
            .join(';');
        let hash = 2166136261;
        for (let index = 0; index < text.length; index += 1) {
            hash ^= text.charCodeAt(index);
            hash = Math.imul(hash, 16777619);
        }
        return (hash >>> 0).toString(16);
    }

    private signedUndoState(payload: Record<string, any>): Record<string, any> {
        const state = {...payload, signature_alg: 'sha256'};
        let signature = this.undoSignature(state);
        if (this.gpgSignatureAlgorithm !== state.signature_alg) {
            state.signature_alg = this.gpgSignatureAlgorithm;
            signature = this.undoSignature(state);
        }
        return {...state, signature};
    }

    private savePrefixUndoState(): boolean {
        if (!this.gpgPrefixUndoTemplates) {
            this.clearPrefixUndoState();
            return false;
        }
        const payload = {
            version: this.gpgUndoStateVersion,
            kind: 'prefix',
            savedAt: new Date().toISOString(),
            templates: this.gpgPrefixUndoTemplates,
            left: this.gpgPrefixUndoLeft,
            paused: this.gpgPrefixUndoPaused,
            deadline: this.gpgPrefixUndoDeadline,
        };
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_prefix_undo_state',
                JSON.stringify(this.signedUndoState(payload)));
            return true;
        } catch { return false; }
    }

    private clearPrefixUndoState(): void {
        try {
            window.localStorage.removeItem(
                'minibt.lab.gpg_prefix_undo_state');
        } catch { /* ignore */ }
    }

    private startPrefixUndoCountdown(): void {
        if (this.gpgPrefixUndoInterval !== null) {
            window.clearInterval(this.gpgPrefixUndoInterval);
        }
        this.gpgPrefixUndoInterval = window.setInterval(() => {
            if (!this.gpgPrefixUndoTemplates) return;
            const button = this.element.querySelector<HTMLElement>(
                '[data-lab-run="gpg-prefix-undo"]');
            if (this.gpgPrefixUndoPaused) {
                if (button) button.textContent =
                    `撤销模板保存 (已暂停 ${
                        this.gpgPrefixUndoLeft}s)`;
                return;
            }
            this.gpgPrefixUndoLeft -= 1;
            if (button) button.textContent =
                `撤销模板保存 (${Math.max(0,
                    this.gpgPrefixUndoLeft)}s)`;
            if (this.gpgPrefixUndoLeft <= 0) {
                if (this.gpgPrefixUndoInterval !== null) {
                    window.clearInterval(this.gpgPrefixUndoInterval);
                    this.gpgPrefixUndoInterval = null;
                }
                this.gpgPrefixUndoTemplates = null;
                this.gpgPrefixUndoPaused = false;
                this.clearPrefixUndoState();
                this.renderPortfolio();
            }
        }, 1000);
    }

    private saveSeedUndoState(): boolean {
        if (this.gpgPreviousSeed === null) {
            this.clearSeedUndoState();
            return false;
        }
        const payload = {
            version: this.gpgUndoStateVersion,
            kind: 'seed',
            savedAt: new Date().toISOString(),
            previousSeed: this.gpgPreviousSeed,
            deadline: this.gpgSeedUndoDeadline,
            ms: this.gpgSeedUndoMs,
            paused: this.gpgSeedUndoPaused,
        };
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_seed_undo_state',
                JSON.stringify(this.signedUndoState(payload)));
            return true;
        } catch { return false; }
    }

    private clearSeedUndoState(): void {
        try {
            window.localStorage.removeItem(
                'minibt.lab.gpg_seed_undo_state');
        } catch { /* ignore */ }
    }

    private startSeedUndoCountdown(): void {
        if (this.gpgSeedUndoInterval !== null) {
            window.clearInterval(this.gpgSeedUndoInterval);
        }
        this.gpgSeedUndoInterval = window.setInterval(() => {
            if (this.gpgPreviousSeed === null) return;
            const button = this.element.querySelector<HTMLElement>(
                '[data-lab-run="gpg-range-seed-undo"]');
            if (this.gpgSeedUndoPaused) {
                if (button) button.textContent =
                    `撤销种子重置 (已暂停 ${
                        Math.round(this.gpgSeedUndoMs)}ms)`;
                return;
            }
            this.gpgSeedUndoMs = Math.max(0,
                this.gpgSeedUndoDeadline - Date.now());
            this.gpgSeedUndoLeft = Math.ceil(this.gpgSeedUndoMs / 1000);
            if (button) button.textContent =
                `撤销种子重置 (${Math.max(0,
                    this.gpgSeedUndoLeft)}s)`;
            if (this.gpgSeedUndoMs <= 0) {
                if (this.gpgSeedUndoInterval !== null) {
                    window.clearInterval(this.gpgSeedUndoInterval);
                    this.gpgSeedUndoInterval = null;
                }
                this.gpgPreviousSeed = null;
                this.gpgSeedUndoPaused = false;
                this.clearSeedUndoState();
                this.renderPortfolio();
            }
        }, 100);
    }

    private setSeedUndoPaused(paused: boolean): void {
        this.gpgSeedUndoPaused = paused;
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_seed_undo_paused',
                paused ? '1' : '0');
        } catch { /* ignore */ }
    }

    private setConflictGrid(value: number): void {
        const previous = this.gpgConflictGrid;
        this.gpgConflictGrid = Math.min(20, Math.max(1,
            Math.round(Number(value) || 4)));
        this.gpgGridDirection = this.gpgConflictGrid >= previous
            ? 'right' : 'left';
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_conflict_grid',
                String(this.gpgConflictGrid));
        } catch { /* ignore */ }
        this.element.querySelectorAll<HTMLElement>(
            '[data-lab-run="gpg-grid-preset"]').forEach((button) =>
            button.classList.toggle('lab-range-active',
                Number(button.dataset.grid) === this.gpgConflictGrid));
    }

    private savePrefixTemplates(): void {
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_prefix_templates',
                JSON.stringify(this.gpgPrefixTemplates));
        } catch { /* ignore */ }
        this.renderPortfolio();
    }

    private conflictListHtml(): string {
        return this.gpgShortcutConflicts.map((item, index) =>
            `<div draggable="true" data-gpg-conflict-item="${index}"
                style="cursor:grab">${esc(item)}
                <button class="desk-suite-link"
                    data-gpg-conflict-up="${index}" title="上移">↑</button>
                <button class="desk-suite-link"
                    data-gpg-conflict-down="${index}" title="下移">↓</button>
                <button class="desk-suite-link"
                    data-gpg-conflict-edit="${index}" title="编辑">✎</button>
                <button class="desk-suite-link"
                    data-gpg-conflict-delete="${index}" title="删除">×</button>
            </div>`).join('');
    }

    private saveShortcutConflicts(): void {
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_shortcut_conflicts',
                JSON.stringify(this.gpgShortcutConflicts));
        } catch { /* ignore */ }
        const list = this.element.querySelector('[data-gpg-conflict-list]');
        if (list) list.innerHTML = this.conflictListHtml();
    }

    private rangeDirection(days: number | 'all'): 'left' | 'right' {
        const offset = days === 'all' ? 0 : days;
        return (this.gpgRangeSeed + offset) % 2 === 0 ? 'left' : 'right';
    }

    private shortcutRangeActive(days: number | 'all'): boolean {
        if (days === 'all') {
            return !this.gpgShortcutHistoryFrom && !this.gpgShortcutHistoryTo;
        }
        const to = new Date();
        const from = new Date(to.getTime() - days * 86400000);
        return this.gpgShortcutHistoryFrom === from.toISOString().slice(0, 10)
            && this.gpgShortcutHistoryTo === to.toISOString().slice(0, 10);
    }

    private focusWarnDetailLines(): string {
        return this.focusWarnEntries()
            .map(([direction, count]) => `${direction}: ${count}${
                (this.gpgFocusWarnIndex.get(direction) ?? -1) < 0
                    ? ' (invalid)' : ''}`)
            .join(String.fromCharCode(10));
    }

    private focusWarnStatsText(): string {
        const total = Array.from(this.gpgFocusWarnCounts.values())
            .reduce((sum, value) => sum + value, 0);
        const invalid = this.focusWarnEntries().filter(([direction]) =>
            (this.gpgFocusWarnIndex.get(direction) ?? -1) < 0).length;
        return `越界去重：${total} 次 / ${
            this.gpgFocusWarned.size} 方向${
            invalid ? ` · 无效 ${invalid}` : ''}`;
    }

    private focusWarnEntries(): Array<[string, number]> {
        return Array.from(this.gpgFocusWarnCounts.entries())
            .filter(([direction]) => !this.gpgFocusInvalidOnly
                || (this.gpgFocusWarnIndex.get(direction) ?? -1) < 0)
            .sort((left, right) => right[1] - left[1]);
    }

    private refreshFocusWarnStats(): void {
        const label = this.element.querySelector<HTMLElement>(
            '[data-gpg-focus-stats]');
        if (label) {
            label.textContent = this.focusWarnStatsText();
            label.title = this.focusWarnDetailLines() || '没有越界记录';
        }
    }

    private levelSourceDetail(): string {
        return this.gpgEnvLevelFromEnv
            ? `环境变量：${this.gpgEnvLevel}；当前：${
                this.gpgCancelLogLevel}；来源：${
                this.gpgUseEnvLevel ? '环境' : '本地'}`
            : `环境变量未设置（默认 WARN）；当前：${
                this.gpgCancelLogLevel}；来源：本地`;
    }

    private copyLevelSource(): void {
        const text = this.levelSourceDetail();
        const clipboard = navigator.clipboard;
        if (clipboard?.writeText) {
            void clipboard.writeText(text).then(() => {
                this.setStatus('lab-pf-status', '级别来源已复制');
                this.toast('级别来源已复制', 'success');
            }).catch(() => {
                window.prompt(p7T('复制级别来源'), text);
            });
        } else {
            window.prompt(p7T('复制级别来源'), text);
        }
    }

    private confirmGpgReset(message: string): boolean {
        if (this.gpgResetConfirmSkip) return true;
        if (!window.confirm(p7T(message))) return false;
        if (window.confirm(p7T('本次会话不再提示重置确认？'))) {
            this.gpgResetConfirmSkip = true;
            try {
                window.sessionStorage.setItem(
                    'minibt.lab.gpg_reset_confirm_skip', '1');
            } catch { /* ignore */ }
            this.refreshResetStatus();
        }
        return true;
    }

    private confirmGpgClear(message: string,
                            scope: 'template' | 'log'): boolean {
        if (this.gpgEscConfirmSkips[scope]) return true;
        if (!window.confirm(p7T(message))) return false;
        if (window.confirm(p7T('本次会话不再提示该页清空确认？'))) {
            this.gpgEscConfirmSkips[scope] = true;
            try {
                window.sessionStorage.setItem(
                    `minibt.lab.gpg_esc_skip_${scope}`, '1');
            } catch { /* ignore */ }
            this.refreshEscStatus();
        }
        return true;
    }

    private setFlashDirection(value: string): void {
        this.gpgFlashDirectionOverride =
            value === 'left' || value === 'right' ? value : 'auto';
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_flash_direction',
                this.gpgFlashDirectionOverride);
        } catch { /* ignore */ }
        this.refreshFlashPresetButtons();
        this.element.querySelectorAll<HTMLElement>(
            '[data-lab-run="gpg-flash-direction-preset"]')
            .forEach((button) => {
                const active = button.dataset.direction ===
                    this.gpgFlashDirectionOverride;
                button.classList.toggle('lab-flash-dir-active', active);
                button.setAttribute('aria-pressed', String(active));
            });
    }

    private setFlashDuration(value: number): void {
        this.gpgFlashDurationMs = Math.max(50, Math.min(5000,
            Math.round(value || 300)));
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_flash_duration_ms',
                String(this.gpgFlashDurationMs));
        } catch { /* ignore */ }
        const input = this.input('gpg-flash-duration') as
            HTMLInputElement | null;
        if (input) input.value = String(this.gpgFlashDurationMs);
        this.refreshFlashPresetButtons();
        this.setStatus('lab-pf-status',
            `闪光时长：${this.gpgFlashDurationMs}ms`);
    }

    private setMigrationPagePending(pending: boolean): void {
        const prev = this.element.querySelector<HTMLButtonElement>(
            '[data-lab-run="gpg-migration-prev"]');
        const next = this.element.querySelector<HTMLButtonElement>(
            '[data-lab-run="gpg-migration-next"]');
        const cancel = this.element.querySelector<HTMLElement>(
            '[data-lab-run="gpg-migration-page-cancel"]');
        if (prev) prev.disabled = pending;
        if (next) next.disabled = pending;
        if (cancel) cancel.style.display = pending ? '' : 'none';
    }

    private cancelMigrationPage(): void {
        if (this.gpgMigrationPageTimer !== null) {
            if (!window.confirm(p7T('取消页码跳转？'))) return;
            if (!window.confirm(p7T('再次确认取消跳页？'))) return;
            window.clearTimeout(this.gpgMigrationPageTimer);
            this.gpgMigrationPageTimer = null;
        }
        const input = this.input('gpg-migration-page') as
            HTMLInputElement | null;
        if (input) input.value = String(this.gpgMigrationPage + 1);
        this.setMigrationPagePending(false);
        this.setStatus('lab-pf-status', '已取消跳页');
    }

    private logGpgMigration(from: number, to: number,
                            kind = 'selection'): void {
        const entry = {at: new Date().toISOString(), from, to, kind};
        this.gpgMigrationLog.push(entry);
        this.gpgMigrationLog = this.gpgMigrationLog.slice(-20);
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_migration_log',
                JSON.stringify(this.gpgMigrationLog));
        } catch { /* ignore */ }
    }

    private scheduleMigrationPage(value: number): void {
        if (this.gpgMigrationPageTimer !== null) {
            window.clearTimeout(this.gpgMigrationPageTimer);
        }
        this.setMigrationPagePending(true);
        this.setStatus('lab-pf-status', '页码跳转中…');
        this.gpgMigrationPageTimer = window.setTimeout(() => {
            const pages = this.gpgMigrationPageCount();
            this.gpgMigrationPage = Math.max(0,
                Math.min(pages - 1, Math.round(value || 1) - 1));
            this.gpgMigrationPageTimer = null;
            this.setMigrationPagePending(false);
            this.renderPortfolio();
            this.setStatus('lab-pf-status',
                `已跳转到第 ${this.gpgMigrationPage + 1} 页`);
        }, 300);
    }

    private gpgMigrationStatsHtml(): string {
        const rows = this.gpgMigrationRows();
        const counts = new Map<string, number>();
        for (const row of rows) {
            const kind = String(row.kind || 'selection');
            counts.set(kind, (counts.get(kind) || 0) + 1);
        }
        const max = Math.max(...counts.values(), 1);
        return Array.from(counts.entries())
            .sort((left, right) => this.gpgMigrationSort === 'desc'
                ? right[1] - left[1] : left[1] - right[1])
            .map(([kind, count], index) =>
            `<span data-gpg-migration-kind="${esc(kind)}"
                style="animation-delay:${index * 40}ms"
                class="lab-mig-stat lab-mig-${esc(kind)}${
                    this.gpgMigrationKind === kind ? ' active' : ''}"
                style="display:inline-flex;align-items:center;gap:4px;
                margin-right:8px;font-size:11px;cursor:pointer">${esc(kind)}
                <i style="display:inline-block;height:6px;border-radius:3px;
                background:var(--desk-accent,#2962ff);width:${
                    Math.max(4, count / max * 60)}px"></i>
                ${count}</span>`).join('');
    }

    private gpgMigrationRows(): Array<Record<string, any>> {
        return this.gpgMigrationLog.filter((row) => {
            if (this.gpgMigrationKind !== 'all'
                && String(row.kind || 'selection')
                    !== this.gpgMigrationKind) return false;
            if (this.gpgMigrationFilter !== 'all'
                && String(row.to) !== this.gpgMigrationFilter) return false;
            const date = String(row.at || '').slice(0, 10);
            if (this.gpgMigrationFrom && date < this.gpgMigrationFrom) {
                return false;
            }
            if (this.gpgMigrationTo && date > this.gpgMigrationTo) {
                return false;
            }
            return true;
        });
    }

    private gpgMigrationPageCount(): number {
        return Math.max(1, Math.ceil(this.gpgMigrationRows().length
            / this.gpgMigrationPageSize));
    }

    private gpgMigrationPageRows(): Array<Record<string, any>> {
        const pages = this.gpgMigrationPageCount();
        this.gpgMigrationPage = Math.max(0,
            Math.min(pages - 1, this.gpgMigrationPage));
        const start = this.gpgMigrationPage * this.gpgMigrationPageSize;
        return this.gpgMigrationRows().slice(start,
            start + this.gpgMigrationPageSize);
    }

    private scrollToError(input: HTMLInputElement | null): void {
        if (!input || !this.gpgErrorScroll) return;
        if (document.activeElement !== input) {
            input.scrollIntoView({block: 'nearest',
                behavior: this.reducedMotion() ? 'auto'
                    : this.gpgErrorScrollModes[themeMode(this.theme)]});
        }
    }

    private refreshThresholdHint(): void {
        const warn = this.input('gpg-undo-warn') as HTMLInputElement | null;
        const danger = this.input('gpg-undo-danger') as HTMLInputElement
            | null;
        const hint = this.element.querySelector<HTMLElement>(
            '[data-gpg-threshold-hint]');
        if (!hint) return;
        const warnValue = Number(warn?.value);
        const dangerValue = Number(danger?.value);
        warn?.classList.remove('lab-threshold-invalid');
        danger?.classList.remove('lab-threshold-invalid');
        if (!Number.isFinite(warnValue) || warnValue <= 0 || warnValue >= 1
            || !Number.isFinite(dangerValue) || dangerValue <= 0
            || dangerValue >= 1) {
            hint.textContent = '阈值必须在 0 与 1 之间';
            if (!Number.isFinite(warnValue) || warnValue <= 0
                || warnValue >= 1) {
                warn?.classList.add('lab-threshold-invalid');
                this.scrollToError(warn ?? null);
            }
            if (!Number.isFinite(dangerValue) || dangerValue <= 0
                || dangerValue >= 1) {
                danger?.classList.add('lab-threshold-invalid');
                this.scrollToError(danger ?? null);
            }
        } else if (dangerValue >= warnValue) {
            hint.textContent = '危险阈值必须小于警告阈值';
            danger?.classList.add('lab-threshold-invalid');
            this.scrollToError(danger ?? null);
        } else {
            hint.textContent = '';
        }
    }

    private validateThresholdInput(input: HTMLInputElement): void {
        const value = Number(input.value);
        const valid = Number.isFinite(value) && value > 0 && value < 1;
        input.classList.toggle('lab-threshold-invalid', !valid);
        const hint = this.element.querySelector<HTMLElement>(
            '[data-gpg-threshold-hint]');
        if (hint) {
            hint.textContent = valid ? ''
                : '阈值必须在 0 与 1 之间';
        }
        this.refreshThresholdHint();
    }

    private undoBarColor(remaining: number): string {
        const ratio = remaining / Math.max(1, this.gpgUndoTotalMs);
        return ratio > this.gpgUndoWarn ? '#26a69a'
            : (ratio > this.gpgUndoDanger ? '#f6c343' : '#ef5350');
    }

    private updateUndoBar(remaining: number): void {
        const bar = this.element.querySelector<HTMLElement>(
            '.lab-undo-bar span');
        if (!bar) return;
        bar.style.width = `${Math.min(100, Math.max(0,
            remaining / this.gpgUndoTotalMs * 100))}%`;
        bar.style.background = this.undoBarColor(remaining);
    }

    private formatSeconds(seconds: number): string {
        const value = Math.max(0, Math.round(seconds));
        const minutes = Math.floor(value / 60);
        const rest = value % 60;
        return minutes ? `${minutes}m ${rest}s` : `${rest}s`;
    }

    private saveGpgHighlightSelection(): void {
        this.gpgHighlightSelections[this.gpgHighlightUnit] = {
            anchor: this.gpgHighlightAnchor,
            focus: this.gpgHighlightFocus,
            rangeStart: this.gpgHighlightRangeStart,
            rangeEnd: this.gpgHighlightRangeEnd,
            direction: this.gpgHighlightDirection,
        };
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_highlight_selection',
                JSON.stringify({
                    version: this.gpgSelectionVersion,
                    selections: this.gpgHighlightSelections,
                }));
        } catch { /* ignore */ }
    }

    private restoreGpgHighlightSelection(): void {
        const input = this.input('gpg-highlight-ms') as
            HTMLInputElement | null;
        if (!input || this.gpgHighlightDirection === 'none') return;
        try {
            const a = Math.min(this.gpgHighlightAnchor,
                input.value.length);
            const f = Math.min(this.gpgHighlightFocus, input.value.length);
            input.setSelectionRange(Math.min(a, f), Math.max(a, f),
                a > f ? 'backward' : 'forward');
        } catch { /* number input 不支持选区 */ }
    }

    private addGpgSearchHistory(value: string): void {
        const text = value.trim();
        if (!text) return;
        this.gpgSearchHistory = [text,
            ...this.gpgSearchHistory.filter((item) => item !== text)]
            .slice(0, 10);
        try {
            window.localStorage.setItem(
                'minibt.lab.gpg_search_history',
                JSON.stringify(this.gpgSearchHistory));
        } catch { /* ignore */ }
        this.renderGpgHistory();
    }

    private renderGpgHistory(): void {
        const list = this.element.querySelector('#gpg-search-history');
        if (list) {
            list.innerHTML = this.gpgSearchHistory.map((item) =>
                `<option value="${esc(item)}"></option>`).join('');
        }
        const chips = this.element.querySelector('[data-gpg-history-list]');
        if (chips) {
            chips.innerHTML = this.gpgSearchHistory.map((item, index) =>
                `<span>${esc(item)}<button data-gpg-history-delete="${
                    index}" title="删除">×</button></span>`).join('');
        }
    }

    private setArrowPx(value: number, source = 'preset'): void {
        this.gpgArrowPx = Math.max(1, Math.round(value || 3));
        this.gpgArrowAnimationSource = source;
        this.gpgArrowDirection =
            this.gpgArrowDirections[String(this.gpgArrowPx)]
            || this.gpgArrowDirection;
        try {
            window.localStorage.setItem('minibt.lab.gpg_arrow_px',
                String(this.gpgArrowPx));
        } catch { /* ignore */ }
        this.applyArrowSetting();
        this.renderPortfolio();
        window.setTimeout(() => {
            this.options.onArrowAnimationEnd?.({
                px: this.gpgArrowPx,
                direction: this.gpgArrowDirection,
                source,
            });
        }, 260);
    }

    private applyArrowSetting(): void {
        document.documentElement.style.setProperty(
            '--lab-arrow-shift', `${this.gpgArrowPx}px`);
    }

    private text(zh: string, en: string): string {
        return (navigator.language || 'zh').toLowerCase()
            .startsWith('zh') ? zh : en;
    }

    private hintText(start: boolean): string {
        const lang = (navigator.language || 'zh').toLowerCase().slice(0, 2);
        const labels: Record<string, [string, string]> = {
            zh: ['拖到最前', '拖到最后'],
            en: ['Move to start', 'Move to end'],
            ja: ['先頭へ移動', '末尾へ移動'],
            ko: ['맨 앞으로 이동', '맨 뒤로 이동'],
            fr: ['Au début', 'À la fin'],
            de: ['An den Anfang', 'Ans Ende'],
            ar: ['إلى البداية', 'إلى النهاية'],
            he: ['להתחלה', 'לסוף'],
        };
        const pair = labels[lang] || labels.en;
        return start ? pair[0] : pair[1];
    }

    private hintRtl(): boolean {
        const lang = (navigator.language || '').toLowerCase().slice(0, 2);
        return lang === 'ar' || lang === 'he' || lang === 'fa'
            || lang === 'ur';
    }

    private gpgLogView(): string {
        const search = this.gpgLogSearch.trim().toLowerCase();
        if (this.gpgLogLevel === 'all' && !search) return this.gpgLog;
        const pattern = this.gpgLogLevel === 'error'
            ? /\[ERROR\]|failed|失败|error/i
            : /\[WARN\]|warning|stage|阶段/i;
        return this.gpgLog.split('\n').filter((line) =>
            pattern.test(line)
            && (!search || line.toLowerCase().includes(search)))
            .join('\n');
    }

    private gpgLogHtml(): string {
        const view = this.gpgLogView();
        const search = this.gpgLogSearch.trim();
        if (!search) return esc(view);
        const bs = String.fromCharCode(92);
        const escaped = search.split('').map((ch) =>
            '^$.*+?()[]{}|'.includes(ch) ? bs + ch : ch).join('');
        let index = 0;
        return esc(view).replace(new RegExp(`(${escaped})`, 'gi'),
            (match) => `<mark data-gpg-hit="${index++}"${
                index - 1 === this.gpgSearchHit ? ' class="current"' : ''
            }>${match}</mark>`);
    }

    private refreshGpgHits(): void {
        const count = this.element.querySelectorAll('[data-gpg-hit]').length;
        const label = this.element.querySelector('[data-gpg-hit-count]');
        if (label) label.textContent = count
            ? `命中 ${this.gpgSearchHit + 1} / ${count}`
            : '命中 0';
        const prev = this.element.querySelector<HTMLButtonElement>(
            '[data-lab-run="gpg-hit-prev"]');
        const next = this.element.querySelector<HTMLButtonElement>(
            '[data-lab-run="gpg-hit-next"]');
        if (prev) prev.disabled = !count || this.gpgSearchHit <= 0;
        if (next) next.disabled = !count
            || this.gpgSearchHit >= count - 1;
    }

    private jumpGpgHit(delta: number): void {
        const marks = Array.from(this.element.querySelectorAll<HTMLElement>(
            '[data-gpg-hit]'));
        if (!marks.length) return;
        this.gpgSearchHit = (this.gpgSearchHit + delta + marks.length)
            % marks.length;
        marks.forEach((mark) => mark.classList.remove('current'));
        const current = marks[this.gpgSearchHit];
        current.classList.add('current');
        current.scrollIntoView({block: 'nearest', behavior: 'smooth'});
        this.refreshGpgHits();
        if (delta < 0 && this.gpgSearchHit === marks.length - 1) {
            this.setStatus('lab-pf-status', '已循环到最后一个命中');
        } else if (delta > 0 && this.gpgSearchHit === 0) {
            this.setStatus('lab-pf-status', '已循环到第一个命中');
        } else {
            this.setStatus('lab-pf-status',
                `命中 ${this.gpgSearchHit + 1} / ${marks.length}`);
        }
    }

    private updateGpgLogView(): void {
        const log = this.element.querySelector<HTMLElement>(
            '[data-gpg-log]');
        if (log) {
            this.gpgSearchHit = 0;
            log.innerHTML = this.gpgLogHtml();
            this.refreshGpgHits();
            const first = log.querySelector<HTMLElement>('[data-gpg-hit]');
            if (this.gpgLogSearch.trim() && first) {
                first.scrollIntoView({block: 'center', behavior: 'smooth'});
            } else {
                log.scrollTop = log.scrollHeight;
            }
        } else if (this.gpgLog) {
            this.renderPortfolio();
        }
    }

    private hidePresetDropLine(): void {
        document.querySelector<HTMLElement>('[data-preset-drop-line]')
            ?.style.setProperty('display', 'none');
        document.querySelector<HTMLElement>('[data-preset-drop-hint]')
            ?.style.setProperty('display', 'none');
    }

    private loadGpgKeys(): void {
        this.options.onCommand('lab_gpg', {action: 'status'});
        this.options.onCommand('lab_gpg', {action: 'backups'});
    }

    private stopGpgProgress(): void {
        if (this.gpgProgressTimer !== null) {
            window.clearInterval(this.gpgProgressTimer);
            this.gpgProgressTimer = null;
        }
    }

    private accountHistoryFilter(): string {
        const names = this.accountHistoryNames();
        if (!names.length) return '';
        return `<div class="desk-suite-form">
            <label>权益账户<select data-lab="account-filter">
                <option value="">全部账户</option>
                ${names.map((name) => `<option value="${esc(name)}"${
                    this.accountFilter === name ? ' selected' : ''
                }>${esc(name)}</option>`).join('')}
            </select></label>
            <label>起始日期<input type="date" data-lab="account-from"
                value="${esc(this.accountFrom)}"></label>
            <label>结束日期<input type="date" data-lab="account-to"
                value="${esc(this.accountTo)}"></label>
            <button class="desk-tool" data-lab-run="account-history-download">
                导出权益 CSV</button>
            <button class="desk-tool"
                data-lab-run="account-history-download-split">分账户导出</button>
            <button class="desk-tool"
                data-lab-run="account-history-download-zip">分账户 ZIP</button>
            <button class="desk-tool"
                data-lab-run="account-history-download-gpg">GPG ZIP</button>
            <label>GPG 公钥<select data-lab="gpg-key">
                <option value="">默认密钥</option>
                ${this.gpgKeys.map((key) => `<option value="${esc(key.key)}"${
                    this.gpgKey === key.key ? ' selected' : ''
                }>${key.key === this.gpgHighlightKey ? '● ' : ''}${
                    esc(key.key)} ${esc(key.uid || '')}</option>`).join('')}
            </select></label>
            <button class="desk-tool" data-lab-run="gpg-refresh">刷新 GPG</button>
            <button class="desk-tool" data-lab-run="gpg-log">查看日志</button>
            <button class="desk-tool" data-lab-run="gpg-log-download">下载日志</button>
            <button class="desk-tool danger" data-lab-run="gpg-log-clear">清空日志</button>
            <label class="inline"><input type="checkbox"
                data-lab="gpg-use-env-level"${this.gpgUseEnvLevel
                    ? ' checked' : ''}> 优先环境级别</label>
            <span class="desk-muted" data-gpg-level-source
                title="${this.gpgEnvLevelFromEnv
                    ? `环境变量 MINIBT_GPG_CANCEL_LOG_LEVEL=${
                        this.gpgEnvLevel}；当前来源：${
                        this.gpgUseEnvLevel ? '环境' : '本地'}`
                    : '环境变量未设置，默认 WARN；当前来源：本地'}"
                aria-label="取消日志级别来源">
                ${this.gpgUseEnvLevel && this.gpgEnvLevel ? '🌐' : '💾'}
                来源：${
                this.gpgUseEnvLevel && this.gpgEnvLevel
                    ? `环境 ${this.gpgEnvLevel}` : '本地'}</span>
            <button class="desk-suite-link" data-lab-run="gpg-level-copy">
                复制来源</button>
            <button class="desk-tool" data-lab-run="gpg-esc-reset">
                重置 ESC 免提示</button>
            <button class="desk-tool" data-lab-run="gpg-esc-reset-template">
                重置模板</button>
            <button class="desk-tool" data-lab-run="gpg-esc-reset-log">
                重置日志</button>
            <label>抖动幅度(px)<input data-lab="gpg-shake-px"
                type="number" min="1" max="20" step="1"
                value="${this.gpgShakePx}"></label>
            ${(['auto', 'left', 'right'] as const).map((value) =>
                `<button class="desk-suite-link${
                    this.gpgShakeDirectionOverride === value
                        ? ' lab-range-active' : ''
                }" data-lab-run="gpg-shake-direction-preset"
                data-direction="${value}">${value === 'auto' ? '自动'
                    : (value === 'left' ? '左' : '右')}</button>`).join(' ')}
            <label>抖动方向<select data-lab="gpg-shake-direction">
                <option value="auto"${this.gpgShakeDirectionOverride === 'auto'
                    ? ' selected' : ''}>自动</option>
                <option value="left"${this.gpgShakeDirectionOverride === 'left'
                    ? ' selected' : ''}>左</option>
                <option value="right"${this.gpgShakeDirectionOverride === 'right'
                    ? ' selected' : ''}>右</option>
            </select></label>
            ${[1, 2, 3, 5, 8].map((value) => `<button
                class="desk-suite-link${
                    this.gpgShakePx === value
                        ? ` lab-range-active lab-shake-active lab-shake-${
                            this.gpgShakeDirection}` : ''
                }" data-lab-run="gpg-shake-preset"
                data-px="${value}">${value}px</button>`).join(' ')}
            <label>焦点环(ms)<input data-lab="gpg-focus-ring-ms"
                type="number" min="50" max="2000" step="10"
                value="${this.gpgFocusRingMs}"></label>
            <label class="inline"><input type="checkbox"
                data-lab="gpg-focus-beep"${this.gpgFocusBeep
                    ? ' checked' : ''}> 焦点提示音</label>
            <label>音量<input data-lab="gpg-beep-volume"
                type="number" min="0.001" max="0.2" step="0.001"
                value="${this.gpgBeepVolume}"></label>
            <label>频率<input data-lab="gpg-beep-freq"
                type="number" min="100" max="2000" step="10"
                value="${this.gpgBeepFreq}"></label>
            <label>双音频率<input data-lab="gpg-beep-freq2"
                type="number" min="100" max="2000" step="10"
                value="${this.gpgBeepFreq2}"></label>
            <label>双音音量<input data-lab="gpg-beep-volume2"
                type="number" min="0.001" max="0.2" step="0.001"
                value="${this.gpgBeepVolume2}"></label>
            <label>双音波形<select data-lab="gpg-beep-wave2">
                ${(['sine', 'square', 'sawtooth', 'triangle'] as const).map(
                    (value) => `<option value="${value}"${
                        this.gpgBeepWave2 === value ? ' selected' : ''
                    }>${value}</option>`).join('')}
            </select></label>
            <label class="inline"><input type="checkbox"
                data-lab="gpg-force-signature"${this.gpgForceSignatureCheck
                    ? ' checked' : ''}> 强制验签</label>
            <label class="inline"><input type="checkbox"
                data-lab="gpg-beep-double"${this.gpgBeepDouble
                    ? ' checked' : ''}> 双音</label>
            <label>双音间隔(ms)<input data-lab="gpg-beep-gap"
                type="number" min="0" max="1000" step="10"
                value="${this.gpgBeepGapMs}"></label>
            <label>波形<select data-lab="gpg-beep-wave">
                ${(['sine', 'square', 'sawtooth', 'triangle'] as const).map(
                    (value) => `<option value="${value}"${
                        this.gpgBeepWave === value ? ' selected' : ''
                    }>${value}</option>`).join('')}
            </select></label>
            ${[150, 280, 500, 800].map((value) => `<button
                class="desk-suite-link${
                    this.gpgFocusRingMs === value
                        ? ' lab-range-active' : ''
                }" data-lab-run="gpg-focus-ring-preset"
                data-ms="${value}">${value}ms</button>`).join(' ')}
            <label>重置旋转(°)<input data-lab="gpg-reset-rotate"
                type="number" min="0" max="30" step="1"
                value="${this.gpgResetRotateDeg}"></label>
            ${[0, 3, 5, 10].map((value) => `<button
                class="desk-suite-link${
                    this.gpgResetRotateDeg === value
                        ? ' lab-range-active lab-rotate-active' : ''
                }" data-lab-run="gpg-reset-rotate-preset"
                data-deg="${value}">${value}°</button>`).join(' ')}
            <span class="desk-muted" data-gpg-reset-status>
                <span data-gpg-reset-icon class="lab-reset-switch ${
                    this.gpgResetConfirmSkip
                    ? 'lab-reset-on' : 'lab-reset-off'}"
                    style="--lab-reset-rotate:${this.resetRotate()}">${
                    this.gpgResetConfirmSkip
                    ? '🔕' : '🔔'}</span> 重置免提示：${
                this.gpgResetConfirmSkip ? '已开启' : '未开启'}</span>
            <span class="desk-muted" data-gpg-esc-status>ESC 免提示：模板 ${
                this.gpgEscConfirmSkips.template ? '开' : '关'} / 日志 ${
                this.gpgEscConfirmSkips.log ? '开' : '关'}</span>
            <label>Toast 快捷键<select data-lab="gpg-toast-shortcut">
                <option value="alt+t"${this.gpgToastShortcut === 'alt+t'
                    ? ' selected' : ''}>Alt+T</option>
                <option value="ctrl+shift+t"${
                    this.gpgToastShortcut === 'ctrl+shift+t'
                        ? ' selected' : ''}>Ctrl+Shift+T</option>
                <option value="none"${this.gpgToastShortcut === 'none'
                    ? ' selected' : ''}>关闭</option>
            </select></label>
            <details class="desk-suite-hint"><summary>已知快捷键冲突</summary>
                <label>网格(px)<input data-lab="gpg-conflict-grid"
                    type="number" min="1" max="20" step="1"
                    value="${this.gpgConflictGrid}"></label>
                <label>边界动画(px)<input data-lab="gpg-boundary-px"
                    type="number" min="1" max="20" step="1"
                    value="${this.gpgBoundaryPx}"></label>
                ${[2, 4, 8, 12].map((value) => `<button
                    class="desk-suite-link${
                        this.gpgBoundaryPx === value
                            ? ' lab-range-active lab-boundary-active' : ''
                    }" data-lab-run="gpg-boundary-preset"
                    data-px="${value}">${value}px</button>`).join(' ')}
                ${[2, 4, 8, 16].map((value) => `<button
                    class="desk-suite-link${
                        this.gpgConflictGrid === value
                            ? ` lab-range-active lab-grid-active lab-grid-${
                                this.gpgGridDirection}` : ''
                    }" data-lab-run="gpg-grid-preset"
                    data-grid="${value}">${value}px</button>`).join(' ')}
                <div data-gpg-conflict-list>${this.conflictListHtml()}</div>
                <button class="desk-suite-link"
                    data-lab-run="gpg-conflict-add">＋ 添加冲突说明</button>
            </details>
            <label>取消日志级别<select data-lab="gpg-cancel-log-level">
                <option value="INFO"${this.gpgCancelLogLevel === 'INFO'
                    ? ' selected' : ''}>INFO</option>
                <option value="WARN"${this.gpgCancelLogLevel === 'WARN'
                    ? ' selected' : ''}>WARN</option>
                <option value="ERROR"${this.gpgCancelLogLevel === 'ERROR'
                    ? ' selected' : ''}>ERROR</option>
            </select></label>
            <label>日志级别<select data-lab="gpg-log-level">
                <option value="all"${this.gpgLogLevel === 'all'
                    ? ' selected' : ''}>全部</option>
                <option value="warn"${this.gpgLogLevel === 'warn'
                    ? ' selected' : ''}>警告</option>
                <option value="error"${this.gpgLogLevel === 'error'
                    ? ' selected' : ''}>错误</option>
            </select></label>
            <label>搜索日志<input data-lab="gpg-log-search"
                list="gpg-search-history"
                placeholder="关键字（Enter 下一个 / Shift+Enter 上一个）"
                title="Enter 下一个；Shift+Enter 上一个"></label>
            <datalist id="gpg-search-history">
                ${this.gpgSearchHistory.map((item) =>
                    `<option value="${esc(item)}"></option>`).join('')}
            </datalist>
            <button class="desk-tool"
                data-lab-run="gpg-search-history-clear">清空历史</button>
            <div class="lab-gpg-history" data-gpg-history-list>
                ${this.gpgSearchHistory.map((item, index) =>
                    `<span draggable="true" data-gpg-history-item="${index}"
                    style="cursor:grab">${esc(item)}<button
                    data-gpg-history-delete="${index}" title="删除">×</button>
                    </span>`).join('')}
            </div>
            <button class="desk-tool" data-lab-run="gpg-hit-prev">上一个</button>
            <button class="desk-tool" data-lab-run="gpg-hit-next">下一个</button>
            <button class="desk-tool" data-lab-run="gpg-log-search-clear">清除筛选</button>
            ${this.gpgFilterUndo ? `<button class="desk-tool"
                data-lab-run="gpg-log-undo">撤销清除${
                    this.gpgUndoPaused
                        ? ` (已暂停 ${Math.ceil(this.gpgUndoPausedMs)}ms)`
                        : (this.gpgUndoLeft
                            ? ` (${this.formatSeconds(this.gpgUndoLeft)})` : '')}</button>
                <button class="desk-tool" data-lab-run="gpg-undo-pause">${
                    this.gpgUndoPaused ? '继续' : '暂停'}</button>
                <button class="desk-tool" data-lab-run="gpg-undo-extend">
                    延长 15s</button>
                <span class="lab-undo-bar"><span style="width:${
                    Math.min(100, (this.gpgUndoPaused
                        ? this.gpgUndoPausedMs : this.gpgUndoLeft * 1000)
                        / this.gpgUndoTotalMs * 100)}%;background:${
                    this.undoBarColor(this.gpgUndoPaused
                        ? this.gpgUndoPausedMs : this.gpgUndoLeft * 1000)
                }"></span></span>` : ''}
            <span class="desk-muted" data-gpg-hit-count>命中 0</span>
            <label>撤销警告阈值<input data-lab="gpg-undo-warn"
                type="number" min="0.05" max="0.95" step="0.05"
                value="${this.gpgUndoWarn}"></label>
            <label>撤销危险阈值<input data-lab="gpg-undo-danger"
                type="number" min="0.05" max="0.95" step="0.05"
                value="${this.gpgUndoDanger}"></label>
            <span class="desk-muted" data-gpg-threshold-hint></span>
            <label>高亮<input data-lab="gpg-highlight-ms"
                type="number" min="0.5" step="0.5"
                value="${this.gpgHighlightUnit === 's'
                    ? this.gpgHighlightMs / 1000 : this.gpgHighlightMs}"></label>
            <label>单位<select data-lab="gpg-highlight-unit">
                <option value="ms"${this.gpgHighlightUnit === 'ms'
                    ? ' selected' : ''}>毫秒</option>
                <option value="s"${this.gpgHighlightUnit === 's'
                    ? ' selected' : ''}>秒</option>
            </select></label>
            <label>箭头幅度(px)<input data-lab="gpg-arrow-px"
                type="number" min="1" step="1"
                value="${this.gpgArrowPx}"></label>
            <button class="desk-tool" data-lab-run="gpg-arrow-reset">
                重置方向</button>
            ${[1, 2, 3, 5, 8].map((value) => `<button type="button"
                class="desk-suite-link${
                    this.gpgArrowPx === value
                        ? ` lab-arrow-active lab-arrow-${this.gpgArrowDirection}${
                            this.gpgArrowFlash
                                && this.gpgArrowFlashPx === value
                                ? ` lab-arrow-reset-flash lab-arrow-reset-${
                                    this.gpgArrowDirection}`
                                : ''
                        }`
                        : ''
                }" data-lab-run="gpg-arrow-preset" data-arrow-px="${value}"
                title="箭头幅度 ${value}px"
                aria-pressed="${this.gpgArrowPx === value}">${
                value}px</button>`).join(' ')}
            ${this.gpgHighlightKey ? `<span data-gpg-restored
                class="lab-gpg-restored${this.gpgHighlightFading
                    ? ' fading' : ''}">● 已恢复</span>` : ''}
            <button class="desk-tool" data-lab-run="gpg-generate">生成密钥</button>
            <button class="desk-tool danger" data-lab-run="gpg-delete">删除密钥</button>
            <label>备份<select data-lab="gpg-backup">
                <option value="">（无）</option>
                ${this.gpgBackups.map((item) => `<option value="${esc(item.name)}">${
                    esc(item.name)} · ${num(item.size, 0)} B</option>`).join('')}
            </select></label>
            <button class="desk-tool" data-lab-run="gpg-restore">恢复备份</button>
            <span class="desk-muted" id="lab-gpg-status">${this.gpgKeys.length
                ? `${this.gpgKeys.length} 个公钥`
                : '未加载密钥'}</span>
            <button class="desk-tool" data-lab-run="gpg-migration-log">
                迁移日志</button>
            <button class="desk-tool" data-lab-run="gpg-migration-clear">
                清空迁移日志</button>
            <button class="desk-tool" data-lab-run="gpg-flash-export">
                导出闪光配置</button>
            <label class="desk-tool">导入闪光配置
                <input type="file" data-lab="gpg-flash-file"
                    accept="application/json,.json" style="display:none">
            </label>
            <button class="desk-tool" data-lab-run="gpg-migration-prev">
                上一页</button>
            <button class="desk-tool" data-lab-run="gpg-migration-next">
                下一页</button>
            <label>页码<input data-lab="gpg-migration-page" type="number"
                min="1" value="${this.gpgMigrationPage + 1}"></label>
            <button class="desk-tool" data-lab-run="gpg-migration-page-cancel"
                style="display:none">取消跳页</button>
            <button class="desk-tool" data-lab-run="gpg-scroll-export">
                导出滚动配置</button>
            <label class="desk-tool">导入滚动配置
                <input type="file" data-lab="gpg-scroll-file"
                    accept="application/json,.json" style="display:none">
            </label>
            <label class="inline"><input type="checkbox"
                data-lab="gpg-error-scroll"${this.gpgErrorScroll
                    ? ' checked' : ''}> 错误滚动</label>
            <label>浅色闪光<select data-lab="gpg-theme-flash-light">
                ${(['auto', 'to-light', 'to-dark'] as const).map((value) =>
                    `<option value="${value}"${
                        this.gpgThemeFlashModes.light === value
                            ? ' selected' : ''
                    }>${value === 'auto' ? '自动'
                        : (value === 'to-light' ? '切浅色' : '切深色')}</option>`)
                    .join('')}
            </select></label>
            <label>深色闪光<select data-lab="gpg-theme-flash-dark">
                ${(['auto', 'to-light', 'to-dark'] as const).map((value) =>
                    `<option value="${value}"${
                        this.gpgThemeFlashModes.dark === value
                            ? ' selected' : ''
                    }>${value === 'auto' ? '自动'
                        : (value === 'to-light' ? '切浅色' : '切深色')}</option>`)
                    .join('')}
            </select></label>
            <label class="inline"><input type="checkbox"
                data-lab="gpg-flash-enabled"${this.gpgFlashEnabled
                    ? ' checked' : ''}> 启用闪光</label>
            <label>闪光时长(ms)<input data-lab="gpg-flash-duration"
                type="number" min="50" max="5000" step="50"
                value="${this.gpgFlashDurationMs}"></label>
            <label>闪光方向<select data-lab="gpg-flash-direction">
                <option value="auto"${this.gpgFlashDirectionOverride === 'auto'
                    ? ' selected' : ''}>跟随主题</option>
                <option value="left"${this.gpgFlashDirectionOverride === 'left'
                    ? ' selected' : ''}>左</option>
                <option value="right"${this.gpgFlashDirectionOverride === 'right'
                    ? ' selected' : ''}>右</option>
            </select></label>
            ${([['auto', '跟随'], ['left', '左'], ['right', '右']] as const)
                .map(([value, label]) => `<button
                class="desk-suite-link${
                    this.gpgFlashDirectionOverride === value
                        ? ' lab-flash-dir-active' : ''
                }" data-lab-run="gpg-flash-direction-preset"
                data-direction="${value}"
                aria-pressed="${this.gpgFlashDirectionOverride === value}">${
                label}</button>`).join(' ')}
            ${[150, 300, 500, 800].map((value) => `<button
                class="desk-suite-link${
                    this.gpgFlashDurationMs === value
                        ? ` lab-flash-active lab-flash-${this.theme}` : ''
                }" data-lab-run="gpg-flash-preset"
                data-duration="${value}"
                aria-pressed="${this.gpgFlashDurationMs === value}">${
                value}ms</button>`).join(' ')}
            <label>滚动方式<select data-lab="gpg-error-scroll-mode">
                <option value="smooth"${
                    this.gpgErrorScrollModes[themeMode(this.theme)] === 'smooth'
                        ? ' selected' : ''}>平滑</option>
                <option value="auto"${
                    this.gpgErrorScrollModes[themeMode(this.theme)] === 'auto'
                        ? ' selected' : ''}>瞬时</option>
            </select></label>
            <label>迁移起<input type="date" data-lab="gpg-migration-from"
                value="${esc(this.gpgMigrationFrom)}"></label>
            <label>迁移止<input type="date" data-lab="gpg-migration-to"
                value="${esc(this.gpgMigrationTo)}"></label>
            <button class="desk-tool" data-lab-run="gpg-migration-sort"
                title="↑ 降序 / ↓ 升序">统计${
                this.gpgMigrationSort === 'desc' ? '降序' : '升序'}</button>
            <button class="desk-tool" data-lab-run="gpg-shortcut-export">
                导出快捷键配置</button>
            <label class="desk-tool">导入快捷键配置
                <input type="file" data-lab="gpg-shortcut-file"
                    accept="application/json,.json" style="display:none">
            </label>
            <details class="desk-suite-hint">
                <summary>快捷键版本历史</summary>
                <label>起<input type="date" data-lab="gpg-shortcut-from"
                    value="${esc(this.gpgShortcutHistoryFrom)}"></label>
                <label>止<input type="date" data-lab="gpg-shortcut-to"
                    value="${esc(this.gpgShortcutHistoryTo)}"></label>
                <button class="desk-suite-link"
                    data-lab-run="gpg-shortcut-date-clear">清空日期</button>
                ${[7, 30].map((days) => `<button class="desk-suite-link${
                    this.shortcutRangeActive(days)
                        ? ` lab-range-active lab-range-${
                            this.rangeDirection(days)}` : ''
                }" data-lab-run="gpg-shortcut-range" data-days="${days}">
                    近 ${days} 天</button>`).join(' ')}
                <button class="desk-suite-link${
                    this.shortcutRangeActive('all')
                        ? ` lab-range-active lab-range-${
                            this.rangeDirection('all')}` : ''
                }" data-lab-run="gpg-shortcut-range" data-days="all">
                    全部</button>
                <button class="desk-suite-link"
                    data-lab-run="gpg-range-seed-reset">
                    重置随机种子</button>
                ${this.gpgPreviousSeed !== null ? `<button
                    class="desk-suite-link" data-lab-run="gpg-range-seed-undo">
                    撤销种子重置${this.gpgSeedUndoPaused
                        ? ` (已暂停 ${Math.round(
                            this.gpgSeedUndoMs)}ms)`
                        : (this.gpgSeedUndoLeft
                            ? ` (${this.gpgSeedUndoLeft}s)` : '')}</button>
                <button class="desk-suite-link"
                    data-lab-run="gpg-range-seed-undo-pause">${
                    this.gpgSeedUndoPaused ? '继续倒计时' : '暂停倒计时'}</button>` : ''}
                <pre class="lab-report-preview">${
                    esc(this.shortcutHistoryText())}</pre>
            </details>
            <details class="desk-suite-hint">
                <summary>撤销状态迁移日志</summary>
                <button class="desk-suite-link"
                    data-lab-run="gpg-undo-log-clear">清空迁移日志</button>
                <label>页码<input data-lab="gpg-undo-log-page"
                    type="number" min="1" value="${this.gpgUndoLogPage + 1}"></label>
                <button class="desk-suite-link"
                    data-lab-run="gpg-cache-rotate">轮换缓存密钥</button>
                <label class="inline"><input type="checkbox"
                    data-lab="gpg-show-disabled-cache"${
                    this.gpgShowDisabledCacheKeys
                        ? ' checked' : ''}> 显示禁用密钥</label>
                <button class="desk-suite-link"
                    data-lab-run="gpg-cache-order-reset">恢复默认排序</button>
                <details><summary>缓存密钥版本</summary>
                    ${this.cacheKeyVersions().map((version) =>
                        `<button class="desk-suite-link${
                            version === this.gpgCacheKeyVersion
                                ? ' lab-range-active' : ''
                        }" data-lab-run="gpg-cache-key-select"
                        data-version="${version}">v${version}</button>
                        <button class="desk-suite-link" title="上移"
                            data-gpg-cache-up="${version}">↑</button>
                        <button class="desk-suite-link" title="下移"
                            data-gpg-cache-down="${version}">↓</button>
                        <button class="desk-suite-link" title="禁用"
                            data-gpg-cache-disable="${version}">×</button>`)
                        .join(' ')}
                </details>
                <label>签名算法<select data-lab="gpg-signature-preference">
                    <option value="auto"${this.gpgSignaturePreference === 'auto'
                        ? ' selected' : ''}>自动</option>
                    <option value="sha256"${
                        this.gpgSignaturePreference === 'sha256'
                            ? ' selected' : ''}>SHA-256</option>
                    <option value="fnv1a"${
                        this.gpgSignaturePreference === 'fnv1a'
                            ? ' selected' : ''}>FNV-1a</option>
                </select></label>
                <span class="desk-muted">签名：${
                    this.gpgSignatureAlgorithm.toUpperCase()}</span>
                <button class="desk-suite-link"
                    data-lab-run="gpg-undo-log-prev">上一页</button>
                <button class="desk-suite-link"
                    data-lab-run="gpg-undo-log-next">下一页</button>
                <span class="desk-muted">第 ${
                    this.gpgUndoLogPage + 1} 页</span>
                <pre class="lab-report-preview" data-gpg-undo-log>${
                    esc(this.undoMigrationText())}</pre>
            </details>
            <label>快捷键默认<select data-lab="gpg-shortcut-policy">
                <option value="auto"${this.gpgShortcutPolicy === 'auto'
                    ? ' selected' : ''}>自动</option>
                <option value="open"${this.gpgShortcutPolicy === 'open'
                    ? ' selected' : ''}>展开</option>
                <option value="closed"${this.gpgShortcutPolicy === 'closed'
                    ? ' selected' : ''}>折叠</option>
            </select></label>
            <button class="desk-tool" data-lab-run="gpg-focus-warn-reset">
                重置越界去重</button>
            <label class="inline"><input type="checkbox"
                data-lab="gpg-focus-invalid"${this.gpgFocusInvalidOnly
                    ? ' checked' : ''}> 仅无效索引</label>
            <label>导出前缀<input data-lab="gpg-focus-prefix"
                value="${esc(this.gpgFocusExportPrefix)}"></label>
            ${this.gpgPrefixTemplates.map((value) => `<span
                class="lab-prefix-item"><button class="desk-suite-link${
                    this.gpgFocusExportPrefix === value
                        ? ' lab-range-active' : ''
                }" data-lab-run="gpg-focus-prefix-preset"
                data-prefix="${esc(value)}">${esc(value)}</button>
                <button class="desk-suite-link" title="编辑"
                    data-gpg-prefix-edit="${esc(value)}">✎</button>
                <button class="desk-suite-link" title="删除"
                    data-gpg-prefix-delete="${esc(value)}">×</button>
            </span>`).join(' ')}
            <button class="desk-suite-link"
                data-lab-run="gpg-prefix-template-save">＋ 保存模板</button>
            ${this.gpgPrefixUndoTemplates ? `<button
                class="desk-suite-link" data-lab-run="gpg-prefix-undo">
                撤销模板保存${this.gpgPrefixUndoPaused
                    ? ` (已暂停 ${this.gpgPrefixUndoLeft}s)`
                    : (this.gpgPrefixUndoLeft
                        ? ` (${this.gpgPrefixUndoLeft}s)` : '')}</button>
                <button class="desk-suite-link"
                    data-lab-run="gpg-prefix-undo-pause">${
                    this.gpgPrefixUndoPaused ? '继续' : '暂停'}</button>` : ''}
            <button class="desk-tool" data-lab-run="gpg-focus-export">
                导出越界明细</button>
            <span class="desk-muted" data-gpg-invalid-hint>${
                this.gpgFocusInvalidOnly
                    ? 'CSV 仅导出无效索引方向' : ''}</span>
            <span class="desk-muted" data-gpg-focus-stats>${
                this.focusWarnStatsText()}</span>
            <details class="desk-suite-hint" data-gpg-shortcut-hint${
                this.gpgShortcutOpen ? ' open' : ''}>
                <summary>排序快捷键</summary>
                Home 降序 · End 升序 · ↑↓←→ 切换
            </details>
            <div data-gpg-migration-stats>${this.gpgMigrationStatsHtml()}</div>
            <label>迁移类型<select data-lab="gpg-migration-kind">
                <option value="all"${this.gpgMigrationKind === 'all'
                    ? ' selected' : ''}>全部</option>
                <option value="selection"${
                    this.gpgMigrationKind === 'selection'
                        ? ' selected' : ''}>选区</option>
                <option value="scroll"${
                    this.gpgMigrationKind === 'scroll'
                        ? ' selected' : ''}>滚动</option>
                <option value="shortcut"${
                    this.gpgMigrationKind === 'shortcut'
                        ? ' selected' : ''}>快捷键</option>
            </select></label>
            <label>迁移版本<select data-lab="gpg-migration-filter">
                <option value="all"${this.gpgMigrationFilter === 'all'
                    ? ' selected' : ''}>全部</option>
                <option value="1"${this.gpgMigrationFilter === '1'
                    ? ' selected' : ''}>v1</option>
                <option value="2"${this.gpgMigrationFilter === '2'
                    ? ' selected' : ''}>v2</option>
            </select></label>
            ${this.gpgMigrationLog.length ? `<details><summary>迁移历史（${
                this.gpgMigrationRows().length}） 第 ${
                this.gpgMigrationPage + 1} 页</summary><pre
                class="lab-report-preview">${esc(JSON.stringify(
                    this.gpgMigrationPageRows(), null, 2))}</pre>
                </details>` : ''}
            ${this.gpgLog ? `<details><summary>GPG 日志</summary>
                <pre class="lab-report-preview" data-gpg-log
                    style="max-height:240px;overflow:auto">${
                    this.gpgLogHtml()}</pre></details>` : ''}
        </div>`;
    }

    /** 多账户权益趋势（同一账户按时间连线）✓ */
    private accountHistorySvg(): string {
        const rawHistory = (this.data.accountHistory || []) as Array<
            Record<string, any>>;
        const history = rawHistory.filter((item) => {
            const date = String(item.time || '').slice(0, 10);
            if (this.accountFrom && date < this.accountFrom) return false;
            if (this.accountTo && date > this.accountTo) return false;
            return true;
        });
        if (history.length < 2) return '';
        const allNames = this.accountHistoryNames();
        const names = this.accountFilter
            ? allNames.filter((name) => name === this.accountFilter)
            : allNames;
        if (names.length < 1) return '';
        const width = 720;
        const height = 200;
        const pad = 12;
        const colors = ['#2962ff', '#f6c343', '#26a69a', '#ef5350',
            '#9c27b0', '#00bcd4', '#8bc34a', '#ff9800'];
        const values = history.flatMap((item) =>
            ((item.accounts || []) as Array<Record<string, any>>)
                .map((row) => Number(row.balance)))
            .filter((value) => Number.isFinite(value));
        if (!values.length) return '';
        const low = Math.min(...values);
        const high = Math.max(...values);
        const span = high - low || 1;
        const paths = names.map((name, index) => {
            const points = history.map((item, position) => {
                const row = ((item.accounts || []) as Array<
                    Record<string, any>>).find((entry) =>
                    String(entry.label || entry.key || '') === name);
                const value = Number(row?.balance);
                if (!Number.isFinite(value)) return '';
                const x = pad + position * (width - pad * 2)
                    / Math.max(1, history.length - 1);
                const y = height - pad - (value - low) / span
                    * (height - pad * 2);
                return `${x.toFixed(1)},${y.toFixed(1)}`;
            }).filter((point) => point !== '');
            if (!points.length) return '';
            return `<polyline points="${points.join(' ')}" fill="none"
                stroke="${colors[index % colors.length]}" stroke-width="1.5"/>`;
        }).join('');
        const legends = names.map((name, index) =>
            `<span><i style="background:${colors[index % colors.length]}"></i>${
                esc(name)}</span>`).join('');
        return `<div class="lab-library-chart">
            <div class="desk-muted">账户权益趋势</div>
            <svg viewBox="0 0 ${width} ${height}" role="img">${paths}</svg>
            <div class="lab-library-legend">${legends}</div>
        </div>`;
    }

    private libraryCurvesSvg(): string {
        const curves = (this.data.libraryCurves || []) as Array<
            Record<string, any>>;
        if (!curves.length) return '';
        const width = 720;
        const height = 220;
        const pad = 12;
        const colors = ['#2962ff', '#f6c343', '#26a69a', '#ef5350',
            '#9c27b0', '#00bcd4', '#8bc34a', '#ff9800'];
        const sessionKey = (date: string): { key: string; label: string } => {
            const match = /(\d{2}):(\d{2})/.exec(String(date));
            if (!match) return { key: String(date), label: String(date) };
            const hour = Number(match[1]);
            const minute = Number(match[2]);
            const clock = `${match[1]}:${match[2]}`;
            if (hour >= 18) {
                return { key: `0-${hour * 60 + minute}`,
                    label: `夜 ${clock}` };
            }
            if (hour < 3) {
                return { key: `0-${1440 + hour * 60 + minute}`,
                    label: `夜 ${clock}` };
            }
            return { key: `1-${2880 + hour * 60 + minute}`,
                label: `日 ${clock}` };
        };
        const toKey = (date: string): string => this.libraryCurveMode === 'session'
            ? sessionKey(date).key : String(date);
        const series = curves.map((curve) => {
            const raw = (curve.values || []).map((value: number) =>
                Number(value));
            const map = new Map<string, { sum: number; count: number }>();
            (curve.dates || []).forEach((date: string, index: number) => {
                const key = toKey(date);
                const old = map.get(key);
                const value = raw[index];
                if (!Number.isFinite(value)) return;
                map.set(key, { sum: (old?.sum || 0) + value,
                    count: (old?.count || 0) + 1 });
            });
            return { raw, map };
        });
        const allKeys = series.map((item) => Array.from(item.map.keys()));
        const common = allKeys.length && allKeys.every(
            (values) => values.length)
            ? allKeys.slice(1).reduce((acc, values) =>
                acc.filter((item) => values.includes(item)),
                [...allKeys[0]]).sort()
            : [];
        const keys = common.length >= 2 ? common
            : Array.from(new Set(series.flatMap((item) =>
                Array.from(item.map.keys())))).sort();
        const aligned = series.map((item) => {
            if (keys.length < 2 || !item.map.size) return item.raw;
            let last = item.raw.find((value: number) =>
                Number.isFinite(value)) || 1;
            return keys.map((key) => {
                const value = item.map.get(key);
                if (value) last = value.sum / value.count;
                return last;
            });
        });
        const all = aligned.flat().filter((value) => Number.isFinite(value));
        if (all.length < 2) return '';
        const low = Math.min(...all);
        const high = Math.max(...all);
        const span = high - low || 1;
        const paths = aligned.map((values, index) => {
            const step = (width - pad * 2) / Math.max(1, values.length - 1);
            const points = values.map((value: number, position: number) =>
                `${(pad + position * step).toFixed(1)},${(
                    height - pad - (value - low) / span
                    * (height - pad * 2)).toFixed(1)}`).join(' ');
            return `<polyline points="${points}" fill="none"
                stroke="${colors[index % colors.length]}" stroke-width="1.5"/>`;
        }).join('');
        const legends = curves.map((curve, index) =>
            `<span><i style="background:${colors[index % colors.length]}"></i>${
                esc(curve.name || '')}</span>`).join('');
        return `<div class="lab-library-chart">
            <div class="desk-muted">库项目净值曲线
                <select data-lab="library-curve-mode">
                    <option value="date"${this.libraryCurveMode === 'date'
                        ? ' selected' : ''}>日期交集</option>
                    <option value="session"${this.libraryCurveMode === 'session'
                        ? ' selected' : ''}>夜盘 / 日盘</option>
                </select>
                <button class="desk-suite-link"
                    data-lab-run="library-curves-download">下载 CSV</button>
            </div>
            <svg viewBox="0 0 ${width} ${height}" role="img">${
                paths}</svg>
            <div class="lab-library-legend">${legends}</div>
        </div>`;
    }

    private libraryChart(rows: Array<Record<string, any>>,
                         metric = 'sharpe', title = '库项目夏普对比'): string {
        const values = rows
            .map((row) => ({ name: String(row.name || ''),
                value: Number((row.metrics || {})[metric]) }))
            .filter((item) => Number.isFinite(item.value));
        if (values.length < 2) return '';
        const width = 620;
        const rowHeight = 24;
        const height = values.length * rowHeight + 20;
        const low = Math.min(...values.map((item) => item.value), 0);
        const high = Math.max(...values.map((item) => item.value), 0);
        const span = high - low || 1;
        const bars = values.map((item, index) => {
            const y = 10 + index * rowHeight;
            const x = (item.value - low) / span * (width - 190);
            return `<text x="4" y="${y + 14}" font-size="11"
                    fill="currentColor">${esc(item.name.slice(0, 18))}</text>
                <rect x="150" y="${y + 3}" width="${Math.max(2, x)}"
                    height="14" rx="2" fill="#2962ff"></rect>
                <text x="${150 + Math.max(2, x) + 5}" y="${y + 14}"
                    font-size="10" fill="currentColor">${num(item.value, 3)}</text>`;
        }).join('');
        return `<div class="lab-library-chart"><div class="desk-muted">${
            esc(title)}</div>
            <svg viewBox="0 0 ${width} ${height}" role="img">${bars}</svg></div>`;
    }

    /** 月份 × 品种贡献热力图（夜盘 / 日盘 两张）✓ */
    private sessionMonthlyHeatmap(rows: Array<Record<string, any>>): string {
        rows = rows.filter((row) => {
            const month = String(row.month || '');
            if (this.sessionFrom && month < this.sessionFrom) return false;
            if (this.sessionTo && month > this.sessionTo) return false;
            return true;
        });
        if (!rows.length) return '';
        const sessions = ['夜盘', '日盘'];
        const allMonths = Array.from(new Set(rows.map((row) =>
            String(row.month || '')))).sort();
        const months = this.sessionMonthFocus
            && allMonths.includes(this.sessionMonthFocus)
            ? [this.sessionMonthFocus]
            : (this.sessionMonths > 0
                ? allMonths.slice(-this.sessionMonths) : allMonths);
        const instruments = Array.from(new Set(rows.map((row) =>
            String(row.instrument || '')))).sort();
        const body = sessions.map((session) => {
            const filtered = rows.filter((row) =>
                String(row.session) === session);
            if (!filtered.length) return '';
            const cell = (instrument: string, month: string): string => {
                const value = filtered.filter((row) =>
                    String(row.instrument) === instrument
                    && String(row.month) === month)
                    .reduce((sum, row) => sum + Number(row.contribution || 0),
                        0);
                const max = Math.max(...filtered.map((row) =>
                    Math.abs(Number(row.contribution || 0))), 1e-9);
                const ratio = Math.min(1, Math.abs(value) / max);
                const color = value >= 0
                    ? `rgba(38,166,154,${0.08 + ratio * 0.62})`
                    : `rgba(239,83,80,${0.08 + ratio * 0.62})`;
                const tip = `${instrument} ${month} ${session} 贡献 ${
                    num(value, 4)}`;
                const count = filtered.filter((row) =>
                    String(row.instrument) === instrument
                    && String(row.month) === month)
                    .reduce((sum, row) => sum + Number(row.count || 0), 0);
                return `<td style="background:${color}" title="${esc(tip)}"
                    data-session-cell="1"
                    data-session-instrument="${esc(instrument)}"
                    data-session-month="${esc(month)}"
                    data-session-name="${esc(session)}"
                    data-session-value="${value}"
                    data-session-count="${count}">${num(value, 4)}</td>`;
            };
            return `<h4>${session}</h4>
                <div class="desk-suite-table-wrap"><table
                    class="desk-suite-table heatmap">
                    <thead><tr><th>品种 / 月份</th>${
                        months.map((month) => `<th style="cursor:pointer"
                            data-session-month-head="${esc(month)}">${
                            esc(month)}</th>`).join('')}</tr></thead>
                    <tbody>${instruments.map((instrument) =>
                        `<tr><th>${esc(instrument)}</th>${
                            months.map((month) => cell(instrument, month))
                                .join('')}</tr>`).join('')}</tbody>
                </table></div>`;
        }).join('');
        return `<div class="desk-suite-form" style="margin-top:10px">
            <label>月份范围<select data-lab="session-months">
                ${[6, 12, 24, 0].map((value) => `<option value="${value}"${
                    this.sessionMonths === value ? ' selected' : ''
                }>${value ? `最近 ${value} 个月` : '全部月份'}</option>`).join('')}
            </select></label>
            <span>快捷：</span>
            ${[3, 6, 12].map((value) => `<button class="desk-suite-link"
                data-session-quick-months="${value}">近 ${value} 月</button>`).join(' ')}
            <label>筛选预设<select data-lab="session-preset">
                <option value="">（无）</option>
                ${this.sessionPresets.map((preset, index) =>
                    `<option value="${index}">${
                        preset.name === this.sessionDefaultPreset ? '★ ' : ''
                    }${esc(preset.name)}</option>`).join('')}
            </select></label>
            <button class="desk-tool" data-session-preset-save="1">保存</button>
            <button class="desk-tool" data-session-preset-rename="1">重命名</button>
            <button class="desk-tool" data-session-preset-up="1">上移</button>
            <button class="desk-tool" data-session-preset-down="1">下移</button>
            <button class="desk-tool" data-session-preset-default="1">设为默认</button>
            <button class="desk-tool" data-session-preset-load-default="1">载入默认</button>
            <button class="desk-tool" data-session-preset-delete="1">删除</button>
            <div data-session-preset-list style="display:flex;gap:6px;flex-wrap:wrap">
                ${this.sessionPresets.map((preset, index) => `
                    <span draggable="true" data-session-preset-item="${index}"
                        style="cursor:grab;border:1px solid #d1d5db;border-radius:12px;
                        padding:1px 8px;font-size:11px;transition:all .15s">${
                        preset.name === this.sessionDefaultPreset ? '★ ' : ''
                    }${esc(preset.name)}</span>`).join('')}
            </div>
            <label>起始月份<input type="month" data-lab="session-from"
                value="${esc(this.sessionFrom)}"></label>
            <label>结束月份<input type="month" data-lab="session-to"
                value="${esc(this.sessionTo)}"></label>
            ${this.sessionMonthFocus ? `<button class="desk-tool"
                data-session-clear-month="1">清除月份 ${esc(
                    this.sessionMonthFocus)}</button>` : ''}
        </div>
        <div class="desk-muted">月份 × 品种贡献热力图
            <span class="desk-muted">（点单元格看明细）</span></div>${body}
        <div id="lab-session-detail"></div>`;
    }

    private showSessionDetail(cell: HTMLElement): void {
        const box = this.element.querySelector('#lab-session-detail');
        if (!box) return;
        const instrument = cell.dataset.sessionInstrument || '';
        const month = cell.dataset.sessionMonth || '';
        const session = cell.dataset.sessionName || '';
        const value = Number(cell.dataset.sessionValue || 0);
        const count = Number(cell.dataset.sessionCount || 0);
        box.innerHTML = `<div class="desk-suite-hint">
            ${esc(instrument)} · ${esc(month)} · ${esc(session)}：
            贡献 <b>${num(value, 4)}</b>，样本 <b>${num(count, 0)}</b>
            <button class="desk-suite-link"
                data-session-focus-month="${esc(month)}">只看 ${esc(month)}</button>
        </div>`;
    }

    private accountCsvLines(name = ''): string[] {
        const rawHistory = (this.data.accountHistory || []) as Array<
            Record<string, any>>;
        const lines = ['time,key,label,balance,available'];
        for (const item of rawHistory) {
            const date = String(item.time || '').slice(0, 10);
            if (this.accountFrom && date < this.accountFrom) continue;
            if (this.accountTo && date > this.accountTo) continue;
            for (const row of (item.accounts || []) as Array<
                Record<string, any>>) {
                const label = String(row.label || row.key || '');
                if (name && label !== name) continue;
                if (!name && this.accountFilter
                    && label !== this.accountFilter) continue;
                lines.push([item.time || '', row.key || '', label,
                    row.balance ?? '', row.available ?? '']
                    .map((value) => `"${String(value).replace(/"/g, '""')}"`)
                    .join(','));
            }
        }
        return lines;
    }

    private reducedMotion(): boolean {
        return window.matchMedia?.('(prefers-reduced-motion: reduce)')
            .matches || false;
    }

    private saveTextFile(text: string, filename: string,
                         type = 'text/plain'): boolean {
        try {
            const blob = new Blob([text], {type});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = filename;
            link.click();
            URL.revokeObjectURL(link.href);
            return true;
        } catch {
            return false;
        }
    }

    private saveCsv(lines: string[], filename: string): void {
        if (lines.length < 2) return;
        const blob = new Blob([lines.join('\n')],
            {type: 'text/csv;charset=utf-8'});
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = filename;
        link.click();
        URL.revokeObjectURL(link.href);
    }

    /** ZIP（优先 deflate-raw，不支持时 store）：不依赖第三方库 ✓ */
    private async zipFiles(files: Array<{
        name: string; content: string;
    }>): Promise<Blob> {
        const encoder = new TextEncoder();
        const now = new Date();
        const dosTime = ((now.getHours() << 11)
            | (now.getMinutes() << 5) | (now.getSeconds() >> 1)) & 0xffff;
        const dosDate = (((now.getFullYear() - 1980) << 9)
            | ((now.getMonth() + 1) << 5) | now.getDate()) & 0xffff;
        const u16 = (value: number): number[] =>
            [value & 0xff, (value >>> 8) & 0xff];
        const u32 = (value: number): number[] =>
            [value & 0xff, (value >>> 8) & 0xff,
                (value >>> 16) & 0xff, (value >>> 24) & 0xff];
        const localParts: Uint8Array[] = [];
        const centralParts: Uint8Array[] = [];
        let offset = 0;
        for (const file of files) {
            const name = encoder.encode(file.name);
            const data = encoder.encode(file.content);
            const crc = this.crc32(data);
            const compressed = await this.deflateRaw(data);
            const useDeflate = compressed !== data
                && compressed.length < data.length;
            const payload = useDeflate ? compressed : data;
            const method = useDeflate ? 8 : 0;
            const local = new Uint8Array([
                ...u32(0x04034b50), ...u16(20), ...u16(0x0800),
                ...u16(method), ...u16(dosTime), ...u16(dosDate),
                ...u32(crc), ...u32(payload.length), ...u32(data.length),
                ...u16(name.length), ...u16(0),
            ]);
            localParts.push(local, name, payload);
            const central = new Uint8Array([
                ...u32(0x02014b50), ...u16(20), ...u16(20),
                ...u16(0x0800), ...u16(method), ...u16(dosTime),
                ...u16(dosDate), ...u32(crc), ...u32(payload.length),
                ...u32(data.length), ...u16(name.length), ...u16(0),
                ...u16(0), ...u16(0), ...u16(0), ...u32(0),
                ...u32(offset),
            ]);
            centralParts.push(central, name);
            offset += local.length + name.length + payload.length;
        }
        const centralSize = centralParts.reduce(
            (sum, part) => sum + part.length, 0);
        const end = new Uint8Array([
            ...u32(0x06054b50), ...u16(0), ...u16(0),
            ...u16(files.length), ...u16(files.length),
            ...u32(centralSize), ...u32(offset), ...u16(0),
        ]);
        return new Blob(([...localParts, ...centralParts, end] as unknown as BlobPart[]), {type: 'application/zip'});
    }

    private async deflateRaw(data: Uint8Array): Promise<Uint8Array> {
        const Stream = (window as unknown as {
            CompressionStream?: new (format: string) => {
                readable: ReadableStream; writable: WritableStream;
            };
        }).CompressionStream;
        if (!Stream) return data;
        try {
            const stream = new Stream('deflate-raw');
            const writer = stream.writable.getWriter();
            await writer.write(data);
            await writer.close();
            const buffer = await new Response(stream.readable)
                .arrayBuffer();
            return new Uint8Array(buffer);
        } catch {
            return data;
        }
    }

    private crc32(data: Uint8Array): number {
        let crc = 0xffffffff;
        for (const byte of data) {
            crc ^= byte;
            for (let bit = 0; bit < 8; bit += 1) {
                crc = (crc >>> 1) ^ (0xedb88320 & -(crc & 1));
            }
        }
        return (crc ^ 0xffffffff) >>> 0;
    }

    private async sha1Hex(text: string): Promise<string> {
        try {
            const digest = await crypto.subtle.digest('SHA-1',
                new TextEncoder().encode(text));
            return Array.from(new Uint8Array(digest)).map((value) =>
                value.toString(16).padStart(2, '0')).join('');
        } catch {
            return '';
        }
    }

    private async signText(text: string): Promise<Record<string, any> | null> {
        try {
            const keyPair = await crypto.subtle.generateKey(
                {name: 'ECDSA', namedCurve: 'P-256'}, true,
                ['sign', 'verify']);
            const encoded = new TextEncoder().encode(text);
            const signature = await crypto.subtle.sign(
                {name: 'ECDSA', hash: 'SHA-256'},
                keyPair.privateKey, encoded);
            const publicKey = await crypto.subtle.exportKey(
                'jwk', keyPair.publicKey);
            const bytes = new Uint8Array(signature);
            let binary = '';
            for (const byte of bytes) binary += String.fromCharCode(byte);
            return {
                algorithm: 'ECDSA-P256-SHA256',
                signed_file: 'SHA1SUMS.txt',
                signature: btoa(binary),
                public_key: publicKey,
            };
        } catch {
            return null;
        }
    }

    private async downloadAccountHistoryZip(useGpg = false): Promise<void> {
        const names = this.accountFilter
            ? [this.accountFilter] : this.accountHistoryNames();
        const files: Array<{ name: string; content: string }> = [];
        for (const name of names) {
            const lines = this.accountCsvLines(name);
            if (lines.length < 2) continue;
            const safe = name.replace(/[\\/:*?"<>|]/g, '_');
            files.push({name: `account_equity_${safe}.csv`,
                content: lines.join('\n')});
        }
        if (!files.length) {
            window.alert(p7T('当前筛选没有权益数据'));
            return;
        }
        const entries = [];
        for (const file of files) {
            entries.push({name: file.name, chars: file.content.length,
                sha1: await this.sha1Hex(file.content)});
        }
        const checksumText = entries.filter((entry) => entry.sha1).map(
            (entry) => `${entry.sha1}  ${entry.name}`).join('\n');
        files.push({name: 'SHA1SUMS.txt', content: checksumText});
        if (useGpg) {
            if (!this.gpgKey) {
                window.alert(p7T('先选择 GPG 公钥（或刷新密钥）'));
                return;
            }
            files.push({
                name: 'manifest.json',
                content: JSON.stringify({
                    generated_at: new Date().toISOString(),
                    date_from: this.accountFrom || null,
                    date_to: this.accountTo || null,
                    account_filter: this.accountFilter || null,
                    files: entries,
                }, null, 2),
            });
            this.options.onCommand('lab_gpg', {
                action: 'sign_zip', key: this.gpgKey,
                checksum: checksumText, files,
            });
            return;
        }
        const signature = await this.signText(checksumText);
        if (signature) {
            files.push({
                name: 'SIGNATURE.json',
                content: JSON.stringify({
                    ...signature,
                    generated_at: new Date().toISOString(),
                }, null, 2),
            });
            files.push({
                name: 'verify_signature.js',
                content: [
                    "const fs = require('fs');",
                    "const crypto = require('crypto').webcrypto;",
                    '(async () => {',
                    "  const sig = JSON.parse(fs.readFileSync('SIGNATURE.json'));",
                    "  const data = fs.readFileSync(sig.signed_file);",
                    "  const key = await crypto.subtle.importKey('jwk',",
                    "    sig.public_key, {name: 'ECDSA', namedCurve: 'P-256'},",
                    "    false, ['verify']);",
                    "  const ok = await crypto.subtle.verify(",
                    "    {name: 'ECDSA', hash: 'SHA-256'}, key,",
                    "    Buffer.from(sig.signature, 'base64'), data);",
                    "  console.log(ok ? 'signature OK' : 'signature FAIL');",
                    '  process.exit(ok ? 0 : 1);',
                    '})();',
                ].join('\n'),
            });
        }
        files.push({
            name: 'manifest.json',
            content: JSON.stringify({
                generated_at: new Date().toISOString(),
                date_from: this.accountFrom || null,
                date_to: this.accountTo || null,
                account_filter: this.accountFilter || null,
                files: entries,
            }, null, 2),
        });
        const blob = await this.zipFiles(files);
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = 'account_equity.zip';
        link.click();
        URL.revokeObjectURL(link.href);
    }

    private downloadAccountHistory(split = false): void {
        if (!split) {
            const lines = this.accountCsvLines();
            if (lines.length < 2) {
                window.alert(p7T('当前筛选没有权益数据'));
                return;
            }
            this.saveCsv(lines, 'account_equity.csv');
            return;
        }
        const names = this.accountFilter
            ? [this.accountFilter] : this.accountHistoryNames();
        let count = 0;
        for (const name of names) {
            const lines = this.accountCsvLines(name);
            if (lines.length < 2) continue;
            const safe = name.replace(/[\\/:*?"<>|]/g, '_');
            this.saveCsv(lines, `account_equity_${safe}.csv`);
            count += 1;
        }
        if (!count) window.alert(p7T('当前筛选没有权益数据'));
    }

    private renderFavoritePreview(): void {
        const box = this.element.querySelector('#lab-template-preview');
        if (!box) return;
        const preview = this.favoritePreview;
        if (!preview) {
            box.innerHTML = '';
            return;
        }
        const statuses = Array.from(new Set(preview.rows.map((row) =>
            row.status)));
        const visible = this.favoritePreviewStatus
            ? preview.rows.filter((row) =>
                row.status === this.favoritePreviewStatus)
            : preview.rows;
        const counts = new Map<string, number>();
        for (const row of preview.rows) {
            counts.set(row.status, (counts.get(row.status) || 0) + 1);
        }
        const maxCount = Math.max(...counts.values(), 1);
        const stats = Array.from(counts.entries()).map(([status, count]) => {
            const color = status === '新增' ? '#26a69a'
                : (status.includes('冲突') ? '#f6c343' : '#9ca3af');
            const active = this.favoritePreviewStatus === status;
            return `<div data-fav-stat-status="${esc(status)}"
                class="lab-fav-stat${active ? ' active' : ''}"
                style="display:flex;align-items:center;gap:6px;margin:2px 0;
                font-size:11px;cursor:pointer">
                <span style="width:88px">${esc(status)}</span>
                <span style="height:8px;border-radius:4px;background:${color};
                    width:${Math.max(4, count / maxCount * 180)}px"></span>
                <b data-fav-count="${count}">0</b></div>`;
        }).join('');
        const rows = visible.map((row) => [
            `<input type="checkbox" data-fav-select="${esc(row.id)}"${
                this.favoriteSelected.includes(row.id)
                    ? ' checked' : ''}>`,
            esc(row.status), esc(row.name || row.id), esc(row.kind || ''),
            `<button class="desk-suite-link" data-fav-detail-id="${
                esc(row.id)}">详情</button>`,
        ]);
        box.innerHTML = `<div class="desk-suite-card">
            <h3>收藏导入预览 <span class="desk-muted">已选 ${
                this.favoriteSelected.length} / ${preview.ids.length}</span></h3>
            <div class="desk-muted" style="font-size:11px">图例：
                <span style="color:#26a69a">■ 新增</span>
                <span style="color:#f6c343">■ 冲突</span>
                <span style="color:#9ca3af">■ 其他</span>
            </div>
            <div class="desk-suite-hint" data-fav-stats>${stats}</div>
            <div class="desk-suite-form"><label>状态筛选
                <select data-lab="favorite-preview-filter">
                    <option value="">全部（${preview.rows.length}）</option>
                    ${statuses.map((status) => `<option value="${esc(status)}"${
                        this.favoritePreviewStatus === status
                            ? ' selected' : ''}>${esc(status)}</option>`)
                        .join('')}
                </select></label></div>
            ${table(['选', '状态', '模板', '类型', '操作'], rows,
                '没有可导入的收藏')}
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-fav-select-all="1">全选</button>
                <button class="desk-tool" data-fav-select-none="1">清空</button>
                <button class="desk-tool" data-fav-select-new="1">仅新增</button>
                <button class="desk-tool" data-fav-invert="1">反选</button>
                <button class="desk-tool" data-fav-invert-status="1">
                    反选当前状态</button>
                <button class="desk-tool" data-fav-export-selected="1">
                    导出选中</button>
            </div>
            <div id="lab-fav-detail"></div>
            <div class="desk-suite-buttons">
                <button class="desk-tool primary"
                    data-lab-run="template-import-merge">合并导入</button>
                <button class="desk-tool"
                    data-lab-run="template-import-replace">替换导入</button>
                <button class="desk-tool"
                    data-lab-run="template-import-cancel">取消</button>
            </div>
        </div>`;
        const statsBox = box.querySelector('[data-fav-stats]');
        statsBox?.animate([{opacity: 0.35}, {opacity: 1}],
            {duration: 180, easing: 'ease-out'});
        for (const frame of this.favCountFrames) {
            cancelAnimationFrame(frame);
        }
        this.favCountFrames = [];
        const reduced = this.reducedMotion();
        box.querySelectorAll<HTMLElement>('[data-fav-count]').forEach((el) => {
            const target = Number(el.dataset.favCount || 0);
            if (reduced) {
                el.textContent = String(target);
                return;
            }
            const started = performance.now();
            const tick = (now: number): void => {
                const ratio = Math.min(1, (now - started) / 320);
                el.textContent = String(Math.round(target * ratio));
                if (ratio < 1) {
                    this.favCountFrames.push(requestAnimationFrame(tick));
                }
            };
            requestAnimationFrame(tick);
        });
    }

    private applyFavoriteImport(merge: boolean): void {
        const preview = this.favoritePreview;
        if (!preview) return;
        const ids = this.favoriteSelected.length
            ? this.favoriteSelected : preview.ids;
        if (!ids.length) {
            window.alert(p7T('至少选择一个收藏'));
            return;
        }
        this.options.onCommand('lab_templates', {
            action: 'import_favorites', ids, merge,
        });
        this.favoritePreview = null;
        this.favoriteSelected = [];
        this.renderFavoritePreview();
        this.setStatus('lab-exp-template-status',
            merge ? '收藏已合并导入' : '收藏已替换导入');
    }

    /** 模板管理列表：默认状态 / 单条默认 / 批量清除 ✓ */
    private templateListHtml(): string {
        const templates = (this.data.templates || []) as Array<
            Record<string, any>>;
        if (!templates.length) return '';
        const kindName: Record<string, string> = {
            strategy: '策略', roll: '换月', risk_budget: '风险预算',
        };
        const search = this.templateSearch.trim().toLowerCase();
        const filtered = templates.filter((item) => {
            if (this.templateKind
                && String(item.kind) !== this.templateKind) return false;
            if (this.templateFavoriteOnly && !item.favorite) return false;
            return !search || String(item.name || '').toLowerCase()
                .includes(search);
        });
        if (!filtered.length) {
            return '<div class="desk-suite-empty">没有匹配的模板</div>';
        }
        filtered.sort((left, right) => {
            if (this.templateSort === 'name') {
                return String(left.name || '').localeCompare(
                    String(right.name || ''));
            }
            if (this.templateSort === 'favorite') {
                const fav = Number(Boolean(right.favorite))
                    - Number(Boolean(left.favorite));
                if (fav) return fav;
            }
            return String(right.created_at || '').localeCompare(
                String(left.created_at || ''));
        });
        const groups = new Map<string, Array<Record<string, any>>>();
        for (const item of filtered) {
            const kind = String(item.kind || 'other');
            if (!groups.has(kind)) groups.set(kind, []);
            groups.get(kind)!.push(item);
        }
        const sections = Array.from(groups.entries()).map(([kind, items]) => {
            const rows = items.map((item) => [
                `${item.favorite ? '♥ ' : ''}${
                    item.is_default ? '★ ' : ''}${esc(item.name || '')}`,
                esc(kindName[kind] || kind),
                item.is_default
                    ? '<b class="desk-suite-state good">默认</b>' : '—',
                `<button class="desk-suite-link"
                    data-lab-run="template-set-default"
                    data-template-id="${esc(item.id || '')}"
                    data-template-kind="${esc(item.kind || '')}">设为默认</button>
                 <button class="desk-suite-link"
                    data-lab-run="template-clear-default"
                    data-template-id="${esc(item.id || '')}"
                    data-template-kind="${esc(item.kind || '')}">取消默认</button>
                 <button class="desk-suite-link"
                    data-lab-run="template-favorite"
                    data-template-id="${esc(item.id || '')}">
                    ${item.favorite ? '取消收藏' : '收藏'}</button>`,
            ]);
            return `<h4>${esc(kindName[kind] || kind)}
                <span class="desk-muted">${items.length}</span></h4>
                <div class="desk-suite-table-wrap"><table
                    class="desk-suite-table">
                    <thead><tr><th>模板</th><th>类型</th><th>默认</th>
                        <th>操作</th></tr></thead>
                    <tbody>${rows.map((row) => `<tr>${
                        row.map((cell) => `<td>${cell}</td>`).join('')}</tr>`)
                        .join('')}</tbody>
                </table></div>`;
        }).join('');
        return `${sections}
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-lab-run="template-favorite-all"
                    data-favorite="1">收藏全部</button>
                <button class="desk-tool" data-lab-run="template-favorite-all"
                    data-favorite="0">取消全部收藏</button>
                <button class="desk-tool" data-lab-run="templates-clear-default">
                    清除全部默认</button>
                <button class="desk-tool" data-lab-run="template-fav-export">
                    导出收藏</button>
                <label class="desk-tool">导入收藏
                    <input type="file" data-lab="template-fav-file"
                        accept="application/json,.json" style="display:none">
                </label>
            </div>`;
    }

    private renderTemplateList(): void {
        const box = this.element.querySelector('#lab-template-list');
        if (box) box.innerHTML = this.templateListHtml();
    }

    /** 资产配置页：实验记录可选列表 + 上次结果 ✓ */
    private renderAllocation(): void {
        const runsBox = this.element.querySelector('#lab-alloc-runs');
        if (runsBox) {
            const ledger = (this.data.ledger || {}) as Record<string, any>;
            const records = (ledger.records || []) as Array<
                Record<string, any>>;
            if (!records.length) {
                runsBox.innerHTML = '还没有实验记录；先在因子评估生成策略并回测，或点「刷新实验」。';
            } else {
                runsBox.innerHTML = table(
                    ['选', '预算', 'run_id', '策略', '阶段', '夏普'],
                    records.slice(-12).reverse().map((row) => [
                        `<input type="checkbox" data-alloc-run value="${
                            esc(row.run_id || '')}">`,
                        `<input type="number" step="0.1" min="0"
                            data-alloc-budget value="1" style="width:62px">`,
                        `<span class="desk-muted">${
                            esc(row.run_id || '')}</span>`,
                        esc(row.strategy || ''),
                        esc(row.stage || ''),
                        num(row.metrics?.sharpe, 3),
                    ]));
            }
        }
        const box = this.element.querySelector('#lab-alloc-out');
        if (!box) return;
        const result = (this.data.allocation || {}) as Record<string, any>;
        if (!result || !result.key) {
            box.innerHTML = '';
            return;
        }
        const metrics = (result.metrics || {}) as Record<string, any>;
        const constraints = (result.constraints || {}) as Record<string, any>;
        const chart = ((result.charts || []) as Array<
            Record<string, any>>)[0];
        const source = chart
            ? (window.location.protocol === 'file:'
                ? `file:///${String(chart.file || '').replace(/\\/g, '/')}`
                : String(chart.url || ''))
            : '';
        const rows = ((result.weights || []) as Array<
            Record<string, any>>).slice(-8);
        const keys = rows.length ? Object.keys(rows[0]) : [];
        box.innerHTML = `
            <section class="desk-suite-card">
                <h3>资产配置结果 <span class="desk-muted">${
                    esc(result.method || '')} · ${
                    esc(result.n_strategies || '')} 条序列</span></h3>
                <div class="desk-suite-kv">
                    <span>年化 <b>${num(metrics.annual_return, 4)}</b></span>
                    <span>夏普 <b>${num(metrics.sharpe, 3)}</b></span>
                    <span>回撤 <b>${num(metrics.max_drawdown, 4)}</b></span>
                    <span>换手 <b>${num(metrics.turnover_oneway_mean, 3)}</b></span>
                    <span>成本 <b>${num(metrics.cost_total, 5)}</b></span>
                    <span>有效持仓 <b>${num(metrics.effective_n, 1)}</b></span>
                    <span>最大权重 <b>${num(metrics.max_weight, 3)}</b></span>
                    <span>执行 <b>${esc(metrics.execution || 'next_close')}</b></span>
                </div>
                <div class="desk-suite-kv">
                    <span>下限 <b>${esc(JSON.stringify(constraints.min_weight ?? null))}</b></span>
                    <span>上限 <b>${esc(JSON.stringify(constraints.max_weight ?? null))}</b></span>
                    <span>换手上限 <b>${esc(constraints.turnover_limit ?? '—')}</b></span>
                    ${result.snapshot_id ? `<span>快照 <b>${esc(result.snapshot_id)}</b></span>` : ''}
                    ${result.ledger_run_id ? `<span>台账 <b>${esc(result.ledger_run_id)}</b></span>` : ''}
                </div>
                ${table(keys, rows.map((row) => keys.map((key) =>
                    esc(String(row[key] ?? '')))))}
                ${source ? `<div class="lab-chart-grid"><figure class="lab-chart">
                    <iframe src="${esc(source)}" loading="lazy"></iframe>
                </figure></div>` : ''}
            </section>`;
    }

    private allocationBound(name: string): unknown {
        const raw = this.value(name);
        if (!raw) return undefined;
        try {
            const parsed = JSON.parse(raw);
            if (typeof parsed === 'number' || (parsed && typeof parsed === 'object')) {
                return parsed;
            }
        } catch { /* fall through */ }
        const value = Number(raw);
        return Number.isFinite(value) ? value : undefined;
    }

    private allocationJson(name: string): unknown {
        const raw = this.value(name);
        if (!raw) return undefined;
        try {
            return JSON.parse(raw);
        } catch {
            return undefined;
        }
    }

    private renderExperiments(): void {
        const box = this.element.querySelector('#lab-exp-out');
        if (!box) return;
        const ledger = (this.data.ledger || {}) as Record<string, any>;
        const wizard = (this.data.wizard || {}) as Record<string, any>;
        const pipeline = (this.data.pipeline || {}) as Record<string, any>;
        const verdict = (this.data.verdict || {}) as Record<string, any>;
        const records = (ledger.records || []) as Array<Record<string, any>>;
        const stages = (wizard.stages || []) as Array<Record<string, any>>;
        const advance = (pipeline.can_advance || {}) as Record<string, any>;

        const state = String(verdict.verdict || 'pending');
        const stateClass = state === 'pass' ? 'good'
            : (state === 'watch' ? 'live' : (state === 'fail' ? 'bad' : 'muted'));
        const verdictHtml = verdict.label
            ? `<div class="desk-suite-kv">
                   <span>当前策略 <b>${esc(verdict.label)}</b></span>
                   <span>门槛 <b>${num(verdict.n_passed, 0)} / ${
                       num(verdict.n_checks, 0)}</b></span>
                   <span>缺失 <b>${num(verdict.n_missing, 0)}</b></span>
               </div>
               <div class="desk-suite-hint">${esc(verdict.next || '')}</div>`
            : '<div class="desk-suite-hint">还没有当前策略结论；先在因子评估生成策略并完成下游检验。</div>';

        const stageRows = stages.map((row) => {
            const can = Boolean(row.can_check);
            const passed = Boolean(row.passed);
            const failures = (row.failures || []) as string[];
            return [
                esc(row.label || row.stage || ''),
                `<span class="desk-suite-state ${
                    passed ? 'good' : 'muted'}">${
                    passed ? '已通过' : '未通过'}</span>`,
                esc(row.checked_at || '—'),
                esc(failures.join('；') || '—'),
                can ? `<button class="desk-suite-link"
                    data-lab-run="experiments-check"
                    data-exp-stage="${esc(String(row.stage || ''))}">一键检查</button>`
                    : '<span class="muted">等待前一步</span>',
            ];
        });

        const recordRows = records.slice(-12).reverse().map((row) => {
            const metrics = Object.entries(
                (row.metrics || {}) as Record<string, unknown>)
                .filter(([, value]) => typeof value === 'number')
                .slice(0, 3)
                .map(([key, value]) => `${key}=${num(value, 3)}`)
                .join(' ');
            return [
                `<input type="checkbox" data-exp-run value="${
                    esc(row.run_id || '')}">`,
                `<input type="number" step="0.1" min="0"
                    data-exp-budget value="1" style="width:62px">`,
                `<span class="desk-muted">${esc(row.run_id || '')}</span>`,
                esc(row.stage || ''),
                esc(row.strategy || ''),
                esc(metrics || '—'),
                esc(row.created_at || ''),
                `<button class="desk-suite-link"
                    data-lab-run="experiments-reproduce"
                    data-exp-run-id="${esc(row.run_id || '')}">复现</button>
                 <button class="desk-suite-link" data-lab-run="apply-run"
                    data-exp-run-id="${esc(row.run_id || '')}">Apply run</button>
                 <button class="desk-suite-link"
                    data-lab-run="experiments-overlay"
                    data-exp-run-id="${esc(row.run_id || '')}">叠到图表</button>`,
            ];
        });
        const compare = (this.data.experimentCompare || {}) as
            Record<string, any>;
        const compareRows = (compare.frame || []) as Array<
            Record<string, any>>;
        const compareKeys = compareRows.length
            ? Object.keys(compareRows[0]) : [];
        const compareHtml = compare.action === 'compare'
            ? `<section class="desk-suite-card">
                <h3>实验对比 <span class="desk-muted">${
                    compareRows.length} 条</span></h3>
                ${table(compareKeys, compareRows.map((row) =>
                    compareKeys.map((key) => esc(String(row[key] ?? '')))))}
            </section>` : '';

        const allocation = (this.data.allocation || {}) as
            Record<string, any>;
        const allocMetrics = (allocation.metrics || {}) as
            Record<string, any>;
        const allocChart = ((allocation.charts || []) as Array<
            Record<string, any>>)[0];
        const allocSource = allocChart
            ? (window.location.protocol === 'file:'
                ? `file:///${String(allocChart.file || '').replace(/\\/g, '/')}`
                : String(allocChart.url || ''))
            : '';
        const allocRows = ((allocation.weights || []) as Array<
            Record<string, any>>).slice(-8);
        const allocKeys = allocRows.length
            ? Object.keys(allocRows[0]) : [];
        const allocationHtml = allocation.key
            ? `<section class="desk-suite-card">
                <h3>多策略分配 <span class="desk-muted">${
                    esc(allocation.method || '')}</span></h3>
                <div class="desk-suite-kv">
                    <span>年化 <b>${num(allocMetrics.annual_return, 4)}</b></span>
                    <span>夏普 <b>${num(allocMetrics.sharpe, 3)}</b></span>
                    <span>回撤 <b>${num(allocMetrics.max_drawdown, 4)}</b></span>
                    <span>换手 <b>${num(allocMetrics.turnover_mean, 3)}</b></span>
                </div>
                ${table(allocKeys, allocRows.map((row) =>
                    allocKeys.map((key) => esc(String(row[key] ?? '')))))}
                ${allocSource ? `<div class="lab-chart-grid"><figure class="lab-chart">
                    <iframe src="${esc(allocSource)}" loading="lazy"></iframe>
                </figure></div>` : ''}
            </section>` : '';
        const snapshots = (this.data.snapshots || []) as Array<
            Record<string, any>>;
        const snapshotRows = snapshots.map((row) => [
            esc(row.name || ''),
            `<span class="desk-muted">${esc(row.version_id || '')}</span>`,
            esc(row.kind || ''),
            esc(row.instrument || '—'),
            num(row.metrics?.sharpe, 3),
            `<button class="desk-suite-link"
                data-lab-run="snapshot-overlay"
                data-layer-snapshot="${esc(row.version_id || '')}"
                data-layer-instrument="${esc(row.instrument || '')}"
                data-layer-name="${esc(row.name || '')}">叠到图表</button>
             <button class="desk-suite-link" data-lab-run="apply-run"
                data-apply-version="${esc(row.version_id || '')}">Apply run</button>`,
        ]);
        const snapshotsHtml = `<section class="desk-suite-card">
            <h3>研究快照 <span class="desk-muted">${snapshots.length} 个</span></h3>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-lab-run="snapshots-refresh">刷新快照</button>
            </div>
            ${table(['名称', 'version_id', '类型', '合约', '夏普', '操作'],
                snapshotRows,
                '还没有研究快照；在实验记录里点「叠到图表」会自动发布')}
        </section>`;
        const batch = (this.data.batch || {}) as Record<string, any>;
        const batchRows = ((batch.results || []) as Array<
            Record<string, any>>).map((row) => [
            esc(row.name || ''),
            row.ok ? '<span class="desk-suite-state good">完成</span>'
                : '<span class="desk-suite-state bad">失败</span>',
            num(row.metrics?.trades, 0), num(row.metrics?.sharpe, 3),
            esc(row.error || ''),
        ]);
        const batchHtml = batch.n
            ? `<section class="desk-suite-card">
                <h3>批量实验结果 <span class="desk-muted">${
                    num(batch.n, 0)} 组</span></h3>
                ${table(['策略', '状态', '交易', '夏普', '错误'], batchRows)}
            </section>` : '';
        const library = (this.data.library || []) as Array<
            Record<string, any>>;
        const sortedLibrary = [...library].sort((left, right) => {
            const key = this.librarySort;
            const a = Number((left.metrics || {})[key]);
            const b = Number((right.metrics || {})[key]);
            if (Number.isFinite(a) && Number.isFinite(b)) return b - a;
            if (Number.isFinite(a)) return -1;
            if (Number.isFinite(b)) return 1;
            return String(left.name || '').localeCompare(
                String(right.name || ''));
        });
        const libraryRows = sortedLibrary.map((row) => [
            esc(row.name || ''), esc(row.kind || ''),
            num(row.metrics?.sharpe, 3),
            num(row.metrics?.net_return, 4),
            `<button class="desk-suite-link" data-lab-run="library-apply"
                data-library-id="${esc(row.id || '')}">套用</button>
             <button class="desk-suite-link" data-lab-run="library-backtest"
                data-library-id="${esc(row.id || '')}">回测</button>
             <button class="desk-suite-link" data-lab-run="library-candidate"
                data-library-id="${esc(row.id || '')}">加入候选</button>
             <button class="desk-suite-link danger" data-lab-run="library-delete"
                data-library-id="${esc(row.id || '')}">删除</button>`,
        ]);
        const libraryHtml = `<section class="desk-suite-card">
            <h3>因子 / 策略库 <span class="desk-muted">${
                library.length} 项</span></h3>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-lab-run="library-save-factors">保存当前因子</button>
                <button class="desk-tool" data-lab-run="library-save-strategy">保存当前策略</button>
                <button class="desk-tool" data-lab-run="library-backtest-all">回测全部</button>
                <button class="desk-tool" data-lab-run="library-curves">净值曲线</button>
                <label class="desk-muted">排序
                    <select data-lab="library-sort">
                        <option value="sharpe"${this.librarySort === 'sharpe'
                            ? ' selected' : ''}>夏普</option>
                        <option value="net_return"${this.librarySort === 'net_return'
                            ? ' selected' : ''}>净收益</option>
                        <option value="created_at"${this.librarySort === 'created_at'
                            ? ' selected' : ''}>时间</option>
                    </select>
                </label>
            </div>
            ${table(['名称', '类型', '夏普', '净收益', '操作'], libraryRows,
                '库还是空的；在因子 / 策略结果里点保存')}
            ${this.libraryChart(sortedLibrary, 'sharpe', '库项目夏普对比')}
            ${this.libraryChart(sortedLibrary, 'net_return', '库项目净收益对比')}
            ${this.libraryChart(sortedLibrary, 'max_drawdown', '库项目回撤对比')}
            ${this.libraryCurvesSvg()}
            ${((this.data.libraryBatch || []) as Array<Record<string, any>>).length
                ? table(['库项目', '状态', '夏普', '净收益', '错误'],
                    ((this.data.libraryBatch || []) as Array<Record<string, any>>)
                        .map((row) => [esc(row.id || ''),
                            row.ok ? '完成' : '失败',
                            num(row.metrics?.sharpe, 3),
                            num(row.metrics?.net_return, 4),
                            esc(row.error || '')]))
                : ''}
        </section>`;
        const candidates = (this.data.candidates || []) as Array<
            Record<string, any>>;
        const candidateRows = candidates.map((row) => {
            const check = (row.check || {}) as Record<string, any>;
            return [
                `<span class="desk-muted">${esc(row.run_id || '')}</span>`,
                esc(row.name || ''),
                `<span class="desk-suite-state ${
                    check.passed ? 'good' : 'muted'}">${
                    check.passed ? '通过' : '待检查'}</span>`,
                num(row.metrics?.sharpe, 3),
                num(row.metrics?.max_drawdown, 4),
                `<button class="desk-suite-link"
                    data-lab-run="candidates-remove"
                    data-exp-run-id="${esc(row.run_id || '')}">移除</button>`,
            ];
        });
        const candidatesHtml = candidates.length
            ? `<section class="desk-suite-card">
                <h3>发布候选 <span class="desk-muted">${
                    candidates.length} 个</span></h3>
                ${table(['run_id', '策略', '检查', '夏普', '回撤', '操作'],
                    candidateRows)}
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-lab-run="candidates-report">导出检查单</button>
                </div>
            </section>` : '';
        const report = (this.data.report || {}) as Record<string, any>;
        const reportHtml = report.path
            ? `<section class="desk-suite-card">
                <h3>研究报告 <span class="desk-muted">${
                    esc(report.run_id || '')}</span></h3>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-lab-run="report-print">打印 / 导出 PDF</button>
                    <button class="desk-tool primary" data-lab-run="report-pdf">生成 PDF</button>
                </div>
                <details class="desk-suite-form">
                    <summary>PDF 页眉 / 页脚 / 边距</summary>
                    <label>Logo URL / 路径<input data-lab="pdf-logo"
                        placeholder="可选"></label>
                    <label>上传 Logo<input type="file" data-lab="pdf-logo-file"
                        accept="image/*"></label>
                    <label>Logo 位置<select data-lab="pdf-logo-position">
                        <option value="left">页眉左</option>
                        <option value="center">页眉中</option>
                        <option value="right">页眉右</option>
                        <option value="none">仅封面</option>
                    </select></label>
                    <label>Logo 宽度<input data-lab="pdf-logo-width"
                        value="42mm" placeholder="42mm"></label>
                    <label>Logo 高度<input data-lab="pdf-logo-height"
                        value="10mm" placeholder="10mm"></label>
                    <label>Logo 透明度<input data-lab="pdf-logo-opacity"
                        type="number" min="0" max="1" step="0.1" value="1"></label>
                    <label>Logo 缩放<select data-lab="pdf-logo-fit">
                        <option value="contain">完整显示</option>
                        <option value="cover">裁剪填满</option>
                        <option value="fill">拉伸填满</option>
                    </select></label>
                    <label>Logo 对齐<select data-lab="pdf-logo-align">
                        <option value="left">左</option>
                        <option value="center" selected>中</option>
                        <option value="right">右</option>
                    </select></label>
                    <div data-pdf-logo-box style="overflow:hidden;border:1px dashed #9ca3af;
                        border-radius:4px;max-width:240px;background-image:
                        linear-gradient(45deg,#e5e7eb 25%,transparent 25%),
                        linear-gradient(-45deg,#e5e7eb 25%,transparent 25%),
                        linear-gradient(45deg,transparent 75%,#e5e7eb 75%),
                        linear-gradient(-45deg,transparent 75%,#e5e7eb 75%);
                        background-size:12px 12px;background-position:0 0,0 6px,6px -6px,-6px 0">
                        <img data-pdf-logo-preview alt=""
                            style="width:100%;height:100%;object-fit:contain">
                    </div>
                    <label>页脚文字<input data-lab="pdf-footer"
                        placeholder="可选"></label>
                    <label>页边距<input data-lab="pdf-margin"
                        value="16mm"></label>
                </details>
                <div class="desk-suite-hint">${esc(report.path || '')}</div>
                <pre class="lab-report-preview">${
                    esc(String(report.markdown || '').slice(0, 4000))}</pre>
            </section>` : '';
        const reproduced = (this.data.reproduced || {}) as
            Record<string, any>;
        const reproduceHtml = reproduced.ok
            ? `<div class="desk-suite-hint">最近复现：${
                esc(reproduced.run_id || '')}</div>` : '';
        const nextHtml = ['robustness', 'papertrade', 'live'].map((stage) => {
            const item = advance[stage] || {};
            return `<span>${stage}：${item.ok
                ? '<b class="desk-suite-state good">可进入</b>'
                : '<b class="desk-suite-state bad">被拦截</b>'}</span>`;
        }).join('');

        box.innerHTML = `
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>当前策略 <span class="desk-suite-state ${stateClass}">${
                    esc(verdict.label || '待判定')}</span></h3>
                ${verdictHtml}
                <div class="desk-suite-hint">${nextHtml || '—'}</div>
            </section>
            <section class="desk-suite-card">
                <h3>发布检查 <span class="desk-muted">${
                    wizard.ready_for_live ? '可上实盘' : '未就绪'}</span></h3>
                ${table(['阶段', '状态', '检查时间', '未通过原因', '操作'],
                    stageRows, '还没有发布检查记录')}
            </section>
        </div>
        <section class="desk-suite-card">
            <h3>实验记录 <span class="desk-muted">${records.length} 条</span></h3>
            ${table(['选择', '预算', 'run_id', '阶段', '策略', '指标', '时间', '操作'], recordRows,
                '还没有实验记录；生成策略回测 / 组合回测会自动写入')}
        </section>
        ${compareHtml}
        ${allocationHtml}
        ${reproduceHtml}
        ${snapshotsHtml}
        ${libraryHtml}
        ${candidatesHtml}
        ${batchHtml}
        ${reportHtml}`;
        this.renderResearchLayers();
        this.renderApplied();
    }

    private setInputValue(name: string, value: unknown): void {
        const input = this.input(name);
        if (!input || value === undefined || value === null) return;
        if (input instanceof HTMLInputElement && input.type === 'checkbox') {
            input.checked = Boolean(value);
            return;
        }
        input.value = typeof value === 'object'
            ? JSON.stringify(value) : String(value);
    }

    private applyRunToForm(mode: string): void {
        const result = (this.data.applied || {}) as Record<string, any>;
        const params = (result.params || {}) as Record<string, any>;
        if (mode === 'signal') {
            this.setInputValue('sg-name',
                result.source?.name || params.name || '');
            const expression = String(params.expression ||
                ((Array.isArray(params.factors) && params.factors[0])
                    ? params.factors[0].expression || '' : ''));
            this.setInputValue('sg-expression', expression);
            this.setInputValue('sg-horizon', params.horizon ?? 1);
            this.setInputValue('sg-groups', params.n_groups ?? 5);
            this.setInputValue('sg-ratios', Array.isArray(params.ratios)
                ? params.ratios.join(',') : params.ratios ?? '0.6,0.2,0.2');
            this.setInputValue('sg-purge', params.purge ?? true);
            this.setInputValue('sg-method', params.method || 'spearman');
            this.setInputValue('sg-direction',
                params.direction ?? 'auto');
            this.setInputValue('sg-cost', params.cost ?? 0);
            this.setInputValue('sg-timing', params.timing_window ?? 60);
            this.setInputValue('sg-long-short', params.long_short ?? true);
            this.select('signal');
        } else if (mode === 'allocation') {
            this.setInputValue('alloc-method', params.method || 'equal');
            this.setInputValue('alloc-window', params.window ?? 60);
            this.setInputValue('alloc-rebalance', params.rebalance ?? 1);
            this.setInputValue('alloc-cost', params.cost ?? 0);
            this.setInputValue('alloc-periods', params.periods ?? 0);
            this.setInputValue('alloc-minweight', params.min_weight ?? '');
            this.setInputValue('alloc-maxweight', params.max_weight ?? '');
            this.setInputValue('alloc-turnover', params.turnover_limit ?? 0);
            this.setInputValue('alloc-riskaversion',
                params.risk_aversion ?? 2);
            this.setInputValue('alloc-rf', params.rf ?? 0);
            this.setInputValue('alloc-nclusters', params.n_clusters ?? 3);
            this.setInputValue('alloc-benchmark', params.benchmark ?? '');
            this.setInputValue('alloc-benchmark-weights',
                params.benchmark_weights ?? '');
            this.setInputValue('alloc-custom-file', params.custom_file ?? '');
            this.setInputValue('alloc-custom-params',
                params.custom_params ?? '');
            this.setInputValue('alloc-longshort', params.allow_short ?? false);
            this.select('allocation');
        } else if (mode === 'workflow') {
            const config = (params.config && typeof params.config === 'object')
                ? params.config : params;
            this.setInputValue('wf-config', JSON.stringify({
                name: result.source?.name || 'workflow',
                ...config,
            }, null, 2));
            this.select('workflow');
        }
        this.setStatus('lab-exp-status', `已带入 ${mode} 表单（可编辑后重新运行）`);
    }

    private renderApplied(): void {
        const box = this.element.querySelector('#lab-apply-out');
        if (!box) return;
        const result = (this.data.applied || {}) as Record<string, any>;
        if (!result || !result.ok) {
            box.innerHTML = '';
            return;
        }
        const files = (result.files || []) as Array<Record<string, any>>;
        const extra = (result.extra_files || []) as Array<
            Record<string, any>>;
        const conflicts = (result.conflicts || []) as string[];
        const write = (result.write || null) as Record<string, any> | null;
        const source = (result.source || {}) as Record<string, any>;
        const mode = String(result.mode || '');
        const fileRows = files.map((item) => [
            esc(String(item.name || '')),
            `<span class="desk-suite-state ${
                item.status === 'conflict' ? 'bad'
                    : (item.status === 'same' ? 'muted' : 'good')}">${
                esc(String(item.status || ''))}</span>`,
            esc(String(item.action || '')),
            num(item.size, 0),
            item.is_binary ? 'binary' : 'text',
            `<pre class="lab-report-preview">${
                esc(String(item.diff || '').slice(0, 1200))}</pre>`,
        ]);
        const extraRows = extra.map((item) => [
            esc(String(item.name || '')), num(item.size, 0),
            item.is_binary ? 'binary' : 'text',
        ]);
        const writeLine = write
            ? `<div class="desk-suite-hint">已写入：${
                esc(((write.written || []) as string[]).join(', ') || '—')}
                · 冲突跳过：${
                esc(((write.conflicts_untouched || []) as string[])
                    .join(', ') || '—')}
                · 已在原样：${
                esc(((write.skipped_same || []) as string[]).join(', ') || '—')}
                · 备份：${num(((write.backups || []) as unknown[]).length, 0)}</div>`
            : '';
        const spec = result.spec;
        const specBox = spec && typeof spec === 'object'
            ? `<div class="desk-suite-doc">
                <div class="desk-suite-doc-head">可编辑 spec（JSON）</div>
                <label class="wide"><textarea data-lab="apply-spec-json" rows="12">${
                    esc(JSON.stringify(spec, null, 2))}</textarea></label>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary"
                        data-lab-run="apply-run-backtest">按此 spec 生成并回测</button>
                </div></div>` : '';
        const modeButtons = mode === 'signal'
            ? `<button class="desk-tool" data-lab-run="apply-run-goto"
                data-apply-mode="signal">带入 Signal 页</button>`
            : (mode === 'allocation'
                ? `<button class="desk-tool" data-lab-run="apply-run-goto"
                    data-apply-mode="allocation">带入资产配置页</button>`
                : (mode === 'workflow'
                    ? `<button class="desk-tool" data-lab-run="apply-run-goto"
                        data-apply-mode="workflow">带入工作流页</button>`
                    : ''));
        const conflictButtons = conflicts.length
            ? `<button class="desk-tool danger"
                data-lab-run="apply-run-overwrite">覆盖冲突（先备份）</button>`
            : '';
        box.innerHTML = `<section class="desk-suite-card">
            <h3>Apply run <span class="desk-suite-state live">${
                esc(mode)}</span> <span class="desk-muted">${
                esc(String(result.source_type || ''))} · ${
                esc(String(result.source_id || ''))}</span></h3>
            <div class="desk-suite-kv">
                <span>名称 <b>${esc(String(source.name || '—'))}</b></span>
                <span>工作区 <b>${esc(String(result.workspace || '—'))}</b></span>
                <span>源码文件 <b>${files.length}</b></span>
                <span>冲突 <b>${conflicts.length}</b></span>
                <span>额外文件 <b>${extra.length}</b></span>
            </div>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-lab-run="apply-run-write">写入工作区（不覆盖冲突）</button>
                ${conflictButtons}
                ${modeButtons}
            </div>
            ${writeLine}
            ${specBox}
            <h3 style="margin-top:12px">项目文件 / diff</h3>
            ${table(['文件', '状态', '动作', '大小', '类型', 'diff'], fileRows, '没有可还原的源码文件')}
            ${extraRows.length ? `<h3 style="margin-top:12px">额外 / 二进制文件（不会删除或覆盖）</h3>
                ${table(['文件', '大小', '类型'], extraRows)}` : ''}
            <div class="desk-suite-hint">参数：${
                esc(JSON.stringify(result.params || {}).slice(0, 1200))}</div>
            <div class="desk-suite-hint">上游绑定：${
                esc(JSON.stringify(result.bindings || {}).slice(0, 1200))}</div>
        </section>`;
    }

    // ------------------------------------------------------------ 渲染：流水线
    private renderPipeline(): void {
        const box = this.element.querySelector('#lab-pl-out');
        if (!box) return;
        const result = (this.data.pipeline || {}) as Record<string, any>;
        const status = (result.status || []) as Array<Record<string, any>>;
        const advance = (result.can_advance || {}) as Record<string, any>;
        if (!status.length) {
            box.innerHTML = '<div class="desk-suite-empty">还没有流水线状态。</div>';
            return;
        }
        const rows = status.map((row) => {
            const passed = Boolean(row.passed);
            return [
                esc(row.stage || ''),
                `<span class="desk-suite-state ${
                    passed ? 'good' : 'muted'}">${
                    passed ? '已通过' : '未通过'}</span>`,
                esc(row.checked_at || '—'),
                String(row.run_id || '—'),
                esc(row.failures || ''),
            ];
        });
        const next = ['robustness', 'papertrade', 'live'].map((stage) => {
            const item = advance[stage] || {};
            const ok = Boolean(item.ok);
            const reasons = (item.reasons || []) as string[];
            return `<div class="desk-suite-kv"><span>${
                ok ? '<span class="desk-suite-state good">可进入</span>'
                    : '<span class="desk-suite-state bad">被拦截</span>'}
                <b>${esc(stage)}</b>${
                reasons.length
                    ? `　<span class="desk-muted">${
                        esc(reasons.join('；'))}</span>`
                    : ''}</span></div>`;
        }).join('');
        box.innerHTML = `
            <section class="desk-suite-card">
                <h3>五阶段状态 <span class="desk-muted">${
                    esc(result.root || '')}</span></h3>
                ${table(['阶段', '状态', '检查时间', 'run_id', '未通过原因'], rows)}
                <h3 style="margin-top:12px">能否进入下一步</h3>
                ${next}
            </section>`;
    }

    // ------------------------------------------------------------ 渲染：发布向导
    private renderWizard(): void {
        const box = this.element.querySelector('#lab-wz-out');
        if (!box) return;
        const result = (this.data.wizard || {}) as Record<string, any>;
        const stages = (result.stages || []) as Array<Record<string, any>>;
        const risk = (this.data.risk || {}) as Record<string, any>;
        if (!stages.length && !risk.rows) {
            box.innerHTML = '<div class="desk-suite-empty">'
                + '点「刷新状态」读取流水线。</div>';
            return;
        }
        const ready = Boolean(result.ready_for_live);
        const badge = `<span class="desk-suite-state ${
            ready ? 'good' : 'muted'}">${
            ready ? '可上实盘' : '未就绪'}</span>`;
        const rows = stages.map((row) => {
            const passed = Boolean(row.passed);
            const can = Boolean(row.can_check);
            const metrics = Object.keys(
                (row.available_metrics || {}) as Record<string, unknown>);
            const blockers = (row.blockers || []) as string[];
            const failures = (row.failures || []) as string[];
            const action = can
                ? `<button class="desk-suite-link" data-wz-check="${
                    esc(row.stage)}"${metrics.length ? '' : ' disabled'}>一键检查</button>`
                : `<span class="muted">${esc(blockers.join('；') || '前一步未通过')}</span>`;
            return [
                esc(row.label || row.stage || ''),
                `<span class="desk-suite-state ${
                    passed ? 'good' : 'muted'}">${
                    passed ? '已通过' : '未通过'}</span>`,
                esc(row.checked_at || '—'),
                esc(row.run_id || '—'),
                metrics.length ? `${metrics.length} 个指标`
                    : '<span class="muted">无记录</span>',
                esc(failures.join('；') || '—'),
                action,
            ];
        });
        const artifacts = (result.artifacts || []) as string[];
        const riskHtml = risk.rows ? `<section class="desk-suite-card">
            <h3>风险预算表 <span class="desk-muted">${
                esc(risk.path || '')}</span></h3>
            ${table(['项目', '数值', '说明'],
                (risk.rows as Array<Record<string, any>>).map((row) => [
                    esc(row.item), esc(row.value), esc(row.note),
                ]))}
        </section>` : '';
        const artifactsHtml = artifacts.length
            ? `<section class="desk-suite-card">
                <h3>阶段通过记录</h3>
                ${table(['文件'], artifacts.map((item) => [
                    `<span class="desk-muted">${esc(item)}</span>`,
                ]))}
            </section>`
            : '';
        box.innerHTML = `
        <section class="desk-suite-card">
            <h3>发布进度 ${badge} <span class="desk-muted">${
                esc(result.root || '')}</span></h3>
            ${table(['阶段', '状态', '检查时间', 'run_id', '记录', '未通过原因', '操作'],
                rows, '还没有流水线状态')}
            <div class="desk-suite-hint">
                顺序固定：回测 → 稳健性 → 模拟盘 → 实盘。前一步没过，「一键检查」
                会锁在后面的阶段上。
            </div>
        </section>
        ${riskHtml}
        ${artifactsHtml}`;
    }

    // ------------------------------------------------------------ 渲染：台账
    private renderLedger(): void {
        const box = this.element.querySelector('#lab-lg-out');
        if (!box) return;
        const result = (this.data.ledger || {}) as Record<string, any>;
        if (result.action === 'manifest') {
            const files = ((result.manifest || {}).files || []) as Array<
                Record<string, any>>;
            box.innerHTML = `<section class="desk-suite-card">
                <h3>数据清单（sha256）</h3>
                ${table(['文件', '行数', '起止', 'sha256'],
                    files.map((row) => [
                        esc(row.path || ''), num(row.rows, 0),
                        esc(`${row.start || '—'} ~ ${row.end || '—'}`),
                        `<span class="desk-muted">${esc(
                            String(row.sha256 || '').slice(0, 12))}…</span>`,
                    ]), '没有登记数据文件')}
            </section>`;
            return;
        }
        const records = (result.records || []) as Array<Record<string, any>>;
        const rows = records.map((row) => {
            const metrics = Object.entries(
                (row.metrics || {}) as Record<string, unknown>)
                .filter(([, value]) => typeof value === 'number')
                .slice(0, 3)
                .map(([key, value]) => `${key}=${num(value, 3)}`)
                .join(' ');
            return [
                `<span class="desk-muted">${esc(row.run_id || '')}</span>`,
                esc(row.stage || ''), esc(row.strategy || ''),
                esc(metrics || '—'),
                esc(row.created_at || ''),
                esc(String(row.notes || '').slice(0, 40)),
            ];
        });
        box.innerHTML = `<section class="desk-suite-card">
            <h3>实验记录 <span class="desk-muted">${records.length} 条</span></h3>
            ${table(['run_id', '阶段', '策略', '指标', '时间', '备注'], rows,
                '台账还是空的（回测后 Ledger.record_backtest 写一条）')}
        </section>`;
    }
}
