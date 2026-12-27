/**
 * SettingsPage —— 「设置」页（复刻 miniqt 设置界面 ✓）
 *
 * 结构（`tradingview/设置页面样式*.png`）：
 *
 *   ┌ 左侧导航 ────────┬ 右侧内容 ──────────────────────────────┐
 *   │ 系统设置         │  本地文件 / 个性化 / 关于                │
 *   │ 图表设置         │  图表配置 / 图表颜色                     │
 *   └──────────────────┴────────────────────────────────────────┘
 *
 * 所有值都通过 `onSetting(key, value)` 交给 `DeskApp` → 后端 `set_setting`
 * 落盘（`~/.minibt/desk_user_prefs.json`），重开也在 ✓。
 * 数据目录 / 帮助 / 反馈这些动作走 `onCommand`（`open_data_dir` / `open_url`）。
 */
import { LINE_COLORS } from './indicator-settings';
import { normalizeDrawingDefaults } from '../drawing/options';
import {
    PI_ASSISTANT_DEFAULTS, PI_ASSISTANT_SETTING_KEYS,
} from './pi-settings';
import {
    THEME_OPTIONS, normalizeThemeSetting, themeMode,
} from './theme';
import {
    editorShortcutsForPlatform, editorShortcutCount, shortcutKeyCaps,
    isMacPlatform,
} from './editor-shortcuts';
import { KEYMAP_PRESETS } from './editor-keymaps';
import { getAppLanguage, t } from './i18n';
import { resetOnboardingState } from './onboarding';
import { uiConfirm } from './ui-dialogs';
// ★ 设置页英文词典已拆到懒加载包 `desk-settings-en.js`（仅英文界面加载 ✓）
import { settingsT } from './i18n/settings-dict';
import { clientFailures, type ClientFailure } from './client-perf';
import { downloadText } from './download';
import {
    loadSettingsPanelsBundle, prefetchSettingsPanels,
} from './settings-panels-loader';
import {
    loadSettingsPagesBundle, loadSettingsSimBundle,
    prefetchSettingsPages, prefetchSettingsSim,
} from './settings-pages-loader';
import {
    parseCalendarOverridePreview, type CalendarOverridePreview,
} from './calendar-override-preview';
export {
    drawingDefaultsOf, TOOL_DEFAULT_LABELS, toolDefaultLabel,
    LENGTHS, HISTORIES,
} from './settings-shared';
import { ICONS } from './settings-shared';
export { CASH_PRESETS, FEE_MODES } from './settings-shared';

// 设置页页面词典由 `desk-settings-en.js` 在英文界面加载时注册 ✓

export type SettingsTheme = string;

export interface SettingsValues {
    theme?: SettingsTheme;
    /** 应用主题的**持久化键**（`user_prefs` 里的 `app_theme` ✓） */
    app_theme?: SettingsTheme;
    /** 界面语言：zh / en ✓ */
    app_lang?: string;
    theme_accent?: string;
    /** 自定义底色（`#RRGGBB`；空 = 用主题默认底色）✓ */
    theme_bg?: string;
    /** 对比度 0..100（50 = 默认）✓ */
    theme_contrast?: number;
    /** 「我的主题」命名预设（`theme_presets`）✓ */
    theme_presets?: Array<Record<string, unknown>>;
    /** 主题色背景透明度（0-100，默认 50%；仅图标背景） */
    theme_accent_opacity?: number;
    ui_zoom?: number;
    chart_history?: number;
    chart_data_length?: number;
    chart_color_up?: string;
    chart_color_down?: string;
    chart_color_crosshair?: string;
    chart_crosshair_style?: string;
    chart_defaults?: Record<string, unknown>;
    chart_alert_lines?: boolean;
    chart_events_visible?: boolean;
    chart_compress_gaps?: boolean;
    chart_pane_ratio?: number;
    ta_badge?: boolean;
    /** 期货行情源优先级（`futures,ctp` = 天勤优先（默认）✓） */
    feed_priority_futures?: string;
    /** 启动时恢复上次打开的图表 tab（默认开 ✓） */
    restore_session?: boolean;
    /** 策略计算超时（秒；超过强制解除忙状态） */
    strategy_timeout_sec?: number;
    /** 交易风控（0 = 关闭该规则） */
    risk_enabled?: boolean;
    risk_max_order_volume?: number;
    risk_price_band_pct?: number;
    risk_max_orders_per_min?: number;
    risk_max_rejects?: number;
    risk_max_daily_loss?: number;
    /** 持仓线（全局开关，默认开 ✓） */
    position_line?: boolean;
    /** 挂单线（全局开关，默认开 ✓） */
    order_line?: boolean;
    /** 全图表水印（默认开）；mode = code / name ✓ */
    /** 指标标签样式：classic / tradingview ✓ */
    indicator_legend_style?: string;
    watermark?: boolean;
    watermark_mode?: string;
    /** 实时图表商品搜索显示：code（默认）/ name（合约名称） */
    symbol_search_display?: string;
    /** 画线对象右键菜单语言：zh（默认中文）/ en（英文原版） */
    drawing_menu_lang?: string;
    /** 新建画线默认样式 {lineColor, lineStyle, width} */
    drawing_defaults?: Record<string, unknown>;
    /** 画线工具独立默认样式 / 参数 ✓ */
    drawing_tool_defaults?: Record<string, unknown>;
    /** 指标 / 策略图表更新频率（ms，10..3000） */
    indicator_refresh_interval_ms?: number;
    /** VP / 表格只在新 K 线更新 */
    indicator_custom_new_bar?: boolean;
    /** 运行日志：终端输出（默认开 ✓） */
    log_terminal?: boolean;
    editor_format_on_save?: boolean;
    /** 编辑器：手动指定 minibt 路径（默认关；找不到 minibt 时用来追踪注释） */
    tdx_root?: string;
    editor_minibt_path_enabled?: boolean;
    editor_minibt_path?: string;
    /** 运行日志：程序内输出（日志页 / 底部面板） */
    log_ui?: boolean;
    /** 编辑器字号基准（px；跟界面缩放相乘 ✓ v1.3.7） */
    editor_font_size?: number;
    /** 编辑器键位方案（default / vscode ✓ 2026-12-24） */
    editor_keymap?: string;
    /** 编辑器外观 / 行为（设置 → 编辑器） */
    editor_word_wrap?: boolean;
    editor_line_numbers?: boolean;
    editor_highlight_line?: boolean;
    editor_auto_close_brackets?: boolean;
    editor_tab_size?: number;
    editor_minimap?: boolean;
    /** 终端（v1.3.7-2：AI 对话改在终端里启动 ✓） */
    terminal_shell?: string;
    terminal_ai_command?: string;
    /** AI 助手（v1.3.7-4：内置会话 + 对话，任意 OpenAI 兼容接口 ✓） */
    ai_base_url?: string;
    ai_model?: string;
    ai_api_key?: string;
    ai_tools?: boolean;
    ai_max_turns?: number;
    /** PI 操控 desk：允许（默认开）/ 允许下单（默认关）✓ */
    ai_desk_allow?: boolean;
    ai_desk_order?: boolean;
    scheduler_enabled?: boolean;
    /** PI 悬浮球背景色（`''` = 默认配色） */
    pi_float_color?: string;
    /** 本机桥 / 外部 MCP 工具（默认都开 ✓） */
    ai_mcp_bridge?: boolean;
    ai_mcp_tools?: boolean;
    ai_price_in?: string;
    ai_price_out?: string;
    ai_context_window?: string;
    /** 图上事件圆点：true = 全部事件（默认只画中 / 高重要性） */
    chart_events_all?: boolean;
    /** 资讯本地历史保留天数（30 / 60 / 90 ✓） */
    info_history_days?: number;
    /** 指标选择器默认分组：all / overlay / sub */
    indicator_overlay_filter?: string;
    /** 播放条只显示有报价的合约 */
    ticker_only_quoted?: boolean;
    /** 首页自选默认分组：recent / all / favorites */
    watch_default_group?: string;
    /** PI 助手（设置 → PI 助手）✓ */
    pi_max_ui_messages?: number;
    pi_prune_ui_messages?: number;
    pi_stream_paint_ms?: number;
    pi_input_max_height?: number;
    pi_chat_font_size?: number;
    pi_tool_args_max_chars?: number;
    pi_tool_result_max_chars?: number;
    pi_thinking_max_chars?: number;
    pi_input_history_limit?: number;
    pi_image_compress?: boolean;
    pi_image_compress_size?: number;
    /** PI 每个会话自己的跟随开关：{sessionId: true}（默认关闭） */
    pi_follow_sessions?: Record<string, boolean>;
    /** Cline 式修改前预览：先看 diff、逐块接受/拒绝后再写盘（默认关闭） */
    pi_preapply_diff?: boolean;
}

/** 「设置 → 模拟账户」的数据（后端 `sim_analysis` 补丁 ✓） */
export interface SimAnalysis {
    initial_cash?: number;
    balance?: number;
    realized?: number;
    commission?: number;
    trades?: number;
    closes?: number;
    wins?: number;
}

export interface SimPayload {
    settings?: {
        initial_cash?: number;
        fee_mode?: string;
        fee_value?: number;
    };
    summary?: SimAnalysis;
    equity?: Array<[string, number]>;
    series?: Array<{ name: string; color?: string;
                     points: Array<[string, number]> }>;
    table?: { columns?: string[]; rows?: string[][] };
}

export interface SettingsPageOptions {
    theme: SettingsTheme;
    values: SettingsValues;
    version?: string;
    /** 改一个设置项（落盘 + 立即生效 ✓） */
    onSetting: (key: string, value: unknown) => void;
    /** 后端动作：`open_url` / `open_data_dir` ✓ */
    onCommand: (cmd: string, payload?: unknown) => void;
    /** 轻提示（告警通道保存 / 测试用 ✓） */
    onToast?: (level: string, text: string) => void;
    /** 打开顶栏「＋ 新建」菜单（行情源连接入口 ✓） */
    onNewMenu?: () => void;
    /** 「查看最近导出」→ 由 app 弹出菜单（打开文件 / 打开文件夹 ✓） */
    onExports?: (anchor: HTMLElement) => void;
}

/** 主题色候选（miniqt「主题色」下拉 ✓） */
export const ACCENTS: Array<{ value: string; label: string }> = [
    { value: '', label: '默认颜色' },
    { value: '#2962ff', label: '蓝色' },
    { value: '#1f9d55', label: '绿色' },
    { value: '#9c27b0', label: '紫色' },
    { value: '#ff9800', label: '橙色' },
    { value: '#e91e63', label: '玫红' },
];

/** 界面缩放（miniqt 有「跟随系统」，这里给固定档位 + 跟随 ✓） */
export const ZOOMS: Array<{ value: number; label: string }> = [
    { value: 0, label: '跟随系统' },
    { value: 0.8, label: '80%' },
    { value: 0.9, label: '90%' },
    { value: 1, label: '100%' },
    { value: 1.1, label: '110%' },
    { value: 1.25, label: '125%' },
];

const STYLE_ID = 'desk-settings-style';

const CSS = `
.desk-settings { position: absolute; inset: 0; display: flex;
    background: var(--desk-bg); color: var(--desk-text); overflow: hidden; }
.desk-settings-nav { flex: 0 0 210px; padding: 14px 10px; overflow-y: auto;
    border-right: 1px solid var(--desk-border); }
.desk-settings-group { color: var(--desk-muted); font-size: 10.5px;
    margin: 10px 8px 4px; letter-spacing: .4px; }
.desk-settings-link { display: flex; align-items: center; gap: 8px;
    padding: 7px 10px; border-radius: 6px; cursor: pointer; font-size: 12.5px;
    user-select: none; }
.desk-settings-link:hover { background: var(--desk-hover); }
.desk-settings-link.on { background: var(--desk-active); color: var(--desk-accent);
    font-weight: 600; }
.desk-settings-body { flex: 1 1 auto; overflow-y: auto; padding: 18px 26px 40px; }
.desk-settings-title { font-size: 20px; font-weight: 600; margin: 0 0 14px; }
.desk-settings-section { font-size: 14px; font-weight: 600; margin: 18px 0 8px; }
.desk-settings-color { width: 34px; min-width: 34px; padding: 0 2px;
    cursor: pointer; }
.desk-settings-input { height: 28px; padding: 0 8px; border-radius: 6px;
    border: 1px solid var(--desk-border); background: var(--desk-bg);
    color: var(--desk-text); font-size: 12px; }
.desk-settings-actions { display: flex; gap: 10px; margin: 14px 0 4px; }
.desk-settings-keys { display: flex; align-items: center; gap: 6px;
    flex-wrap: wrap; flex: 0 0 200px; }
.desk-settings-kbd { display: inline-flex; align-items: center;
    height: 22px; padding: 0 8px; border-radius: 5px; font-size: 11.5px;
    font-family: Consolas, 'JetBrains Mono', Menlo, monospace;
    border: 1px solid var(--desk-border); background: var(--desk-bg);
    color: var(--desk-text); white-space: nowrap; }
.desk-settings-kbd-sep { color: var(--desk-muted); font-size: 11px; }
.desk-settings-keyrow { display: flex; align-items: center; gap: 14px;
    padding: 8px 12px; border: 1px solid var(--desk-border);
    border-radius: 8px; background: var(--desk-panel);
    margin-bottom: 6px; }
.desk-settings-keyrow .desk-settings-text { flex: 1 1 auto; }
.desk-settings-inline { display: inline-flex; align-items: center; gap: 8px; }
.desk-settings-cards { display: grid; gap: 10px; margin: 6px 0 4px;
    grid-template-columns: repeat(auto-fill, minmax(140px, 1fr)); }
.desk-settings-card { border: 1px solid var(--desk-border); border-radius: 8px;
    padding: 10px 12px; background: var(--desk-panel); }
.desk-settings-card-title { font-size: 11px; color: var(--desk-muted); }
.desk-settings-card-value { font-size: 18px; font-weight: 600; margin-top: 4px; }
.desk-settings-card-value.up { color: var(--desk-up, #f23645); }
.desk-settings-card-value.down { color: var(--desk-down, #089981); }
.desk-settings-chart { border: 1px solid var(--desk-border); border-radius: 8px;
    padding: 8px 6px; background: var(--desk-panel); margin-bottom: 8px; }
.desk-mini-chart-svg { display: block; }
.desk-mini-chart-grid { stroke: var(--desk-border); stroke-width: 1; opacity: .55; }
.desk-mini-chart-zero { stroke: var(--desk-muted); stroke-width: 1;
    stroke-dasharray: 3 3; }
.desk-mini-chart-axis { fill: var(--desk-text); font-size: 12px;
    font-family: inherit; font-weight: 400; }
.desk-mini-chart-empty { color: var(--desk-muted); font-size: 12px;
    padding: 26px 8px; text-align: center; }
.desk-mini-chart-legend { display: flex; flex-wrap: wrap; gap: 10px;
    padding: 6px 8px 2px; }
.desk-mini-chart-chip { display: inline-flex; align-items: center; gap: 5px;
    font-size: 12px; color: var(--desk-text); }
.desk-mini-chart-chip i { width: 8px; height: 8px; border-radius: 50%;
    display: inline-block; }
.desk-settings-table { border: 1px solid var(--desk-border); border-radius: 8px;
    overflow: hidden; }
.desk-settings-table-row { display: grid; gap: 6px; padding: 7px 12px;
    grid-template-columns: 1.3fr .8fr .8fr .8fr 1fr 1fr 1fr; font-size: 12px; }
.desk-settings-table-row.head { background: var(--desk-hover);
    color: var(--desk-muted); font-size: 11px; }
.desk-settings-table-row span.up { color: var(--desk-up, #f23645); }
.desk-settings-table-row span.down { color: var(--desk-down, #089981); }
.desk-settings-row { display: flex; align-items: center; gap: 12px;
    padding: 10px 12px; border: 1px solid var(--desk-border); border-radius: 8px;
    background: var(--desk-panel); margin-bottom: 8px; }
.desk-settings-icon { width: 22px; height: 22px; flex: 0 0 auto;
    display: inline-flex; align-items: center; justify-content: center;
    color: var(--desk-muted); }
.desk-settings-text { flex: 1 1 auto; min-width: 0; }
.desk-settings-name { font-size: 12.5px; }
.desk-settings-desc { color: var(--desk-muted); font-size: 11px;
    margin-top: 2px; }
.desk-settings-skeleton { display: flex; flex-direction: column; gap: 10px;
    padding: 6px 2px; }
.desk-settings-skeleton-bar { height: 14px; border-radius: 6px;
    background: linear-gradient(90deg, var(--desk-hover) 25%,
        var(--desk-border) 50%, var(--desk-hover) 75%);
    background-size: 200% 100%;
    animation: desk-skeleton-shimmer 1.2s linear infinite; }
.desk-settings-skeleton-bar.w1 { width: 42%; height: 18px; }
.desk-settings-skeleton-bar.w2 { width: 78%; }
.desk-settings-skeleton-bar.w3 { width: 60%; }
.desk-settings-skeleton-tip { margin-top: 4px; }
@keyframes desk-skeleton-shimmer {
    from { background-position: 200% 0; }
    to { background-position: -200% 0; }
}
.desk-settings-control { flex: 0 0 auto; display: flex; align-items: center;
    gap: 8px; }
.desk-settings-inline { display: flex; align-items: center; gap: 6px; }
.desk-settings-inline .desk-settings-select,
.desk-settings-inline .desk-settings-input { min-width: 62px; height: 24px; }
.desk-settings-inline .desk-settings-tool-width { min-width: 64px; }
.desk-settings-inline .desk-settings-tool-clear { padding: 0 8px; }
.desk-settings-select, .desk-settings-input {
    height: 26px; min-width: 96px; padding: 0 6px; border-radius: 4px;
    border: 1px solid var(--desk-border); background: var(--desk-bg);
    color: var(--desk-text); font-size: 12px; }
/* 路径输入（编辑器 → minibt 路径）宽一点，禁用时淡一点 ✓ */
.desk-settings-row .desk-settings-input[type="text"] { width: 320px;
    min-width: 220px; }
.desk-settings-input:disabled { opacity: .55; cursor: not-allowed; }
.desk-settings-btn { height: 26px; padding: 0 12px; border-radius: 4px;
    border: 1px solid var(--desk-border); background: var(--desk-hover);
    color: var(--desk-text); font-size: 12px; cursor: pointer; }
.desk-settings-btn.primary { background: var(--desk-accent); color: #fff;
    border-color: var(--desk-accent); }
.desk-settings-para { font-size: 11.5px; line-height: 1.6; color: var(--desk-muted);
    margin: 2px 0 10px; white-space: pre-wrap; }
.desk-settings-para.ok { color: #26a69a; }
.desk-settings-para.err { color: #ef5350; }
.desk-settings-desc.err { color: #ef5350; }
.desk-calendar-cover { display: flex; flex-wrap: wrap; gap: 4px 12px; }
.desk-calendar-cover .err { color: #ef5350; }
.desk-settings-btn:hover { filter: brightness(1.08); }
.desk-settings-switch { position: relative; width: 38px; height: 20px;
    border-radius: 10px; background: var(--desk-border); cursor: pointer;
    transition: background .15s ease; }
.desk-settings-switch.on { background: var(--desk-accent); }
.desk-settings-switch::after { content: ''; position: absolute; top: 2px;
    left: 2px; width: 16px; height: 16px; border-radius: 50%;
    background: #fff; transition: transform .15s ease; }
.desk-settings-switch.on::after { transform: translateX(18px); }
.desk-settings-slider { width: 150px; accent-color: var(--desk-accent); }
.desk-settings-slider-value { min-width: 26px; text-align: right;
.desk-settings-tool-detail { margin: 0 0 8px 30px; padding: 8px 10px;
    border: 1px solid var(--desk-border); border-radius: 5px;
    display: flex; flex-direction: column; gap: 6px; }
.desk-settings-tool-field { display: flex; align-items: center;
    justify-content: space-between; gap: 10px; font-size: 12px; }
.desk-settings-tool-field-input { max-width: 200px; }
.desk-settings-tool-field textarea.desk-settings-tool-field-input {
    min-height: 52px; width: 200px; }
.desk-settings-add-tool-default select { min-width: 170px; }
    font-variant-numeric: tabular-nums; font-size: 12px; }
.desk-settings-colors { display: flex; gap: 4px; }
.desk-settings-chip { width: 18px; height: 18px; border-radius: 50%;
    border: 2px solid transparent; cursor: pointer; }
.desk-settings-chip.on { border-color: var(--desk-text); }
.desk-settings-empty { color: var(--desk-muted); font-size: 12px; }
`;

/** 左侧导航：分组 → 页面 ✓ */
/** AI 设置在本机的兜底缓存（后端没存成功也不丢 ✓） */
const AI_STORE = 'desk.ai.';

function localAi(key: string): string {
    try {
        return window.localStorage.getItem(AI_STORE + key) || '';
    } catch {
        return '';
    }
}

function saveLocalAi(key: string, value: string): void {
    try {
        if (value === '') window.localStorage.removeItem(AI_STORE + key);
        else window.localStorage.setItem(AI_STORE + key, value);
    } catch {
        /* 隐私模式忽略 */
    }
}

const NAV: Array<{ group: string; items: Array<{ key: string; label: string }> }> = [
    { group: '系统设置', items: [
        { key: 'files', label: '本地文件' },
        { key: 'personal', label: '个性化' },
        { key: 'info-sources', label: '资讯数据源' },
        { key: 'alerts', label: '告警通道' },
        { key: 'feeds', label: '行情源' },
        { key: 'worker', label: '指标进程' },
        { key: 'risk', label: '交易风控' },
        { key: 'about', label: '关于' },
    ] },
    { group: '模拟账户', items: [
        { key: 'sim', label: '模拟账户' },
    ] },
    { group: 'AI 助手', items: [
        { key: 'pi-assistant', label: 'PI 助手' },
    ] },
    // ★ 2026-12-19（用户要求）：编辑器独立成组 → 「快捷键」说明页 ✓
    { group: '编辑器', items: [
        { key: 'editor-shortcuts', label: '快捷键' },
    ] },
    { group: '图表设置', items: [
        // ★ 原「图表颜色」合并进「图表配置 → 图表设置」统一管理 ✓
        { key: 'chart-config', label: '图表配置' },
    ] },
];

export class SettingsPage {
    readonly element: HTMLDivElement;
    private readonly body: HTMLDivElement;
    private readonly links = new Map<string, HTMLDivElement>();
    private options: SettingsPageOptions;
    private active = 'personal';
    /** 「模拟账户」的分析数据（曲线 / 统计表 ✓） */
    /** 供懒加载子页通过 `pg.sim` 访问 ✓ */
    sim: SimPayload = {};
    /** 后端刚推数据回来时的重画：不要再请求一次（否则死循环 ✗） */
    private quiet = false;
    /** 有"待重画"（用户正在输入时跳过的重画 ✓） */
    private pendingRepaint = false;
    /** 最近一次提交的键（用来确认后端到底存了没有 ✓） */
    private lastKey = '';
    /** PI 操控 desk 的审计日志显示区（设置页 ✓） */
    private auditBox: HTMLPreElement | null = null;
    /** 资讯数据源状态（`info_status` 补丁 ✓） */
    private infoStatus: Record<string, unknown> = {};
    /** 独立资讯来源列表（`info_sources` / `info_status.sources` ✓） */
    /** 供懒加载子页通过 `pg.infoSources` 访问 ✓ */
    infoSources: Array<Record<string, unknown>> = [];
    /** 告警通道配置 + 历史（`ops` / `ops_notify` 补丁 ✓ v1.3.7-91） */
    private notify: Record<string, any> = {};
    /** 账户净值序列（`ops_equity` 补丁 ✓ v1.3.7-95） */
    /** 供懒加载子页通过 `pg.equity` 访问 ✓ */
    equity: Record<string, any> = {};
    /** A6：指标进程池状态（`worker_status` 补丁 ✓） */
    private worker: Record<string, any> = {};
    /** 交易日历检查 / 刷新结果（`market_calendar` 补丁） ✓ */
    private calendarStatus: Record<string, any> = {};

    constructor(options: SettingsPageOptions) {
        this.options = options;
        this.element = document.createElement('div');
        this.element.className = 'desk-settings';

        const nav = document.createElement('div');
        nav.className = 'desk-settings-nav';
        for (const group of NAV) {
            const title = document.createElement('div');
            title.className = 'desk-settings-group';
            title.textContent = group.group;
            nav.appendChild(title);
            for (const item of group.items) {
                const link = document.createElement('div');
                link.className = 'desk-settings-link';
                link.innerHTML = `<span class="desk-settings-icon">${
                    ICONS[item.key === 'files' ? 'folder'
                        : item.key === 'personal' ? 'theme'
                        : item.key === 'editor-shortcuts' ? 'keyboard'
                        : item.key === 'sim' ? 'money'
                        : item.key === 'alerts' ? 'bell'
                        : item.key === 'pi-assistant' ? 'assistant'
                        : item.key === 'about' ? 'info' : 'chart']}</span>`;
                const text = document.createElement('span');
                text.textContent = item.label;
                link.appendChild(text);
                link.addEventListener('click', () => this.show(item.key));
                // 悬停 / 键盘聚焦时预取对应子页 chunk（只下载不执行）✓
                link.addEventListener('pointerenter', () => {
                    this._prefetchFor(item.key);
                });
                link.addEventListener('focus', () => {
                    this._prefetchFor(item.key);
                });
                nav.appendChild(link);
                this.links.set(item.key, link);
            }
        }
        this.body = document.createElement('div');
        this.body.className = 'desk-settings-body';
        this.element.append(nav, this.body);
        this.show(this.active);
    }

    /** 导航悬停预取：按子页 key 预取对应的懒加载 chunk ✓ */
    private _prefetchFor(key: string): void {
        if (key === 'chart-config' || key === 'chart-colors') {
            prefetchSettingsPanels();
        } else if (key === 'sim') {
            prefetchSettingsSim();
        } else if (key === 'alerts' || key === 'info-sources') {
            prefetchSettingsPages();
        }
    }

    /** 后端推来的资讯数据源状态 / 独立来源列表 ✓ */
    setInfoStatus(payload: Record<string, unknown>): void {
        const next = payload || {};
        if (Array.isArray(next.items)) {
            this.infoSources = next.items as Array<Record<string, unknown>>;
        }
        if (Array.isArray(next.sources)) {
            this.infoSources = next.sources as Array<
                Record<string, unknown>>;
        }
        if (next.type !== 'info_sources' || next.installed !== undefined) {
            this.infoStatus = { ...this.infoStatus, ...next };
        }
        if (this.active !== 'info-sources') return;
        this.quiet = true;
        try {
            this.show('info-sources');
        } finally {
            this.quiet = false;
        }
    }

    /** 告警通道（`ops` 快照里的 notify / `ops_notify` 补丁）✓ */
    setNotify(payload: Record<string, any>): void {
        const notify = (payload && (payload.notify || payload)) || {};
        this.notify = { ...this.notify, ...notify };
        if (payload && Array.isArray(payload.alert_rules)
                && payload.alert_rules.length) {
            this.notify.alert_rules = payload.alert_rules;
        }
        if (payload && payload.alert_settings
                && typeof payload.alert_settings === 'object') {
            this.notify.alert_settings = payload.alert_settings;
        }
        if (this.active !== 'alerts') return;
        this.quiet = true;
        try {
            this.show('alerts');
        } finally {
            this.quiet = false;
        }
    }

    /** A6：指标进程池健康状态（`worker_status` 补丁）✓ */
    setWorkerStatus(payload: Record<string, any>): void {
        this.worker = payload || {};
        if (this.active !== 'worker') return;
        this.quiet = true;
        try {
            this.show('worker');
        } finally {
            this.quiet = false;
        }
    }

    /** 交易日历检查 / 在线刷新结果（`market_calendar` 补丁） ✓ */
    setCalendarStatus(payload: Record<string, any>): void {
        this.calendarStatus = payload || {};
        if (this.active !== 'files') return;
        this.quiet = true;
        try {
            this.show('files');
        } finally {
            this.quiet = false;
        }
    }

    /** 净值曲线数据（`ops_equity` 补丁）✓ */
    setEquity(payload: Record<string, any>): void {
        this.equity = payload || {};
        if (this.active !== 'alerts') return;
        this.quiet = true;
        try {
            this.show('alerts');
        } finally {
            this.quiet = false;
        }
    }

    /** 后端推来的审计日志 → 填进设置页 ✓ */
    setAudit(rows: Array<Record<string, unknown>>): void {
        if (!this.auditBox) return;
        if (!rows.length) {
            this.auditBox.textContent = settingsT('（还没有调用记录）');
            return;
        }
        this.auditBox.textContent = rows.map((row) => {
            const args = row.args ? JSON.stringify(row.args) : '';
            const result = String(row.result || '')
                .replace(/\s+/g, ' ').slice(0, 80);
            return `${String(row.at || '')}  ${String(row.tool || '')}`
                + `  ${args.slice(0, 60)}` + '\n' + `    → ${result}`;
        }).join('\n');
    }

    /** 后端推来的设置（主题 / 缩放等）→ 重画 ✓ */
    /** 「应用主题」下拉（主题变化时就地同步值，不用重画整页 ✓） */
    private themeSelect: HTMLSelectElement | null = null;

    /**
     * 主题变了 → 只把下拉的值改过来（**不重画**）✓
     *
     * ★ 用户 2026-12-08：浅色 → 深色 → 再切回浅色就"没反应"。
     *   原因：`setValues()` / `repaint()` 在 **`<select>` 有焦点时直接 return**
     *   （为了不打断输入）→ 下拉永远显示旧值；而 `<select>` 显示的值和要选的
     *   一样时浏览器**不触发 change** → 之后再怎么选都"没反应" ✗
     */
    syncTheme(theme: string): void {
        const value = normalizeThemeSetting(theme);
        this.options = {
            ...this.options,
            values: { ...(this.options.values || {}),
                      app_theme: value, theme: value },
        };
        if (this.themeSelect && this.themeSelect.value !== value) {
            this.themeSelect.value = value;
        }
    }

    setValues(values: SettingsValues): void {
        this.options = { ...this.options, values };
        // ★ 用户正在输入 → **不要重画**（以前整页重建会把刚敲的字冲掉，
        //   若后端没存成功就表现为"写完不显示" ✗ 用户 2026-11-08 实测）
        const active = document.activeElement as HTMLElement | null;
        if (active && this.element.contains(active)
            && ['INPUT', 'TEXTAREA', 'SELECT'].includes(active.tagName)) {
            this.pendingRepaint = true;
            return;
        }
        this.pendingRepaint = false;
        this.show(this.active);
    }

    /** 记下最近提交的设置键（后端回推时对比，确认真的存了 ✓） */
    rememberSetting(key: string): void {
        this.lastKey = key;
    }

    /** 最近提交的键（测试 / 调试用 ✓） */
    get lastSettingKey(): string {
        return this.lastKey;
    }

    /** 重新画当前分区（设置页切回来 / 定时器用 ✓） */
    repaint(): void {
        if (!this.pendingRepaint) return;
        const active = document.activeElement as HTMLElement | null;
        if (active && this.element.contains(active)
            && ['INPUT', 'TEXTAREA', 'SELECT'].includes(active.tagName)) {
            return;
        }
        this.pendingRepaint = false;
        this.show(this.active);
    }

    /**
     * 界面语言切换：丢弃焦点触发的延迟重绘，立即按当前语言重画（Phase 0 ✓）
     *
     * 切换语言的下拉框正处于焦点时，`setValues()` 会把重绘记成 `pendingRepaint`
     * 并直接 return → t() 生成的文案（如「界面语言」）停留在旧语言；
     * 这里强制重画一次；`quiet` 避免重画「指标进程」时重复发 worker_status 命令。
     */
    refreshForLanguage(): void {
        this.pendingRepaint = false;
        const quiet = this.quiet;
        this.quiet = true;
        try {
            this.show(this.active);
        } finally {
            this.quiet = quiet;
        }
    }

    /** 后端 `sim_analysis` 补丁 → 刷新「模拟账户」分析 ✓ */
    setSim(payload: SimPayload): void {
        this.sim = payload || {};
        if (this.active !== 'sim') return;
        this.quiet = true;
        try {
            this.show('sim');
        } finally {
            this.quiet = false;
        }
    }

    setTheme(theme: SettingsTheme): void {
        this.options = { ...this.options, theme };
        this.show(this.active);
    }

    get current(): string {
        return this.active;
    }

    show(key: string): void {
        this.active = key;
        for (const [name, link] of this.links) {
            link.classList.toggle('on', name === key);
        }
        this._ensureStyle();
        this.body.textContent = '';
        if (key === 'worker' && !this.quiet) {
            this.options.onCommand('worker_status', {});
        }
        switch (key) {
            case 'files': this._renderFiles(); break;
            case 'about': this._renderAbout(); break;
            case 'chart-config': this._renderChartConfig(); break;
            case 'chart-colors': this._renderChartColors(); break;
            case 'sim': this._renderSim(); break;
            case 'info-sources': this._renderInfoSources(); break;
            case 'feeds': this._renderFeeds(); break;
            case 'worker': this._renderWorker(); break;
            case 'risk': this._renderRisk(); break;
            case 'alerts': this._renderAlerts(); break;
            case 'pi-assistant': this._renderPiAssistant(); break;
            case 'editor-shortcuts': this._renderEditorShortcuts(); break;
            default: this._renderPersonal(); break;
        }
    }

    // ------------------------------------------------------------ PI 助手
    /** 设置 → PI 助手：记录上限 / 渲染刷新 / 工具显示 / 输入框 / 字号 ✓ */
    private _renderPiAssistant(): void {
        const v = this.options.values || {};
        this._title('PI 助手');
        this._section('聊天记录与内存');
        this._row('pi_max_ui_messages', '界面最多显示消息数',
            '只影响 PI 页面显示多少条消息（默认 600）；超过后裁剪到最近的'
            + '「界面裁剪后保留消息数」。**不影响发送给大模型的上下文**'
            + '（上下文由模型 token 窗口和压缩/裁剪决定）',
            this._select(
                [{ value: '100', label: '100' },
                 { value: '200', label: '200' },
                 { value: '400', label: '400' },
                 { value: '600', label: '600（默认）' },
                 { value: '1000', label: '1000' },
                 { value: '2000', label: '2000' },
                 { value: '5000', label: '5000' }],
                String(v.pi_max_ui_messages ?? 600),
                (value) => this.options.onSetting(
                    'pi_max_ui_messages', Number(value) || 600)));
        this._row('pi_prune_ui_messages', '界面裁剪后保留消息数',
            '界面消息超过上限时只渲染最近多少条（默认 400，必须小于'
            + '「界面最多显示消息数」）；只影响页面 DOM / 内存，'
            + '不影响大模型上下文',
            this._select(
                [{ value: '50', label: '50' },
                 { value: '100', label: '100' },
                 { value: '200', label: '200' },
                 { value: '400', label: '400（默认）' },
                 { value: '600', label: '600' },
                 { value: '1000', label: '1000' },
                 { value: '2000', label: '2000' }],
                String(v.pi_prune_ui_messages ?? 400),
                (value) => this.options.onSetting(
                    'pi_prune_ui_messages', Number(value) || 400)));
        this._section('渲染与性能');
        this._row('pi_stream_paint_ms', '流式刷新间隔',
            '越大越省 CPU / 内存、流式刷新越慢；默认 80ms',
            this._select(
                [{ value: '50', label: '50 ms（最流畅）' },
                 { value: '80', label: '80 ms（默认）' },
                 { value: '120', label: '120 ms' },
                 { value: '200', label: '200 ms' },
                 { value: '300', label: '300 ms（省资源）' },
                 { value: '500', label: '500 ms（最省）' }],
                String(v.pi_stream_paint_ms ?? 80),
                (value) => this.options.onSetting(
                    'pi_stream_paint_ms', Number(value) || 80)));
        this._row('pi_thinking_max_chars', '思考内容最多显示字符',
            '单轮「思考」折叠卡最多显示多少字（默认 20,000）；'
            + '超大推理内容只在提示里截断显示，避免界面卡顿',
            this._select(
                [{ value: '5000', label: '5,000' },
                 { value: '10000', label: '10,000' },
                 { value: '20000', label: '20,000（默认）' },
                 { value: '50000', label: '50,000' },
                 { value: '100000', label: '100,000' }],
                String(v.pi_thinking_max_chars ?? 20000),
                (value) => this.options.onSetting(
                    'pi_thinking_max_chars', Number(value) || 20000)));
        this._row('pi_tool_args_max_chars', '工具参数最多显示字符',
            'write_file 等工具参数可能包含整份文件；超过上限会截断显示 / '
            + '传给前端（默认 12,000）',
            this._select(
                [{ value: '2000', label: '2,000' },
                 { value: '4000', label: '4,000' },
                 { value: '8000', label: '8,000' },
                 { value: '12000', label: '12,000（默认）' },
                 { value: '20000', label: '20,000' },
                 { value: '40000', label: '40,000' }],
                String(v.pi_tool_args_max_chars ?? 12000),
                (value) => this.options.onSetting(
                    'pi_tool_args_max_chars', Number(value) || 12000)));
        this._row('pi_tool_result_max_chars', '工具结果最多显示字符',
            '单个工具结果最多显示 + 推送给前端的字符数（默认 200,000）；'
            + '调小可减少超长输出占用内存',
            this._select(
                [{ value: '20000', label: '20,000' },
                 { value: '50000', label: '50,000' },
                 { value: '100000', label: '100,000' },
                 { value: '200000', label: '200,000（默认）' },
                 { value: '500000', label: '500,000' }],
                String(v.pi_tool_result_max_chars ?? 200000),
                (value) => this.options.onSetting(
                    'pi_tool_result_max_chars', Number(value) || 200000)));
        this._section('智能体修改');
        this._row('pi_preapply_diff', '修改前先预览（Cline 式）',
            '默认关闭。开启后，PI 写入文件前先生成差异预览，可逐块接受 / '
            + '拒绝，点「应用修改」才会真正写盘并记录检查点',
            this._switch(v.pi_preapply_diff === true,
                (checked) => this.options.onSetting(
                    'pi_preapply_diff', checked)));
        this._section('对话样式与输入');
        this._row('pi_input_history_limit', '输入历史条数（每会话）',
            '输入框 ↑↓ 翻历史问题时，每个会话本地保存最近多少条问题'
            + '（默认 10；范围 1~100）；超过只保留最新记录',
            this._select(
                [{ value: '3', label: '3' },
                 { value: '5', label: '5' },
                 { value: '10', label: '10（默认）' },
                 { value: '20', label: '20' },
                 { value: '30', label: '30' },
                 { value: '50', label: '50' },
                 { value: '100', label: '100' }],
                String(v.pi_input_history_limit ?? 10),
                (value) => this.options.onSetting(
                    'pi_input_history_limit', Number(value) || 10)));
        this._row('pi_input_max_height', '输入框最大高度',
            '拖动输入框 / 自动增高时的上限（px，默认 600；范围 160~1200）',
            this._select(
                [{ value: '240', label: '240 px' },
                 { value: '320', label: '320 px' },
                 { value: '400', label: '400 px' },
                 { value: '480', label: '480 px' },
                 { value: '600', label: '600 px（默认）' },
                 { value: '800', label: '800 px' },
                 { value: '1000', label: '1000 px' }],
                String(v.pi_input_max_height ?? 600),
                (value) => this.options.onSetting(
                    'pi_input_max_height', Number(value) || 600)));
        this._row('pi_chat_font_size', '对话 / 输入框字号',
            'PI 助手对话正文与输入框字号（px，默认 12.5）',
            this._select(
                [{ value: '11', label: '11' },
                 { value: '12', label: '12' },
                 { value: '12.5', label: '12.5（默认）' },
                 { value: '13', label: '13' },
                 { value: '14', label: '14' },
                 { value: '16', label: '16' }],
                String(v.pi_chat_font_size ?? 12.5),
                (value) => this.options.onSetting(
                    'pi_chat_font_size', Number(value) || 12.5)));
        this._row('pi_image_compress', '压缩图片（图表截图）',
            '开启（默认）：图片超过下方阈值时先压缩再发送；'
            + '关闭：所有图片都直接内联发送（不压缩）',
            this._switch(v.pi_image_compress !== false,
                (checked) => this.options.onSetting(
                    'pi_image_compress', checked)));
        this._row('pi_image_compress_size', '图片压缩大小',
            '开启「压缩图片」时，图片文件超过这个大小才压缩（默认 1MB）',
            this._select(
                [{ value: String(256 * 1024), label: '256 KB' },
                 { value: String(512 * 1024), label: '512 KB' },
                 { value: String(1024 * 1024), label: '1 MB（默认）' },
                 { value: String(2 * 1024 * 1024), label: '2 MB' },
                 { value: String(3 * 1024 * 1024), label: '3 MB' },
                 { value: String(5 * 1024 * 1024), label: '5 MB' },
                 { value: String(10 * 1024 * 1024), label: '10 MB' },
                 { value: String(20 * 1024 * 1024), label: '20 MB' }],
                String(v.pi_image_compress_size ?? 1024 * 1024),
                (value) => this.options.onSetting(
                    'pi_image_compress_size',
                    Number(value) || 1024 * 1024)));
        const reset = document.createElement('div');
        reset.className = 'desk-settings-buttons';
        reset.append(this._button('恢复 PI 助手默认', () => {
            const defaults = PI_ASSISTANT_DEFAULTS as unknown as
                Record<string, unknown>;
            const map: Record<string, unknown> = {
                pi_max_ui_messages: defaults.maxUiMessages,
                pi_prune_ui_messages: defaults.pruneUiMessages,
                pi_stream_paint_ms: defaults.streamPaintMs,
                pi_input_max_height: defaults.inputMaxHeight,
                pi_chat_font_size: defaults.fontSize,
                pi_tool_args_max_chars: defaults.toolArgsMaxChars,
                pi_tool_result_max_chars: defaults.toolResultMaxChars,
                pi_thinking_max_chars: defaults.thinkingMaxChars,
                pi_input_history_limit: defaults.historyLimit,
                pi_image_compress: defaults.imageCompress,
                pi_image_compress_size: defaults.imageCompressSize,
            };
            for (const key of PI_ASSISTANT_SETTING_KEYS) {
                this.options.onSetting(key, map[key]);
            }
            this.options.onSetting('pi_preapply_diff', false);
            this.show('pi-assistant');
        }));
        this._row('pi_defaults', '恢复默认',
            '把上面 PI 助手的记录上限 / 刷新间隔 / 字号 / 工具显示恢复默认',
            reset);
    }

    // ------------------------------------------------------------ 行情源
    private _renderFeeds(): void {
        const v = this.options.values || {};
        this._title('行情源');
        this._section('期货通道');
        this._row('feed_priority', '行情优先级',
            '同一段期货代码只用一个源；CTP 只接行情，下单仍走天勤 ✓',
            this._select(
                [{ value: 'futures,ctp', label: '天勤优先（默认）' },
                 { value: 'ctp,futures', label: 'CTP 优先' }],
                String(v.feed_priority_futures || 'futures,ctp'),
                (value) => this.options.onSetting(
                    'feed_priority_futures', value)));
        this._row('feeds_help', '连接入口',
            '新建 ▾ → 登录期货（天勤）/ 连接期货柜台（CTP）/ 加密行情',
            this._button('打开「新建」菜单', () => {
                if (this.options.onNewMenu) this.options.onNewMenu();
                else this.options.onCommand('settings_close', {});
            }));
    }

    // ------------------------------------------------------------ 指标进程
    private _renderWorker(): void {
        const w = this.worker || {};
        const workers = (w.workers || {}) as Record<string, Record<string, any>>;
        const mode = String(w.mode || 'process');
        const overall = String(w.overall || 'starting');
        const overallZh = overall === 'ok' ? '正常'
            : overall === 'down' ? '异常'
            : overall === 'restarting' ? '重启中' : '启动中';
        const label = settingsT(overallZh);
        this._title('指标进程');
        this._section('进程池状态');
        this._row('worker_mode', '计算模式',
            mode === 'thread'
                ? '当前在主进程线程内计算（MINIBT_DESK_INPROCESS 已开启）'
                : '指标 / 策略重计算放到独立子进程，不阻塞界面',
            this._span(settingsT(mode === 'thread' ? '进程内线程' : '子进程')
                + ' · ' + label));
        const names = Object.keys(workers);
        if (!names.length) {
            this._row('worker_empty', 'worker', '还没有启动任何指标进程',
                this._button('刷新', () => {
                    this.options.onCommand('worker_status', {});
                }));
        }
        for (const name of names) {
            const row = workers[name] || {};
            const status = String(row.status || (row.alive ? 'ok' : 'down'));
            const statusZh = status === 'ok' ? '运行中'
                : status === 'starting' ? '启动中'
                : status === 'restarting' ? '重启中' : '已停止';
            const statusText = settingsT(statusZh);
            const bits = [`${settingsT('状态：')}${statusText}`,
                getAppLanguage() === 'en'
                    ? `PID: ${row.pid || '--'}`
                    : `PID：${row.pid || '--'}`,
                `${settingsT('待处理：')}${row.pending || 0}`,
                `${settingsT('重启次数：')}${row.restarts || 0}`];
            if (row.reason) {
                bits.push(`${settingsT('原因：')}${settingsT(String(row.reason))}`);
            }
            this._row(`worker_${name}`, name,
                bits.join(' · '),
                this._button(settingsT('重启 {name}', { name }), () => {
                    this.options.onCommand('worker_restart', { name });
                }, true));
        }
        this._row('worker_refresh', '刷新状态',
            '重新查询子进程 pid / 存活 / 待处理请求数',
            this._button('刷新', () => {
                this.options.onCommand('worker_status', {});
            }));
    }

    private _span(text: string): HTMLSpanElement {
        const el = document.createElement('span');
        el.textContent = text;
        return el;
    }

    // ------------------------------------------------------------ 交易风控
    private _renderRisk(): void {
        const v = this.options.values || {};
        this._title('交易风控');
        this._section('总开关');
        this._row('info', '启用风控',
            '关闭后所有限额 / 熔断都不生效（模拟盘可以不启用）',
            this._select(
                [{ value: 'on', label: '启用' }, { value: 'off', label: '关闭' }],
                v.risk_enabled === true ? 'on' : 'off',
                (value) => this.options.onSetting('risk_enabled', value === 'on')));
        this._section('下单限额（0 = 不限制）');
        this._riskNumber('单笔手数上限', '单笔超过这个手数直接拒单',
            'risk_max_order_volume', v.risk_max_order_volume);
        this._riskNumber('价格笼子（%）', '委托价偏离最新价超过这个比例拒单',
            'risk_price_band_pct', v.risk_price_band_pct);
        this._riskNumber('每分钟下单上限', '防止程序化刷单 / 失控循环',
            'risk_max_orders_per_min', v.risk_max_orders_per_min);
        this._section('熔断');
        this._riskNumber('连续拒单熔断次数', '连续被拒这么多次后暂停所有下单',
            'risk_max_rejects', v.risk_max_rejects);
        this._riskNumber('当日亏损熔断（元）', '浮亏 + 平仓亏损超过这个金额后暂停',
            'risk_max_daily_loss', v.risk_max_daily_loss);
        this._row('info', '解除熔断', '处理完问题后点这里恢复下单',
            this._button('解除熔断', () => {
                this.options.onCommand('risk_reset', {});
            }, true));
    }

    private _riskNumber(label: string, desc: string, key: string,
                        value: unknown): void {
        const input = this._input(
            value === undefined || value === null ? '0' : String(value), '0');
        input.type = 'number';
        input.min = '0';
        input.step = '1';
        input.addEventListener('change', () => {
            const number = Number(input.value);
            this.options.onSetting(key, Number.isFinite(number)
                ? Math.max(0, number) : 0);
        });
        this._row('info', label, desc, input);
    }

    /** 导入交易日历本地覆盖 JSON（先预览条数 / 年份 / 与内置 diff）✓ */
    private _importCalendarOverrideText(text: string, market: string,
            section: 'holidays' | 'half_days' = 'holidays'): void {
        const preview = parseCalendarOverridePreview(text, market, section);
        if (preview.reason === 'parse') {
            this.options.onToast?.('warning',
                settingsT('交易日历 JSON 解析失败'));
            return;
        }
        if (preview.reason === 'empty') {
            this.options.onToast?.('warning',
                settingsT('交易日历 JSON 里没有可用日期'));
            return;
        }
        this._showCalendarOverridePreview(preview);
    }

    /** 覆盖导入预览：冲突（已内置）日期红色删除线，确认后才发送导入 ✓ */
    private _showCalendarOverridePreview(
            preview: CalendarOverridePreview): void {
        const marketLabels: Record<string, string> = {
            CN: 'A股', HK: '港股', US: '美股',
        };
        const marketLabel = settingsT(
            marketLabels[preview.market] || preview.market);
        const sectionLabel = settingsT(
            preview.section === 'half_days' ? '半日市' : '节假日');
        const overlay = document.createElement('div');
        overlay.className = 'desk-modal-overlay';
        overlay.style.cssText = 'position:fixed;inset:0;z-index:13000;'
            + 'background:rgba(0,0,0,.45);display:flex;'
            + 'align-items:center;justify-content:center;';
        const box = document.createElement('div');
        box.className = 'desk-calendar-preview';
        box.style.cssText = 'min-width:340px;max-width:520px;padding:14px;'
            + 'border-radius:10px;background:var(--desk-panel,#161a20);'
            + 'color:var(--desk-text,#d8d9db);'
            + 'border:1px solid var(--desk-border,#262c36);'
            + 'font-size:12.5px;';
        const title = document.createElement('div');
        title.textContent = `${settingsT('导入交易日历覆盖')}`
            + ` · ${marketLabel}`;
        title.style.cssText = 'font-weight:600;margin-bottom:8px;';
        box.appendChild(title);
        const meta = document.createElement('div');
        meta.className = 'desk-calendar-preview-meta';
        meta.style.cssText = 'display:flex;flex-direction:column;gap:3px;'
            + 'margin-bottom:8px;font-size:12px;';
        const lines = [
            `${settingsT('类型')}：${sectionLabel}`,
            `${settingsT('条数')}：${preview.days.length} ${settingsT('天')}`
                + (preview.years.length
                    ? ` · ${settingsT('年份')}：${preview.years.join(' / ')}`
                    : ''),
            ...(preview.from
                ? [`${settingsT('范围')}：${preview.from} ~ ${preview.to}`] : []),
            `${settingsT('内置 diff')}：${settingsT('新增')} `
                + `${preview.newDays.length} / ${settingsT('覆盖')} `
                + `${preview.conflicts.length} / ${settingsT('内置保留')} `
                + `${preview.keptBuiltin.length}`,
            ...(preview.conflicts.length
                ? [`${settingsT('与内置重合')}：${preview.conflicts.length} `
                    + settingsT('天（导入后会覆盖内置同一日期）')] : []),
            ...(preview.newDays.length
                ? [`${settingsT('新增日期')}：`
                    + preview.newDays.slice(0, 20).join('、')
                    + (preview.newDays.length > 20
                        ? ` … ${settingsT('其余')} `
                            + `${preview.newDays.length - 20} `
                            + settingsT('天')
                        : '')]
                : []),
            ...(preview.bad.length
                ? [`${settingsT('格式错误')}：`
                    + preview.bad.slice(0, 5).join('、')] : []),
        ];
        for (const line of lines) {
            const row = document.createElement('div');
            row.textContent = line;
            meta.appendChild(row);
        }
        box.appendChild(meta);
        const chips = document.createElement('div');
        chips.className = 'desk-calendar-preview-chips';
        chips.style.cssText = 'display:flex;flex-wrap:wrap;gap:4px;'
            + 'margin-bottom:10px;max-height:120px;overflow:auto;';
        const conflicts = new Set(preview.conflicts);
        for (const day of preview.days.slice(0, 60)) {
            const chip = document.createElement('span');
            chip.textContent = day;
            const conflict = conflicts.has(day);
            chip.className = conflict
                ? 'desk-calendar-conflict' : 'desk-calendar-chip';
            chip.title = conflict
                ? settingsT('与内置节假日 / 半日市重合')
                : settingsT('新增日期');
            chip.style.cssText = 'font-size:11px;padding:1px 5px;'
                + 'border-radius:4px;border:1px solid var(--desk-border);'
                + (conflict
                    ? 'color:#ef5350;text-decoration:line-through;'
                    : '');
            chips.appendChild(chip);
        }
        if (preview.days.length > 60) {
            const more = document.createElement('span');
            more.textContent = `… ${settingsT('其余')} `
                + `${preview.days.length - 60} ${settingsT('天')}`;
            more.style.cssText = 'font-size:11px;opacity:.75;';
            chips.appendChild(more);
        }
        box.appendChild(chips);
        const actions = document.createElement('div');
        actions.style.cssText = 'display:flex;justify-content:flex-end;'
            + 'gap:8px;';
        const cancel = this._button(settingsT('取消'), () => {
            overlay.remove();
        });
        const ok = this._button(settingsT('确认导入'), () => {
            if (!preview.ok) {
                this.options.onToast?.('warning',
                    settingsT('日期格式有误，请修正后再导入'));
                return;
            }
            overlay.remove();
            this.options.onCommand('quote_heatmap', {
                action: 'calendar_override_import',
                market: preview.market,
                section: preview.section,
                days: preview.days,
            });
        }, true);
        ok.disabled = !preview.ok;
        ok.style.opacity = preview.ok ? '' : '.5';
        actions.append(cancel, ok);
        box.appendChild(actions);
        overlay.appendChild(box);
        overlay.addEventListener('click', (event) => {
            if (event.target === overlay) overlay.remove();
        });
        document.body.appendChild(overlay);
    }

    // ------------------------------------------------------------ 本地文件
    private _renderFiles(): void {
        this._title('本地文件');
        this._section('数据目录');
        this._row('folder', 'minibt 本地数据',
            'K 线缓存、模拟盘账本、布局 / 指标设置都保存在这里',
            this._button('打开文件夹', () => {
                this.options.onCommand('open_data_dir', {});
            }, true));
        this._section('交易日历 / 节假日');
        const calendarBox = document.createElement('div');
        calendarBox.className = 'desk-settings-buttons';
        calendarBox.append(
            this._button('检查配置', () => {
                this.options.onCommand('quote_heatmap', {
                    action: 'calendar_check',
                });
            }),
            this._button('在线刷新', () => {
                this.options.onCommand('quote_heatmap', {
                    action: 'calendar_refresh',
                });
            }),
            this._button('刷新覆盖信息', () => {
                this.options.onCommand('quote_heatmap', {
                    action: 'calendar_override_view',
                });
            }, true));
        this._row('folder', '交易日历配置',
            '节假日 / 半日市来自 market_holidays.json；可检查配置或在线刷新 A 股交易日历',
            calendarBox);
        const calStatus = this.calendarStatus;
        const calMessage = String(calStatus.message || '')
            || (calStatus.status && typeof calStatus.status === 'object'
                ? `版本 ${String((calStatus.status as Record<string, unknown>).version || '')}`
                    + ` · 更新于 ${String((calStatus.status as Record<string, unknown>).updated || '')}`
                : '');
        if (calMessage) {
            const info = document.createElement('div');
            info.className = 'desk-settings-desc'
                + (calStatus.ok === false ? ' err' : ' ok');
            info.textContent = calMessage;
            this.body.appendChild(info);
        }
        const calData = (calStatus.status && typeof calStatus.status === 'object')
            ? calStatus.status as Record<string, any> : calStatus;
        const yearsMap = (calData.years && typeof calData.years === 'object')
            ? calData.years as Record<string, unknown> : null;
        if (yearsMap) {
            const cover = document.createElement('div');
            cover.className = 'desk-settings-desc desk-calendar-cover';
            for (const [market, label] of [
                ['CN', 'A股'], ['HK', '港股'], ['US', '美股'],
            ] as Array<[string, string]>) {
                const list = Array.isArray(yearsMap[market])
                    ? (yearsMap[market] as unknown[]).map(String) : [];
                const okYear = list.some((year) => Number(year) >= 2027);
                const span = document.createElement('span');
                span.className = okYear ? '' : 'err';
                span.textContent = `${label}：${list.length
                    ? list.join(' / ') : '无数据'}`
                    + (okYear ? '' : '（缺 2027+）');
                cover.appendChild(span);
            }
            this.body.appendChild(cover);
        }
        const override = (calData.override
            && typeof calData.override === 'object')
            ? calData.override as Record<string, any> : null;
        const overrideMarkets: Array<[string, string]> = [
            ['CN', 'A股'], ['HK', '港股'], ['US', '美股'],
        ];
        if (override && (calData.updated || override.updated
                || override.exists || override.path)) {
            const note = document.createElement('div');
            note.className = 'desk-settings-desc desk-calendar-override';
            const holidayCounts = (override.holidays
                && typeof override.holidays === 'object')
                ? override.holidays as Record<string, unknown> : {};
            const halfCounts = (override.half_days
                && typeof override.half_days === 'object')
                ? override.half_days as Record<string, unknown> : {};
            const countsText = overrideMarkets.map(([market, label]) =>
                `${settingsT(label)} ${settingsT('节假日')} `
                + `${Number(holidayCounts[market] || 0)} / `
                + `${settingsT('半日市')} `
                + `${Number(halfCounts[market] || 0)}`).join(' · ');
            note.textContent = `${settingsT('本地覆盖：')}${String(
                override.path || '~/.minibt/market_calendar_overrides.json')}`
                + (override.exists ? settingsT('（已存在）')
                    : settingsT('（暂无）'))
                + (override.updated || calData.updated
                    ? `${settingsT(' · 更新于 ')}${String(
                        override.updated || calData.updated)}` : '')
                + (override.source
                    ? `${settingsT(' · 来源 ')}${String(override.source)}` : '')
                + ` · ${countsText}`;
            this.body.appendChild(note);
        } else {
            const note = document.createElement('div');
            note.className = 'desk-settings-desc desk-calendar-override';
            note.textContent = settingsT(
                '本地覆盖：~/.minibt/market_calendar_overrides.json（暂无）');
            this.body.appendChild(note);
        }
        const priority = document.createElement('div');
        priority.className = 'desk-settings-desc';
        priority.textContent = settingsT(
            '优先级：内置 market_holidays.json → 本地覆盖'
            + '（~/.minibt/market_calendar_overrides.json）→ 数据源节假日设置');
        this.body.appendChild(priority);
        const overrideBox = document.createElement('div');
        overrideBox.className = 'desk-settings-buttons';
        const overrideMarket = document.createElement('select');
        overrideMarket.className = 'desk-settings-select desk-calendar-market';
        for (const [code, label] of overrideMarkets) {
            const option = document.createElement('option');
            option.value = code;
            option.textContent = settingsT(label);
            overrideMarket.appendChild(option);
        }
        const overrideSection = document.createElement('select');
        overrideSection.className =
            'desk-settings-select desk-calendar-section';
        for (const [code, label] of [
            ['holidays', '节假日'], ['half_days', '半日市'],
        ] as Array<[string, string]>) {
            const option = document.createElement('option');
            option.value = code;
            option.textContent = settingsT(label);
            overrideSection.appendChild(option);
        }
        const importInput = document.createElement('input');
        importInput.type = 'file';
        importInput.accept = '.json,application/json';
        importInput.className = 'desk-calendar-import';
        importInput.style.display = 'none';
        importInput.addEventListener('change', () => {
            const file = importInput.files && importInput.files[0];
            if (!file) return;
            const reader = new FileReader();
            reader.onload = () => {
                importInput.value = '';
                this._importCalendarOverrideText(
                    String(reader.result || ''),
                    overrideMarket.value,
                    overrideSection.value === 'half_days'
                        ? 'half_days' : 'holidays');
            };
            reader.onerror = () => {
                importInput.value = '';
                this.options.onToast?.('error', settingsT('读取交易日历文件失败'));
            };
            reader.readAsText(file);
        });
        overrideBox.append(
            overrideMarket,
            overrideSection,
            this._button('清除所选市场覆盖', () => {
                const market = overrideMarket.value || 'CN';
                this.options.onCommand('quote_heatmap', {
                    action: 'calendar_override_clear',
                    market,
                });
            }, true),
            this._button('导入覆盖 JSON…', () => {
                importInput.click();
            }),
            this._button('恢复全部内置', () => {
                this.options.onCommand('quote_heatmap', {
                    action: 'calendar_override_clear',
                    market: 'ALL',
                });
            }),
            importInput);
        this._row('folder', settingsT('本地覆盖管理'),
            settingsT('清除所选市场的本地覆盖，或导入 JSON（日期数组或按市场映射）'),
            overrideBox);
        this._section('行情录制');
        this._row('recording', '录制当前行情',
            '把报价快照写成 CSV（可直接进本地图表 / 数据平台回放）',
            this._button('开始录制', () => {
                this.options.onCommand('record_start', { name: 'live' });
            }, true));
        this._row('recording-stop', '停止录制',
            '停止后文件保存在本地数据目录（live_*.csv）',
            this._button('停止录制', () => {
                this.options.onCommand('record_stop', {});
            }));
        this._section('导出');
        this._row('feedback', '导出历史',
            '最近导出的 CSV（也可以在看盘窗口的「导出历史」里打开）',
            this._button('查看最近导出', (button) => {
                // ★ 以前只发 `exports` 命令，列表没人显示 → 按钮像"没反应" ✗
                //   现在交给 app 弹菜单（每个文件可「打开」/「打开文件夹」✓）
                if (this.options.onExports) {
                    this.options.onExports(button);
                } else {
                    this.options.onCommand('exports', {});
                }
            }));
    }

    // ------------------------------------------------------------ 编辑器
    /**
     * 设置 → 编辑器 → 快捷键 ✓ 2026-12-19（用户要求）
     *
     * 只列**真的绑上了**的键位（`editor-shortcuts.ts` 那张总表 ✓）：
     *   - 自定义键位（Ctrl+S / Ctrl+K Ctrl+0 / Ctrl+K Ctrl+J / Ctrl+\ 分屏 …）
     *   - CodeMirror 默认键位（多光标 / 搜索 / 折叠 / 缩进 …）
     */
    private _renderEditorShortcuts(): void {
        this._title('快捷键');
        const intro = document.createElement('div');
        intro.className = 'desk-settings-desc';
        intro.textContent = settingsT(
            `编辑器里能用的 {count} 组键位` + (isMacPlatform()
                ? '（macOS 键位：Cmd / Option；F 键可配合 Fn 使用）'
                : '（Windows / Linux 键位；macOS 上 Ctrl 换成 Cmd）'),
            { count: editorShortcutCount() });
        this.body.appendChild(intro);
        for (const group of editorShortcutsForPlatform(isMacPlatform(), getAppLanguage())) {
            this._section(group.title);
            for (const row of group.rows) {
                this._keyRow(row.keys, row.label);
            }
        }
        this._section('说明');
        const note = document.createElement('div');
        note.className = 'desk-settings-desc';
        note.textContent = settingsT(
            '快捷键在编辑器里直接按就行；编辑器外的键位'
            + '（切合约 / 切页面）见「关于 → 快捷键」。');
        this.body.appendChild(note);
    }

    /** 一行键位：左边键帽（`Ctrl+K` `Ctrl+0`），右边说明 ✓ */
    private _keyRow(keys: string, label: string): void {
        const row = document.createElement('div');
        row.className = 'desk-settings-keyrow';
        const caps = document.createElement('div');
        caps.className = 'desk-settings-keys';
        for (const token of shortcutKeyCaps(keys)) {
            if (token === '/') {
                const sep = document.createElement('span');
                sep.className = 'desk-settings-kbd-sep';
                sep.textContent = settingsT('或');
                caps.appendChild(sep);
                continue;
            }
            const cap = document.createElement('span');
            cap.className = 'desk-settings-kbd';
            cap.textContent = token;
            caps.appendChild(cap);
        }
        const text = document.createElement('div');
        text.className = 'desk-settings-text';
        const name = document.createElement('div');
        name.className = 'desk-settings-name';
        name.textContent = label;
        text.appendChild(name);
        row.append(caps, text);
        this.body.appendChild(row);
    }

    // ------------------------------------------------------------ 个性化
    private _renderPersonal(): void {
        const v = this.options.values || {};
        this._title('个性化');
        this._section('外观');
        const themeEn = getAppLanguage() === 'en';
        this.themeSelect = this._select(
            THEME_OPTIONS.map((item) => ({
                value: item.id,
                label: themeEn
                    ? `${item.labelEn} (${item.hintEn})`
                    : `${item.label}（${item.hint}）`,
            })),
            normalizeThemeSetting(v.app_theme || v.theme || this.options.theme),
            (value) => this.options.onSetting('app_theme', value));
        this._row('app_lang', t('app.language'),
            t('app.language.desc'),
            this._select(
                [{ value: 'zh', label: t('app.language.zh') },
                 { value: 'en', label: t('app.language.en') }],
                String(v.app_lang || 'zh') === 'en' ? 'en' : 'zh',
                (value) => this.options.onSetting('app_lang', value)));
        this._row('theme', '应用主题',
            '选择应用主题：石墨深色（新安装默认）/ 经典深色 / 浅色 / Nord / '
            + 'Solarized 暖色 / 跟随系统', this.themeSelect);
        this._row('palette', '强调色',
            '按钮 / 选中态 / 图表强调色（可选预设色或自定义颜色，即时生效）',
            this._accentControl(String(v.theme_accent || '')));
        const accentOpacity = Number(
            v.theme_accent_opacity === undefined
            || v.theme_accent_opacity === null
            || v.theme_accent_opacity === ''
                ? 50 : v.theme_accent_opacity);
        this._row('palette', '强调色背景透明度',
            '只影响图标按钮的背景色（如画线工具箱）；文字和边框仍为 100% 不透明'
            + '（默认 50%）',
            this._slider(0, 100,
                Number.isFinite(accentOpacity) ? accentOpacity : 50,
                (value) => this.options.onSetting(
                    'theme_accent_opacity', value), '%'));

        // ★ 覆盖（用户 2026-12-26，照 TalyxTerminal 的做法）：对比度 + 自定义底色
        //   —— 预设仍是 5 套，这两个是**叠加**在上面的覆盖（默认 50 / 空 = 不覆盖）✓
        const rawContrast: unknown = v.theme_contrast;
        const contrast = Number(
            rawContrast === undefined || rawContrast === null
            || rawContrast === '' ? 50 : rawContrast);
        this._row('theme', '对比度',
            '0 = 最柔和，50 = 默认，100 = 最锐利'
            + '（文字 / 线条的对比度自动保底，任意底色都看得清）',
            this._slider(0, 100, Number.isFinite(contrast) ? contrast : 50,
                (value) => this.options.onSetting('theme_contrast', value), ''));
        this._row('theme', '自定义底色',
            '任意底色都能用（浅色底自动切浅色主模式）；「恢复默认」一键还原',
            this._bgControl(String(v.theme_bg || '')));
        this._row('theme', '恢复默认外观',
            '清掉自定义配色 / 底色 / 对比度，回到上面选中的内置主题',
            this._themeResetButton());
        // ★ 我的主题（命名预设）：存当前配色 / 套用 / 删除 ✓
        const presets = Array.isArray(v.theme_presets)
            ? (v.theme_presets as Array<Record<string, unknown>>) : [];
        this._row('theme', '我的主题',
            '把当前配色存成一个名字，随时切回来；也可以改名 / 导出 / 导入 JSON',
            this._themePresetsControl(presets, v));
        // ★ 界面缩放是**整个桌面端**的设置（不是编辑器专属）→ 2026-11-05
        //   用户要求从「编辑器」搬到「外观」，默认 **100%** ✓
        this._row('zoom', '界面缩放', '调整整个 minibt desk 的小部件和字体大小',
            this._select(
                ZOOMS.map((item) => ({ value: String(item.value),
                    label: item.label })),
                String(v.ui_zoom === undefined || v.ui_zoom === null
                    ? 1 : Number(v.ui_zoom)),
                (value) => this.options.onSetting('ui_zoom',
                    Number(value) || 0)));
        // ★ 运行日志输出位置（P92）：终端 / 程序内 ✓
        this._section('运行日志');
        this._row('log_terminal', '终端输出',
            '把运行日志打印到启动 minibt desk 的终端（界面卡住也能复制 ✓）',
            this._switch(v.log_terminal !== false, (checked) =>
                this.options.onSetting('log_terminal', checked)));
        this._row('log_ui', '程序内输出',
            '同时写进「运行日志」页和看盘窗口底部面板',
            this._switch(v.log_ui !== false, (checked) =>
                this.options.onSetting('log_ui', checked)));
        // ★ G1：新手引导 —— 重新显示首次进入的 3 步任务卡 ✓
        this._section('新手引导');
        this._row('onboarding', '首次进入 3 步任务卡',
            '重新显示「打开示例数据 → 运行示例回测 → 试用 PI 助手 / 导出报告」任务卡',
            this._button('重新显示任务卡', () => {
                const state = resetOnboardingState();
                this.options.onSetting('onboarding', state);
                this.options.onToast?.('success',
                    settingsT('已重新显示新手引导任务卡'));
            }));
        // ★ 编辑器：保存时自动格式化（P127）
        this._section('指标与自选');
        this._row('indicator_filter', '指标选择器默认分组',
            '每次打开指标选择器时默认停在哪个分组',
            this._select(
                [{ value: 'all', label: '全部指标' },
                 { value: 'overlay', label: '主图叠加' },
                 { value: 'sub', label: '副图' }],
                String(v.indicator_overlay_filter || 'all'),
                (value) => this.options.onSetting(
                    'indicator_overlay_filter', value)));
        this._row('ticker_only', '播放条只显示有报价的合约',
            '底部播放条隐藏暂无报价的合约',
            this._switch(v.ticker_only_quoted === true,
                (checked) => this.options.onSetting(
                    'ticker_only_quoted', checked)));
        this._row('chart_compress_gaps', '去掉 K 线的休市空档',
            '把午休 / 夜盘 / 周末的空白压掉，K 线连成一串（关掉 = 按真实时间轴画）',
            this._switch(v.chart_compress_gaps !== false,
                (checked) => this.options.onSetting(
                    'chart_compress_gaps', checked)));
        this._row('watch_default', '自选默认分组',
            '打开首页时默认选中的自选分组',
            this._select(
                [{ value: 'recent', label: '最近打开' },
                 { value: 'all', label: '全部自选' },
                 { value: 'favorites', label: '收藏' }],
                String(v.watch_default_group || 'recent'),
                (value) => this.options.onSetting(
                    'watch_default_group', value)));

        this._section(t('editor.settings.title'));
        this._row('editor_format_on_save', t('editor.settings.formatOnSave'),
            'Ctrl+S 保存前先用 ruff / black 格式化（可 Ctrl+Z 撤销 ✓）',
            this._switch(!!v.editor_format_on_save, (checked) =>
                this.options.onSetting('editor_format_on_save', checked)));
        this._row('editor_keymap', t('editor.settings.keymap'),
            'Default 保留当前键位；VS Code 风格额外补齐 Ctrl+G / Ctrl+H / '
            + 'Ctrl+Shift+L / F8；Vim 为可选懒加载（i 插入 / Esc Normal / '
            + ':w 保存 / / 搜索）。切换后立即生效，重开 desk 也保留 ✓',
            this._select(
                KEYMAP_PRESETS.map((item) => ({
                    value: item.value, label: item.label,
                })),
                String(v.editor_keymap || 'default') === 'vscode'
                    ? 'vscode' : 'default',
                (value) => this.options.onSetting('editor_keymap', value)));
        this._row('editor_word_wrap', t('editor.settings.wordWrap'),
            '长行在编辑器宽度内折行',
            this._switch(v.editor_word_wrap !== false, (checked) =>
                this.options.onSetting('editor_word_wrap', checked)));
        this._row('editor_line_numbers', t('editor.settings.lineNumbers'),
            '编辑器左侧显示行号（断点栏始终保留）',
            this._switch(v.editor_line_numbers !== false, (checked) =>
                this.options.onSetting('editor_line_numbers', checked)));
        this._row('editor_highlight_line', t('editor.settings.highlightLine'),
            '光标所在行使用浅色背景',
            this._switch(v.editor_highlight_line !== false, (checked) =>
                this.options.onSetting('editor_highlight_line', checked)));
        this._row('editor_auto_close_brackets', t('editor.settings.autoClose'),
            '输入 ( [ { " \' 时自动补全另一半',
            this._switch(v.editor_auto_close_brackets !== false, (checked) =>
                this.options.onSetting('editor_auto_close_brackets', checked)));
        this._row('editor_tab_size', t('editor.settings.tabSize'),
            'Tab / 自动缩进使用几个空格（默认 4）',
            this._select(
                [{ value: '2', label: '2 空格' },
                 { value: '4', label: '4 空格（默认）' },
                 { value: '8', label: '8 空格' }],
                String(Number(v.editor_tab_size) || 4),
                (value) => this.options.onSetting('editor_tab_size',
                    Number(value) || 4)));
        this._row('editor_minimap', t('editor.settings.minimap'),
            '在编辑器右侧显示代码缩略图（可点击 / 拖动快速定位）',
            this._switch(v.editor_minimap === true, (checked) =>
                this.options.onSetting('editor_minimap', checked)));
        this._row('editor_font_size', '编辑器字号',
            '编辑器代码字号基准（px），会按「界面缩放」等比放大 ✓',
            this._select(
                [{ value: '11', label: '11' }, { value: '12', label: '12' },
                 { value: '12.5', label: '12.5（默认）' },
                 { value: '13', label: '13' }, { value: '14', label: '14' },
                 { value: '16', label: '16' }, { value: '18', label: '18' }],
                String(v.editor_font_size || '12.5'),
                (value) => this.options.onSetting('editor_font_size',
                                                  Number(value) || 12.5)));
        // ★ 终端（v1.3.7-2）：编辑器底部的 shell；AI 对话也在终端里启动 ✓
        this._section('终端（编辑器）');
        this._row('terminal_shell', 'Shell 命令',
            '留空 = 系统默认（Windows 用 cmd.exe；Linux/macOS 用 $SHELL）',
            this._textInput(String(v.terminal_shell || ''),
                (value) => this.options.onSetting('terminal_shell', value),
                'cmd.exe /Q /K'));
        this._row('terminal_ai_command', 'AI CLI 命令',
            '在终端里手动输入的命令（例如 pi / claude / codex / '
            + 'ollama run qwen2.5-coder）；留空 = pi',
            this._textInput(String(v.terminal_ai_command || ''),
                (value) => this.options.onSetting('terminal_ai_command', value),
                'pi'));
        // ★ PI 操控 desk（v1.3.7-26）：总开关 + 下单开关 + 审计日志 ✓
        this._section('PI 操控 desk');
        this._row('ai_desk_allow', '允许 PI 操控 desk',
            '打开后，对话里可以让 PI 切合约 / 加指标 / 布局 / 跑回测；'
            + '关掉则只能看（只读工具仍然可用）',
            this._switch(v.ai_desk_allow !== false, (checked) =>
                this.options.onCommand('ai_desk_save', { allow: checked })));
        this._row('ai_desk_order', '允许下单 / 策略实盘',
            '**默认关闭**：打开后 PI 才能在用户二次确认后真实下单、'
            + '启动策略实盘（只允许限价单）',
            this._switch(v.ai_desk_order === true, (checked) =>
                this.options.onCommand('ai_desk_save', { order: checked })));
        // ★ v1.3.7-79：定时任务总开关（急停用；关掉后一个都不跑 ✓）
        this._section('定时任务');
        this._row('scheduler_enabled', '启用定时任务',
            '总开关：关掉后运维页里所有定时任务都不会跑（单个任务也能在'
            + '运维页停用）。任务可以调 MCP 工具、也可以定时发给 AI',
            this._switch(v.scheduler_enabled !== false, (checked) =>
                this.options.onSetting('scheduler_enabled', checked)));
        // ★ 悬浮球背景色（用户 2026-11-08：可自选 + 持久化 + 恢复默认 ✓）
        const colorBox = document.createElement('div');
        colorBox.className = 'desk-settings-buttons';
        const picker = document.createElement('input');
        picker.type = 'color';
        picker.className = 'desk-settings-color';
        picker.value = /^#[0-9a-fA-F]{6}$/.test(String(v.pi_float_color || ''))
            ? String(v.pi_float_color) : '#1f8f8f';
        picker.title = 'PI 悬浮球背景色';
        picker.addEventListener('input', () => {
            this.options.onSetting('pi_float_color', picker.value);
        });
        colorBox.append(picker, this._button('默认颜色', () => {
            this.options.onSetting('pi_float_color', '');
            this.show(this.active);
        }));
        this._row('pi_float_color', '悬浮球背景色',
            '设置后 PI 悬浮小球（右下角 π）用这个颜色；'
            + '点「默认颜色」恢复主题配色',
            colorBox);
        this._row('pi_cleanup', '清理重复会话',
            '同一句话反复发送会各建一个会话（老版本的副作用）→ '
            + '这里删掉「空会话」和「内容完全重复」的（每组保留最新一条）',
            this._button('清理…', () => {
                void uiConfirm(settingsT(
                    '清理空会话 / 重复会话？（每组保留最新一条）'
                ), { danger: true }).then((ok) => {
                    if (ok) this.options.onCommand('pi_cleanup', {});
                });
            }));
        this._row('ai_mcp_bridge', 'MCP 本机桥',
            '在 127.0.0.1 开一个只读本机的端口（带 token）：外部程序 / MCP '
            + '客户端可以操控**这个** desk 窗口（默认开）',
            this._switch(v.ai_mcp_bridge !== false, (checked) =>
                this.options.onSetting('ai_mcp_bridge', checked)));
        this._row('ai_mcp_tools', '接入外部 MCP 工具',
            '把「mcp.json」里其它 server 的工具挂进 PI 对话（名字形如 '
            + 'mcp__server__tool；改完 1 分钟内生效）',
            this._switch(v.ai_mcp_tools !== false, (checked) =>
                this.options.onSetting('ai_mcp_tools', checked)));
        const auditButtons = document.createElement('div');
        auditButtons.className = 'desk-settings-buttons';
        auditButtons.append(
            this._button('查看最近 200 条', () => {
                this.options.onCommand('ai_audit', { limit: 200 });
            }),
            this._button('清空', () => {
                void uiConfirm(settingsT('清空审计日志？（不可撤销）'),
                    { danger: true }).then((ok) => {
                    if (ok) this.options.onCommand('ai_audit_clear', {});
                });
            }));
        this._row('ai_audit', '审计日志',
            '每次 PI 调用 desk 工具都会记一条（密码 / key 已脱敏）',
            auditButtons);
        this.auditBox = document.createElement('pre');
        this.auditBox.className = 'desk-settings-audit';
        this.auditBox.textContent = settingsT('（点上面的「查看最近 200 条」）');
        this._row('ai_audit_list', '最近调用',
            '新的在前；只删日志文件里的记录，不影响其它数据',
            this.auditBox);
        // ★ 手动指定 minibt 路径（默认**不启用**）：编辑器（jedi）找不到
        //   minibt 时，用它来给悬停 / 补全找注释 ✓
        this._row('tdx_root', '通达信数据目录',
            '填通达信安装根目录（含 vipdoc，例如 E:/new_tdx）。设置后本地图表的'
            + '商品搜索会自动列出「通达信日线 / 5 分钟 / 1 分钟」，'
            + '代码分页加载、选中才读文件；留空 = 不启用',
            this._pathInput(String(v.tdx_root || ''), true,
                (value) => this.options.onCommand('local_tdx_root',
                                                  { path: value })));
        this._row('editor_minibt_path_enabled', '手动指定 minibt 路径',
            '默认自动识别（已安装 / 打开的仓库）。识别不到注释时打开它，'
            + '用下面填的路径追踪',
            this._switch(!!v.editor_minibt_path_enabled, (checked) =>
                this.options.onSetting('editor_minibt_path_enabled', checked)));
        this._row('editor_minibt_path', 'minibt 路径',
            '仓库根（…/owen）或包目录（…/owen/minibt）都行；'
            + '回车保存，留空 = 不指定',
            this._pathInput(String(v.editor_minibt_path || ''),
                !!v.editor_minibt_path_enabled,
                (value) => this.options.onSetting('editor_minibt_path', value)));
    }

    // ------------------------------------------------------------ 关于
    // ------------------------------------------------------------ 资讯数据源
    // ------------------------------------------------------------ 告警通道
    private _input(value: string, placeholder: string,
                   type = 'text'): HTMLInputElement {
        const input = document.createElement('input');
        input.className = 'desk-settings-input';
        input.type = type;
        input.value = value;
        input.placeholder = placeholder;
        input.style.width = '220px';
        return input;
    }

    /** 后端报了真实版本（`boot` 补丁）→ 更新「关于」里的版本号 ✓ */
    setVersion(version: string): void {
        this.options = { ...this.options, version };
        if (this.active === 'about') this.show('about');
    }

    private _renderAbout(): void {
        const version = String(this.options.version || '').trim();
        this._title('关于');
        this._row('help', '帮助', '发现新功能并了解 minibt desk 的使用技巧',
            this._button('打开帮助页面', () => {
                this.options.onCommand('open_url', {
                    url: 'https://www.minibt.cn' });
            }));
        this._row('feedback', '提供反馈', '通过提供反馈帮助我们改进 minibt',
            this._button('提供反馈', () => {
                this.options.onCommand('open_url', {
                    url: 'https://github.com/MiniBtMaster/minibt/issues' });
            }));
        this._row('info', '关于',
            version ? `minibt desk · 当前版本 ${version}` : 'minibt desk',
            this._button('检查更新', () => {
                this.options.onCommand('open_url', {
                    url: 'https://pypi.org/project/minibt/' });
            }));
        this._row('info', '诊断包',
            '版本 / 数据质量 / 行情源状态与断线事件 / 配置（脱敏）/ 性能摘要 / 最近日志 / 崩溃记录 → zip',
            this._button('导出诊断包', () => {
                this.options.onCommand('diagnostics_export', {});
            }));
        try {
            const host = window as unknown as {
                __deskPrefetchStats?: () => {
                    hit_rate?: number; hits?: number; misses?: number;
                    requests?: number;
                };
            };
            const stats = host.__deskPrefetchStats?.();
            if (stats) {
                const rate = Math.round(Number(stats.hit_rate || 0) * 100);
                this._row('info', settingsT('懒加载预取命中率'),
                    `${rate}%（${settingsT('命中')} ${Number(stats.hits || 0)}`
                    + ` / ${settingsT('未命中')} ${Number(stats.misses || 0)}`
                    + ` / ${settingsT('预取请求')} ${Number(stats.requests || 0)}）`,
                    null);
            }
            // ★ 最近失败记录（chunk 加载 / 工作区恢复）：与预取命中率并列展示 ✓
            const failures = clientFailures();
            const recent = failures.slice(0, 3); // clientFailures 默认最新在前 ✓
            const text = recent.length
                ? `${failures.length} · ` + recent.map((row) =>
                    `${String(row?.name || row?.kind || '')}`
                    + `: ${String(row?.error || '').slice(0, 80)}`)
                    .join(' ; ')
                : settingsT('暂无失败记录');
            const actions = document.createElement('div');
            actions.className = 'desk-settings-failure-actions';
            actions.style.cssText = 'display:flex;gap:6px;flex-wrap:wrap;';
            const viewAll = this._button(settingsT('查看全部'), () => {
                this._showFailureDetails(clientFailures());
            });
            const exportFailures = this._button(settingsT('导出失败记录'), () => {
                const stamp = new Date().toISOString()
                    .replace(/[:.]/g, '-').slice(0, 19);
                downloadText(`desk-client-failures-${stamp}.json`,
                    JSON.stringify(clientFailures(), null, 2));
            });
            actions.append(viewAll, exportFailures);
            this._row('info', settingsT('最近失败记录'), text, actions);
        } catch { /* ignore */ }
    }

    /** 「查看全部」：弹层展示完整客户端失败记录（按时间倒序）✓ */
    private _showFailureDetails(failures: ClientFailure[]): void {
        try {
            const overlay = document.createElement('div');
            overlay.className = 'desk-failure-modal';
            overlay.style.cssText = 'position:fixed;inset:0;z-index:14100;'
                + 'background:rgba(0,0,0,.45);display:flex;'
                + 'align-items:center;justify-content:center;';
            const box = document.createElement('div');
            box.style.cssText = 'background:var(--desk-panel,#1e242e);'
                + 'color:var(--desk-text,#e5e7eb);border:1px solid '
                + 'var(--desk-border,#333);border-radius:10px;padding:14px 16px;'
                + 'width:min(760px,92vw);max-height:80vh;overflow:auto;'
                + 'font-size:12px;display:flex;flex-direction:column;gap:10px;';
            const title = document.createElement('div');
            title.style.fontWeight = '600';
            title.textContent = `${settingsT('客户端失败记录')} `
                + `(${failures.length})`;
            const list = document.createElement('pre');
            list.className = 'desk-failure-list';
            list.style.cssText = 'margin:0;white-space:pre-wrap;'
                + 'word-break:break-word;font-family:ui-monospace,Consolas,'
                + 'monospace;font-size:11px;line-height:1.5;';
            list.textContent = failures.length
                ? failures.map((row) => {
                    const when = row.at
                        ? new Date(row.at).toLocaleString() : '';
                    return `[${when}] [${row.kind}] ${row.name}\n`
                        + `${row.error || ''}`;
                }).join('\n\n')
                : settingsT('暂无失败记录');
            const close = this._button(settingsT('关闭弹窗'), () => {
                overlay.remove();
            });
            box.append(title, list, close);
            overlay.appendChild(box);
            overlay.addEventListener('click', (event) => {
                if (event.target === overlay) overlay.remove();
            });
            document.body.appendChild(overlay);
        } catch { /* ignore */ }
    }

    // ------------------------------------------------------------ 中低频子页懒加载
    private _pageRenderers: {
        sim?: (page: any) => void;
        alerts?: (page: any) => void;
        infoSources?: (page: any) => void;
    } = {};
    private readonly _pageBundleLoading = { value: false };

    private _renderInfoSources(): void {
        this._renderLazyPage('info-sources', 'infoSources');
    }

    private _renderAlerts(): void {
        this._renderLazyPage('alerts', 'alerts');
    }

    private _renderSim(): void {
        this._renderLazyPage('sim', 'sim');
    }

    /** 懒加载子页首次打开时的骨架屏（避免空白闪烁）✓ */
    private _lazySkeleton(text: string): void {
        const wrap = document.createElement('div');
        wrap.className = 'desk-settings-skeleton';
        wrap.innerHTML =
            '<div class="desk-settings-skeleton-bar w1"></div>'
            + '<div class="desk-settings-skeleton-bar w2"></div>'
            + '<div class="desk-settings-skeleton-bar w3"></div>';
        const tip = document.createElement('div');
        tip.className = 'desk-settings-desc desk-settings-skeleton-tip';
        tip.textContent = text;
        wrap.appendChild(tip);
        this.body.appendChild(wrap);
    }

    private _renderLazyPage(
            section: 'sim' | 'alerts' | 'info-sources',
            key: 'sim' | 'alerts' | 'infoSources'): void {
        const render = this._pageRenderers[key];
        if (render) {
            render(this);
            return;
        }
        this._lazySkeleton(settingsT('正在加载设置子页…'));
        const pending = this._pageBundleLoading as {
            value: boolean; keys: Set<string>;
        };
        if (!pending.keys) pending.keys = new Set<string>();
        if (pending.keys.has(key)) return;
        pending.keys.add(key);
        pending.value = true;
        const loader = key === 'sim'
            ? loadSettingsSimBundle().then((bundle) => {
                this._pageRenderers.sim = bundle.renderSim;
            })
            : loadSettingsPagesBundle().then((bundle) => {
                this._pageRenderers.alerts = bundle.renderAlerts;
                this._pageRenderers.infoSources = bundle.renderInfoSources;
            });
        void loader.then(() => {
            pending.keys.delete(key);
            pending.value = pending.keys.size > 0;
            if (this.active === section) {
                this.quiet = true;
                try {
                    this.show(section);
                } finally {
                    this.quiet = false;
                }
            }
        }).catch(() => {
            pending.keys.delete(key);
            pending.value = pending.keys.size > 0;
            this.body.textContent = '';
            const err = document.createElement('div');
            err.className = 'desk-settings-desc err';
            err.textContent = settingsT('设置子页模块加载失败，请重试');
            this.body.appendChild(err);
        });
    }

    // ------------------------------------------------------------ 图表配置
    // ---- 图表配置 / 图表颜色：首次打开该子页时才加载 chunk ✓
    private _chartRenderers: {
        chartConfig?: (page: any) => void;
        chartColors?: (page: any) => void;
    } = {};
    private readonly _chartPanelLoading = { value: false };

    private _renderChartConfig(): void {
        if (this._chartRenderers.chartConfig) {
            this._chartRenderers.chartConfig(this);
            return;
        }
        this._renderChartPanelLoading('chart-config');
    }

    private _renderChartColors(): void {
        if (this._chartRenderers.chartColors) {
            this._chartRenderers.chartColors(this);
            return;
        }
        this._renderChartPanelLoading('chart-colors');
    }

    private _renderChartPanelLoading(
            section: 'chart-config' | 'chart-colors'): void {
        this._lazySkeleton(settingsT('正在加载图表配置…'));
        if (this._chartPanelLoading.value) return;
        this._chartPanelLoading.value = true;
        void loadSettingsPanelsBundle().then((bundle) => {
            this._chartPanelLoading.value = false;
            this._chartRenderers.chartConfig = bundle.renderChartConfig;
            this._chartRenderers.chartColors = bundle.renderChartColors;
            if (this.active === section) {
                this.quiet = true;
                try {
                    this.show(section);
                } finally {
                    this.quiet = false;
                }
            }
        }).catch(() => {
            this._chartPanelLoading.value = false;
            this.body.textContent = '';
            const err = document.createElement('div');
            err.className = 'desk-settings-desc err';
            err.textContent = settingsT('图表配置模块加载失败，请重试');
            this.body.appendChild(err);
        });
    }
    private _title(text: string): void {
        const title = document.createElement('h2');
        title.className = 'desk-settings-title';
        title.textContent = text;
        this.body.appendChild(title);
    }

    private _section(text: string): void {
        const section = document.createElement('div');
        section.className = 'desk-settings-section';
        section.textContent = text;
        this.body.appendChild(section);
    }

    /** 主题色：预设色 + 「自定义颜色…」→ 系统调色板 ✓ */
    /** 自定义底色：跟随主题 / 自定义颜色… + 系统调色板 ✓ */
    private _bgControl(value: string): HTMLDivElement {
        const box = document.createElement('div');
        box.className = 'desk-settings-control';
        const custom = document.createElement('input');
        custom.type = 'color';
        custom.className = 'desk-settings-input desk-settings-color';
        custom.title = '自定义底色';
        custom.value = /^#[0-9a-fA-F]{6}$/.test(value) ? value : '#12141a';
        custom.style.display = value ? '' : 'none';
        const select = this._select(
            [{ value: 'default', label: '跟随主题' },
             { value: 'custom', label: '自定义颜色…' }],
            value ? 'custom' : 'default',
            (picked) => {
                if (picked === 'custom') {
                    custom.style.display = '';
                    custom.click();        // 打开系统调色板（input 时再应用）✓
                    this.options.onSetting('theme_bg', custom.value);
                } else {
                    custom.style.display = 'none';
                    this.options.onSetting('theme_bg', '');
                }
            });
        custom.addEventListener('input', () =>
            this.options.onSetting('theme_bg', custom.value));
        custom.addEventListener('change', () =>
            this.options.onSetting('theme_bg', custom.value));
        box.append(select, custom, this._hexInput(value,
            (next) => this.options.onSetting('theme_bg', next)));
        return box;
    }

    /** 恢复默认外观（强调色 / 底色 / 对比度一起清掉）✓ */
    /** 「我的主题」：名字输入 + 保存当前配色 + 已保存列表 + 删除 ✓ */
    private _themePresetsControl(presets: Array<Record<string, unknown>>,
                                 values: SettingsValues): HTMLDivElement {
        const box = document.createElement('div');
        box.className = 'desk-settings-control';
        const nameInput = document.createElement('input');
        nameInput.type = 'text';
        nameInput.className = 'desk-settings-input';
        nameInput.placeholder = '主题名称';
        nameInput.maxLength = 24;
        nameInput.style.width = '120px';
        const names = presets.map((item) => String(item.name || ''))
            .filter(Boolean);
        const save = this._button('保存当前配色', () => {
            const typed = String(nameInput.value || '').trim();
            const name = typed || `我的主题 ${names.length + 1}`;
            const next = presets.filter(
                (item) => String(item.name || '') !== name);
            next.push({
                name,
                theme: String(values.app_theme || values.theme || ''),
                background: String(values.theme_bg || ''),
                accent: String(values.theme_accent || ''),
                contrast: Number(values.theme_contrast ?? 50),
            });
            nameInput.value = '';
            this.options.onSetting('theme_presets', next);
        });
        const select = this._select(
            [{ value: '', label: names.length ? '套用我的主题…' : '（还没有保存的主题）' },
             ...names.map((name) => ({ value: name, label: name }))],
            '',
            (picked) => {
                const entry = presets.find(
                    (item) => String(item.name || '') === picked);
                if (!entry) return;
                // 套用：主题 + 三个旋钮一起切（每个都会即时生效）✓
                this.options.onSetting('app_theme',
                    String(entry.theme || 'graphite'));
                this.options.onSetting('theme_bg',
                    String(entry.background || ''));
                this.options.onSetting('theme_accent',
                    String(entry.accent || ''));
                this.options.onSetting('theme_contrast',
                    Number(entry.contrast ?? 50));
            });
        const drop = this._button('删除', () => {
            const picked = select.value;
            if (!picked) return;
            this.options.onSetting('theme_presets', presets.filter(
                (item) => String(item.name || '') !== picked));
        });
        // ★ 2026-12-26：改名 / 导出 / 导入（后两个走后端命令，写/读 JSON 文件）✓
        const rename = this._button('改名', () => {
            const picked = select.value;
            const next = String(nameInput.value || '').trim();
            if (!picked || !next) return;
            this.options.onCommand('theme_preset',
                { action: 'rename', name: picked, to: next });
            nameInput.value = '';
        });
        const exportBtn = this._button('导出', () =>
            this.options.onCommand('theme_preset', { action: 'export' }));
        const importBtn = this._button('导入', () =>
            this.options.onCommand('theme_preset', { action: 'import' }));
        exportBtn.title = '导出到 ~/.minibt/ai/theme_presets.json';
        importBtn.title = '从 ~/.minibt/ai/theme_presets.json 导入';
        box.append(nameInput, save, select, drop, rename, exportBtn, importBtn);
        return box;
    }

    private _themeResetButton(): HTMLButtonElement {
        const button = document.createElement('button');
        button.className = 'desk-settings-btn';
        button.textContent = '恢复默认';
        button.addEventListener('click', () => {
            this.options.onSetting('theme_accent', '');
            this.options.onSetting('theme_bg', '');
            this.options.onSetting('theme_contrast', 50);
        });
        return button;
    }

    /** 「直接贴 hex」输入框（`#RRGGBB`；非法输入忽略，空 = 不覆盖）✓ */
    private _hexInput(current: string,
                      apply: (value: string) => void): HTMLInputElement {
        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'desk-settings-input desk-settings-hex';
        input.placeholder = '#RRGGBB';
        input.maxLength = 7;
        input.style.width = '92px';
        input.title = 'hex';
        input.value = /^#[0-9a-fA-F]{6}$/.test(current)
            ? current.toUpperCase() : '';
        input.addEventListener('change', () => {
            const raw = String(input.value || '').trim();
            if (!raw) {
                apply('');
                return;
            }
            let text = raw.startsWith('#') ? raw : `#${raw}`;
            if (/^#[0-9a-fA-F]{3}$/.test(text)) {
                text = `#${text[1]}${text[1]}${text[2]}${text[2]}`
                    + `${text[3]}${text[3]}`;
            }
            if (!/^#[0-9a-fA-F]{6}$/.test(text)) {
                input.value = '';       // 非法 → 忽略（不写脏数据 ✓）
                return;
            }
            input.value = text.toUpperCase();
            apply(text.toUpperCase());
        });
        return input;
    }

    private _accentControl(value: string): HTMLDivElement {
        const box = document.createElement('div');
        box.className = 'desk-settings-control';
        const presetValues = new Set(ACCENTS.map((item) => item.value));
        const isCustom = !!value && !presetValues.has(value);
        const custom = document.createElement('input');
        custom.type = 'color';
        custom.className = 'desk-settings-input desk-settings-color';
        custom.title = '自定义主题色';
        custom.value = value && value.startsWith('#') ? value : '#2962ff';
        custom.style.display = isCustom ? '' : 'none';
        const items = ACCENTS.map((item) => ({
            value: item.value || 'default', label: item.label,
        }));
        items.push({ value: 'custom', label: '自定义颜色…' });
        const select = this._select(
            items, isCustom ? 'custom' : (value || 'default'),
            (picked) => {
                if (picked === 'custom') {
                    custom.style.display = '';
                    custom.click();       // 打开系统调色板（input 时再应用）
                } else {
                    custom.style.display = 'none';
                    this.options.onSetting(
                        'theme_accent', picked === 'default' ? '' : picked);
                }
            });
        custom.addEventListener('input', () =>
            this.options.onSetting('theme_accent', custom.value));
        custom.addEventListener('change', () =>
            this.options.onSetting('theme_accent', custom.value));
        box.append(select, custom, this._hexInput(value,
            (next) => this.options.onSetting('theme_accent', next)));
        return box;
    }

    private _row(icon: string, name: string, desc: string,
                 control: HTMLElement | null): void {
        const row = document.createElement('div');
        row.className = 'desk-settings-row';
        const box = document.createElement('span');
        box.className = 'desk-settings-icon';
        box.innerHTML = ICONS[icon] || ICONS.info;
        const text = document.createElement('div');
        text.className = 'desk-settings-text';
        const title = document.createElement('div');
        title.className = 'desk-settings-name';
        title.textContent = name;
        const detail = document.createElement('div');
        detail.className = 'desk-settings-desc';
        detail.textContent = desc;
        text.append(title, detail);
        row.append(box, text);
        if (control) {
            const right = document.createElement('div');
            right.className = 'desk-settings-control';
            right.appendChild(control);
            row.appendChild(right);
        }
        this.body.appendChild(row);
    }

    private _button(label: string, run: (button: HTMLButtonElement) => void,
                    primary = false): HTMLButtonElement {
        const button = document.createElement('button');
        button.className = 'desk-settings-btn' + (primary ? ' primary' : '');
        button.textContent = label;
        // ★ 把按钮递给回调：弹出菜单要拿它定位（`showMenuBelow` ✓）
        button.addEventListener('click', () => run(button));
        return button;
    }

    private _select(items: Array<{ value: string; label: string }>,
                    value: string,
                    onPick: (value: string) => void): HTMLSelectElement {
        const select = document.createElement('select');
        select.className = 'desk-settings-select';
        for (const item of items) {
            const option = document.createElement('option');
            option.value = item.value;
            option.textContent = item.label;
            if (item.value === value) option.selected = true;
            select.appendChild(option);
        }
        select.addEventListener('change', () => onPick(select.value));
        return select;
    }

    /** 路径输入框（回车 / 失焦保存；回车后闪一下「已保存 ✓」） */
    private _pathInput(value: string, enabled: boolean,
                       onCommit: (value: string) => void): HTMLInputElement {
        const input = document.createElement('input');
        input.type = 'text';
        input.className = 'desk-settings-input';
        input.value = value;
        input.placeholder = '例如 C:\\Users\\you\\Desktop\\owen';
        input.spellcheck = false;
        input.disabled = !enabled;
        input.title = enabled
            ? '填 minibt 所在的目录（仓库根或包目录），回车保存'
            : '先在上一行开启「手动指定 minibt 路径」';
        const commit = (): void => {
            if (input.disabled) return;
            const next = input.value.trim();
            if (next === value.trim()) return;
            value = next;
            onCommit(next);
        };
        input.addEventListener('change', commit);
        input.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                commit();
                (event.target as HTMLInputElement).blur();
            }
        });
        return input;
    }

    /** 通用文本输入（AI 地址 / 模型 / 密钥都用它；回车保存 ✓） */
    private _textInput(value: string, onCommit: (value: string) => void,
                       placeholder = '', password = false,
                       storeKey = ''): HTMLInputElement {
        const input = document.createElement('input');
        input.type = password ? 'password' : 'text';
        input.className = 'desk-settings-input';
        // ★ 后端没值 → 用本机缓存（用户填过就不该"消失" ✓）
        input.value = value || (storeKey ? localAi(storeKey) : '');
        input.placeholder = placeholder;
        input.spellcheck = false;
        if (storeKey) {
            // 每一次输入都落本机：哪怕后端不认这个键也不会丢 ✓
            input.addEventListener('input', () => {
                saveLocalAi(storeKey, input.value);
            });
        }
        const commit = (): void => {
            const next = input.value.trim();
            if (next === value.trim()) return;
            value = next;
            // ★ 记住原文：后端若没保存成功，重画时**不要把用户的字冲掉** ✓
            input.dataset.dirty = '1';
            onCommit(next);
        };
        input.addEventListener('change', commit);
        input.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                commit();
                (event.target as HTMLInputElement).blur();
            }
        });
        return input;
    }

    private _switch(checked: boolean,
                    onToggle: (checked: boolean) => void): HTMLDivElement {
        const box = document.createElement('div');
        box.className = 'desk-settings-switch' + (checked ? ' on' : '');
        box.addEventListener('click', () => {
            const next = !box.classList.contains('on');
            box.classList.toggle('on', next);
            onToggle(next);
        });
        return box;
    }

    private _slider(min: number, max: number, value: number,
                    onPick: (value: number) => void,
                    suffix = ''): HTMLDivElement {
        const box = document.createElement('div');
        box.className = 'desk-settings-control';
        const input = document.createElement('input');
        input.type = 'range';
        input.className = 'desk-settings-slider';
        input.min = String(min);
        input.max = String(max);
        input.value = String(value);
        const label = document.createElement('span');
        label.className = 'desk-settings-slider-value';
        label.textContent = `${value}${suffix}`;
        input.addEventListener('input', () => {
            label.textContent = `${input.value}${suffix}`;
        });
        input.addEventListener('change', () => onPick(Number(input.value)));
        box.append(label, input);
        return box;
    }


    /** 颜色：一排色块 + 「默认颜色」下拉（懒加载图表配置子页通过 pg._colorPicker 调用 ✓） */
    _colorPicker(value: string,
                         onPick: (value: string) => void): HTMLDivElement {
        const box = document.createElement('div');
        box.className = 'desk-settings-control';
        const colors = document.createElement('div');
        colors.className = 'desk-settings-colors';
        const choices = ['', ...LINE_COLORS];
        for (const color of choices) {
            const chip = document.createElement('span');
            chip.className = 'desk-settings-chip'
                + (String(color).toLowerCase() === String(value).toLowerCase()
                    ? ' on' : '');
            chip.title = color || '默认颜色';
            chip.style.background = color
                || (themeMode(this.options.theme) === 'light' ? '#d7dbe0' : '#3a4048');
            chip.addEventListener('click', () => {
                colors.querySelectorAll('.desk-settings-chip')
                    .forEach((node) => node.classList.remove('on'));
                chip.classList.add('on');
                onPick(color);
            });
            colors.appendChild(chip);
        }
        const custom = document.createElement('input');
        custom.type = 'color';
        custom.className = 'desk-settings-input';
        custom.style.minWidth = '42px';
        custom.style.padding = '0 2px';
        custom.value = value && value.startsWith('#') ? value : '#2962ff';
        custom.addEventListener('input', () => onPick(custom.value));
        box.append(colors, custom);
        return box;
    }

    private _ensureStyle(): void {
        if (document.getElementById(STYLE_ID)) return;
        const style = document.createElement('style');
        style.id = STYLE_ID;
        style.textContent = CSS;
        document.head.appendChild(style);
    }
}