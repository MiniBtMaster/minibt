/**
 * 编辑器懒加载包（IIFE → 全局 `DeskCodeEditor`）✓
 *
 * `desk.js` 是 IIFE，Rollup 不能在 IIFE 里做代码分割（动态 import 会被原样
 * 保留 → 浏览器 404 ✗）。所以编辑器单独打一个 IIFE：平时不加载，
 * 第一次点「代码」页签时由 `code-editor.ts` 插 `<script src="./desk-editor.js">`。
 *
 * 本文件只做「把 CodeMirror 组装成一个 EditorView」，与 UI 无关 ✓
 */
import {
    Compartment, EditorState, EditorSelection, RangeSet, RangeSetBuilder,
    StateEffect, StateField, type Extension,
} from '@codemirror/state';
import * as cmState from '@codemirror/state';
import {
    EditorView, keymap, lineNumbers, highlightActiveLine,
    highlightActiveLineGutter, drawSelection, dropCursor,
    rectangularSelection, highlightSpecialChars, placeholder,
    gutter, GutterMarker, Decoration, showTooltip, hoverTooltip,
    type DecorationSet,
} from '@codemirror/view';
import * as cmView from '@codemirror/view';
import { defaultKeymap, history, historyKeymap, indentWithTab,
    toggleComment } from '@codemirror/commands';
import * as cmCommands from '@codemirror/commands';
import {
    bracketMatching, indentOnInput, syntaxHighlighting,
    HighlightStyle, foldGutter, foldKeymap, foldService, indentUnit,
    foldable, foldEffect, unfoldEffect, foldAll, unfoldAll,
} from '@codemirror/language';
import * as cmLanguage from '@codemirror/language';
import { tags } from '@lezer/highlight';
import * as lezerHighlight from '@lezer/highlight';
import * as lezerCommon from '@lezer/common';
import * as lezerLr from '@lezer/lr';
import { hasThemeOverride, themeMode, themeTokens } from './theme';
import {
    fallbackFoldSpans, foldLevelSelection,
} from './editor-fold';
import { python as pythonLang, pythonLanguage }
    from '@codemirror/lang-python';
import {
    search, searchKeymap, highlightSelectionMatches, gotoLine,
    openSearchPanel,
} from '@codemirror/search';
import * as cmSearch from '@codemirror/search';
import {
    autocompletion, completionKeymap, closeBrackets, closeBracketsKeymap,
    type Completion,
    type CompletionContext, type CompletionResult,
} from '@codemirror/autocomplete';
import * as cmAutocomplete from '@codemirror/autocomplete';
import * as cmLint from '@codemirror/lint';
import {
    lintGutter, forEachDiagnostic, nextDiagnostic, previousDiagnostic,
} from '@codemirror/lint';
import {
    normalizeKeymapPreset, type KeymapPreset,
} from './editor-keymaps';
import { formatShortcutKeys, isMacPlatform } from './editor-shortcuts';
import { t } from './i18n-client';

interface EditorVimBundleLike {
    vimExtension(hooks?: { onSave?: () => void }): Extension;
}

export interface MountSpec {
    parent: HTMLElement;
    value?: string;
    theme?: 'light' | 'dark';
    onChange?: (value: string) => void;
    onSave?: () => void;
    /** 文件的**绝对路径**（LSP 的 documentUri / 跳转都要它 ✓） */
    path?: string;
    /** LSP：`{url: 'ws://127.0.0.1:PORT', root: '/abs/path'}` ✓ */
    lsp?: { url: string; root: string };
    /** LSP 状态回调（连接成功 / 报错，编辑器状态栏显示 ✓） */
    onLspStatus?: (text: string, level?: 'ok' | 'error' | 'off') => void;
    /** 跳转到**别的文件**（跨文件 F12 / Ctrl+点击 ✓） */
    onOpenLocation?: (path: string, line: number) => void;
    /** 光标 / 状态变化（状态栏：行号 列号 ✓） */
    onCursor?: (line: number, column: number) => void;
    /** 只读（指标源码预览：不能改、不能存 ✓） */
    readOnly?: boolean;
    /** 左侧断点栏点击 → 行号（0 基；v1.3.7 断点调试 ✓） */
    onGutterClick?: (line: number) => void;
    // ★ 编辑器外观 / 行为（设置 → 编辑器 ✓ 2026-12-19）
    /** 自动换行（默认开 ✓） */
    wordWrap?: boolean;
    /** 显示行号（默认开 ✓） */
    lineNumbers?: boolean;
    /** 高亮当前行（默认开 ✓） */
    highlightLine?: boolean;
    /** 括号 / 引号自动闭合（默认开 ✓） */
    autoCloseBrackets?: boolean;
    /** 缩进宽度（空格数；默认 4 ✓） */
    tabSize?: number;
    /** 右侧小地图（默认关；设置 → 编辑器 里开 ✓） */
    minimap?: boolean;
    /** 键位方案（default / vscode；设置 → 编辑器 里切 ✓） */
    keymap?: KeymapPreset;
    /** 诊断数量变化（状态栏「问题 N」徽标 ✓） */
    onDiagnostics?: (count: number) => void;
    /** 编辑器内操作提示（快速修复无结果等 ✓） */
    onNotify?: (text: string) => void;
}

export interface EditorHandle {
    getValue(): string;
    setValue(text: string): void;
    focus(): void;
    destroy(): void;
    /** 当前选中文本（右键「剪切 / 复制」用 ✓） */
    getSelection(): string;
    /** 用新文本替换选区（没有选区就插在光标处 ✓） */
    insert(text: string): void;
    /** 全选 ✓ */
    selectAll(): void;
    /** 文档符号（大纲）：`[{name, kind, line, depth}]` ✓ */
    outline(): Promise<Array<{ name: string; kind: number; line: number;
                               depth: number }>>;
    /** 格式化（LSP：ruff / black / yapf）✓ */
    format(): void;
    /** 工作区符号搜索（跨文件 class / def ✓） */
    searchSymbols(query: string): Promise<Array<{
        name: string; kind: number; path: string; line: number }>>;
    /** 跳到某一行（大纲点击 / 跳转定义后 ✓） */
    jumpToLine(line: number): void;
    /** 跟随智能体位置：滚动到行并高亮，**不抢焦点** ✓ */
    revealLocation(opts: {
        line: number; column?: number; endLine?: number;
        endColumn?: number; action?: string;
    }): void;
    /** 显示与原始版本的 unified diff（只读，不修改文档）✓
     *  interactive=true 时每个差异块带「接受 / 拒绝」按钮（Cline 式）✓ */
    showDiff(original: string, interactive?: boolean): void;
    /** 关闭 diff 视图，恢复正常编辑状态 ✓ */
    clearDiff(): void;

    // ---- v1.3.7：断点调试 / 重命名 / 引用 / 选区格式化 / 字号 ----
    /** 设置断点行（0 基行号数组）→ 左侧红点 ✓ */
    setBreakpoints(lines: number[]): void;
    /** 浏览器字号（跟 desk 缩放 / 设置联动 ✓） */
    setFontSize(px: number): void;
    /** 当前选区原文（没选中返回 ''） */
    getSelectionRange(): { from: number; to: number; text: string };
    /** 用新文本替换当前选区（没选中就插在光标处 ✓） */
    replaceSelection(text: string): void;
    /** 重命名符号（LSP `textDocument/rename`；只应用**本文档**的修改 ✓） */
    renameSymbol(newName: string): Promise<{
        ok: boolean; changed: number; others: string[]; error?: string }>;
    /** 查找引用（LSP `textDocument/references`）✓ */
    findReferences(): Promise<Array<{
        path: string; line: number; name: string }>>;
    // ---- 2026-12-19：外观选项 / 折叠 / 小地图 ----
    /** 运行时改外观选项（设置页改了立刻生效，不用重开文件 ✓） */
    setEditorOptions(options: EditorOptions): void;
    /** 折叠到第 N 层（保留前 N 层展开；VS Code `Ctrl+K Ctrl+N`） */
    foldToLevel(level: number): void;
    /** 全部折叠（`Ctrl+K Ctrl+0`） */
    foldEverything(): void;
    /** 全部展开（`Ctrl+K Ctrl+J`） */
    unfoldEverything(): void;
    /** 当前诊断列表（问题面板 / 状态栏徽标 ✓） */
    getDiagnostics(): Array<{
        line: number; column: number; severity: string; message: string;
    }>;
    /** 运行时切换键位方案（Default / VS Code 风格 ✓） */
    setKeymapPreset(preset: KeymapPreset): void;
    /** 打开快速修复菜单（`Ctrl+.` / 面板菜单 / 命令面板 ✓） */
    quickFix(): Promise<boolean>;
    /** 跨文件重命名预览（WorkspaceEdit → 按文件分组 ✓） */
    renameSymbolPreview(newName: string): Promise<{
        ok: boolean; total: number; currentPath: string;
        files: Array<{
            path: string; uri: string; isCurrent: boolean; count: number;
            lines: number[];
            snippets?: Array<{ line: number; text: string }>;
            fingerprint?: Record<string, unknown> | null;
            edits: Array<Record<string, unknown>>;
        }>;
        error?: string;
    }>;
    /** 应用一组 LSP TextEdit 到当前编辑器缓冲区（保留未保存修改 ✓） */
    applyEdits(edits: Array<Record<string, unknown>>): number;
}

/** 编辑器外观 / 行为选项（设置 → 编辑器 ✓） */
export interface EditorOptions {
    wordWrap?: boolean;
    lineNumbers?: boolean;
    highlightLine?: boolean;
    autoCloseBrackets?: boolean;
    tabSize?: number;
    minimap?: boolean;
}

/** 缩进宽度：2 ~ 8 个空格 ✓ */
function clampTabSize(value: unknown): number {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return 4;
    return Math.min(8, Math.max(2, Math.round(number)));
}

/** 把 `EditorOptions` 归一化（缺省 = 和以前一样的观感 ✓） */
function normalizeEditorOptions(
    raw: EditorOptions | undefined,
): Required<EditorOptions> {
    const value = raw || {};
    return {
        wordWrap: value.wordWrap !== false,
        lineNumbers: value.lineNumbers !== false,
        highlightLine: value.highlightLine !== false,
        autoCloseBrackets: value.autoCloseBrackets !== false,
        tabSize: clampTabSize(value.tabSize),
        minimap: value.minimap === true,
    };
}

/** 小地图宽度（px；和主题里 `.cm-scroller` 的 padding-right 对齐 ✓） */
const MINIMAP_WIDTH = 74;

/**
 * 编辑器小地图（右侧缩略图）✓ 2026-12-19
 *
 * - 整篇代码按**滚动条比例**缩到右侧（一行一根细条，缩进越深越靠右）
 * - 视口框跟着滚动（`scroll` 事件）
 * - 点 / 拖 → 直接滚到那一段（和 VS Code 一样）
 *
 * 为什么不用第三方 minimap：CodeMirror 6 没有内置 minimap，
 * 引一个包要再加几十 KB；这里按比例画细条已经够定位用 ✓
 */
export interface MinimapHandle {
    /** 开 / 关（设置里切换） */
    setEnabled(on: boolean): void;
    /** 文档 / 视口变了 → 重画（rAF 节流） */
    onUpdate(): void;
}

function createMinimap(view: EditorView, config: {
    enabled: boolean;
    barColor: string;
    viewportColor: string;
    bg: string;
    border: string;
}): MinimapHandle {
    const element = document.createElement('div');
    element.className = 'cm-minimap';
    element.style.width = `${MINIMAP_WIDTH}px`;
    const canvas = document.createElement('canvas');
    canvas.className = 'cm-minimap-canvas';
    const viewport = document.createElement('div');
    viewport.className = 'cm-minimap-viewport';
    viewport.style.background = config.viewportColor;
    viewport.style.borderColor = config.border;
    element.append(canvas, viewport);
    view.dom.appendChild(element);

    let enabled = !!config.enabled;
    let frame: number | undefined;
    element.style.display = enabled ? 'block' : 'none';

    const syncViewport = () => {
        if (!enabled) return;
        const height = element.clientHeight || view.dom.clientHeight || 0;
        const scrollHeight = Math.max(1, view.scrollDOM.scrollHeight);
        if (height < 8) return;
        const scale = height / scrollHeight;
        const top = view.scrollDOM.scrollTop * scale;
        const box = Math.max(10, view.scrollDOM.clientHeight * scale);
        viewport.style.height = `${box}px`;
        viewport.style.top = `${Math.min(Math.max(0, top),
            Math.max(0, height - box))}px`;
    };

    const paint = () => {
        frame = undefined;
        if (!enabled) return;
        const width = element.clientWidth || MINIMAP_WIDTH;
        const height = element.clientHeight || view.dom.clientHeight || 0;
        if (width < 8 || height < 8) return;
        const ratio = Math.min(2, window.devicePixelRatio || 1);
        canvas.width = Math.round(width * ratio);
        canvas.height = Math.round(height * ratio);
        canvas.style.width = `${width}px`;
        canvas.style.height = `${height}px`;
        const ctx = canvas.getContext('2d');
        if (!ctx) return;
        ctx.setTransform(ratio, 0, 0, ratio, 0, 0);
        ctx.clearRect(0, 0, width, height);
        const doc = view.state.doc;
        const scrollHeight = Math.max(1, view.scrollDOM.scrollHeight);
        const scale = height / scrollHeight;
        const lineHeight = Math.max(1, view.defaultLineHeight * scale);
        // 大文件（几万行）→ 抽样画，避免一次画几万根条子卡住 ✓
        const step = doc.lines > 6000 ? Math.ceil(doc.lines / 6000) : 1;
        ctx.fillStyle = config.barColor;
        for (let n = 1; n <= doc.lines; n += step) {
            const text = doc.line(n).text;
            if (!text.trim()) continue;
            const rawIndent = text.length - text.trimStart().length;
            const indent = Math.min(10, Math.floor(rawIndent / 4));
            const x = 3 + indent * 3;
            const length = Math.max(1, (text.trimEnd().length - rawIndent) * 0.62);
            const barWidth = Math.min(length, width - x - 2);
            if (barWidth <= 0) continue;
            ctx.fillRect(x, (n - 1) * lineHeight, barWidth,
                Math.max(1, lineHeight * 0.9));
        }
        syncViewport();
    };

    const schedule = () => {
        if (!enabled || frame !== undefined) return;
        const raf = window.requestAnimationFrame
            || ((cb: FrameRequestCallback) => window.setTimeout(
                () => cb(Date.now()), 16) as unknown as number);
        frame = raf(paint) as unknown as number;
    };

    const jumpTo = (clientY: number) => {
        const box = element.getBoundingClientRect();
        const span = box.height || 1;
        const ratio = Math.min(1, Math.max(0, (clientY - box.top) / span));
        const scrollHeight = view.scrollDOM.scrollHeight;
        view.scrollDOM.scrollTop = Math.max(0,
            ratio * scrollHeight - view.scrollDOM.clientHeight / 2);
    };

    element.addEventListener('mousedown', (event) => {
        if (!enabled) return;
        event.preventDefault();
        event.stopPropagation();
        jumpTo(event.clientY);
        const move = (ev: MouseEvent) => {
            ev.preventDefault();
            jumpTo(ev.clientY);
        };
        const up = () => {
            document.removeEventListener('mousemove', move);
            document.removeEventListener('mouseup', up);
        };
        document.addEventListener('mousemove', move);
        document.addEventListener('mouseup', up);
    });
    // 滚轮在 minimap 上也能滚（不然用户要跑回正文区）✓
    element.addEventListener('wheel', (event) => {
        if (!enabled) return;
        event.preventDefault();
        view.scrollDOM.scrollTop += event.deltaY;
    }, { passive: false });
    view.scrollDOM.addEventListener('scroll', syncViewport,
        { passive: true });
    view.scrollDOM.addEventListener('wheel', schedule, { passive: true });

    return {
        setEnabled: (on: boolean) => {
            enabled = !!on;
            element.style.display = enabled ? 'block' : 'none';
            view.dom.classList.toggle('cm-minimap-on', enabled);
            if (enabled) {
                schedule();
                syncViewport();
            }
        },
        onUpdate: () => {
            if (!enabled) return;
            schedule();
        },
    };
}

/**
 * VS Code 深色（One Dark Pro 风格）的语法配色 ✓
 *
 * 用户明确要求：**函数名黄色**（`#DCDCAA`）、**常量 / True False None 蓝色**
 * （`#569CD6`）。默认的 highlightStyle 把函数画成紫色、常量也是紫色，
 * 和 VS Code 差得远 ✗
 */
const VSCODE_DARK = HighlightStyle.define([
    { tag: tags.comment, color: '#6A9955', fontStyle: 'italic' },
    { tag: [tags.keyword, tags.controlKeyword, tags.moduleKeyword],
      color: '#C586C0' },
    { tag: [tags.bool, tags.null, tags.atom], color: '#569CD6' },
    { tag: tags.number, color: '#B5CEA8' },
    { tag: [tags.string, tags.special(tags.string)], color: '#CE9178' },
    { tag: tags.regexp, color: '#D16969' },
    { tag: tags.function(tags.variableName), color: '#DCDCAA' },
    { tag: tags.function(tags.propertyName), color: '#DCDCAA' },
    { tag: tags.className, color: '#4EC9B0' },
    { tag: tags.typeName, color: '#4EC9B0' },
    { tag: tags.definition(tags.variableName), color: '#9CDCFE' },
    { tag: tags.variableName, color: '#9CDCFE' },
    { tag: tags.propertyName, color: '#9CDCFE' },
    { tag: [tags.operator, tags.punctuation], color: '#D4D4D4' },
    { tag: tags.self, color: '#569CD6', fontStyle: 'italic' },
    { tag: tags.invalid, color: '#F44747' },
]);

/** 浅色主题（VS Code Light+）✓ */
const VSCODE_LIGHT = HighlightStyle.define([
    { tag: tags.comment, color: '#008000', fontStyle: 'italic' },
    { tag: [tags.keyword, tags.controlKeyword, tags.moduleKeyword],
      color: '#AF00DB' },
    { tag: [tags.bool, tags.null, tags.atom], color: '#0000FF' },
    { tag: tags.number, color: '#098658' },
    { tag: [tags.string, tags.special(tags.string)], color: '#A31515' },
    { tag: tags.function(tags.variableName), color: '#795E26' },
    { tag: tags.function(tags.propertyName), color: '#795E26' },
    { tag: tags.className, color: '#267F99' },
    { tag: tags.typeName, color: '#267F99' },
    { tag: tags.definition(tags.variableName), color: '#001080' },
    { tag: tags.variableName, color: '#001080' },
    { tag: tags.propertyName, color: '#001080' },
    { tag: [tags.operator, tags.punctuation], color: '#333333' },
    { tag: tags.invalid, color: '#CD3131' },
]);

/** Solarized 暖色主题语法配色（背景跟随 Solarized 米黄，不再用白底 VS Code Light）✓ */
const SOLARIZED_LIGHT = HighlightStyle.define([
    { tag: tags.comment, color: '#93a1a1', fontStyle: 'italic' },
    { tag: [tags.keyword, tags.controlKeyword, tags.moduleKeyword],
      color: '#859900' },
    { tag: [tags.bool, tags.null, tags.atom], color: '#cb4b16' },
    { tag: tags.number, color: '#2aa198' },
    { tag: [tags.string, tags.special(tags.string)], color: '#2aa198' },
    { tag: tags.regexp, color: '#dc322f' },
    { tag: tags.function(tags.variableName), color: '#268bd2' },
    { tag: tags.function(tags.propertyName), color: '#268bd2' },
    { tag: tags.className, color: '#b58900' },
    { tag: tags.typeName, color: '#b58900' },
    { tag: tags.definition(tags.variableName), color: '#268bd2' },
    { tag: tags.variableName, color: '#657b83' },
    { tag: tags.propertyName, color: '#586e75' },
    { tag: [tags.operator, tags.punctuation], color: '#93a1a1' },
    { tag: tags.self, color: '#cb4b16', fontStyle: 'italic' },
    { tag: tags.invalid, color: '#dc322f' },
]);

/**
 * 代码补全（P63）：Python 关键词 + numpy / pandas / minibt 的常用 API ✓
 *
 * * 普通位置 → 关键词 + minibt 顶层名字 + 常用片段（`class` 模板等）
 * * `np.` / `numpy.` → numpy 常用函数
 * * `pd.` / `pandas.` → pandas 常用 API
 * * `minibt.` / `bt.` → minibt 顶层
 * * `self.kline.` / `self.` → OHLCV 字段 + 策略/指标常用成员
 */
const PY_KEYWORDS = ('and as assert async await break class continue def del '
    + 'elif else except False finally for from global if import in is lambda '
    + 'None nonlocal not or pass raise return True try while with yield '
    + 'self print len range enumerate zip list dict set tuple isinstance '
    + 'float int str bool min max sum abs round sorted map filter open')
    .split(' ');

const NUMPY_API = ('array arange linspace zeros ones empty full eye mean std '
    + 'var median percentile sum prod cumsum cumprod diff shift roll where '
    + 'maximum minimum abs sqrt log log10 exp sin cos tan sign floor ceil '
    + 'round clip power isnan isfinite nan inf concatenate stack vstack hstack '
    + 'reshape ravel transpose argmax argmin argsort unique repeat tile')
    .split(' ');

const PANDAS_API = ('DataFrame Series concat merge to_datetime date_range '
    + 'isna notna isnull notnull rolling ewm shift pct_change fillna ffill '
    + 'bfill dropna drop duplicates groupby resample apply map agg to_numpy '
    + 'to_dict sort_values sort_index reset_index set_index iloc loc at iat '
    + 'columns index values head tail copy astype rename assign clip nlargest '
    + 'nsmallest rank corr cov describe')
    .split(' ');

const MINIBT_API = ('KLine BtIndicator Strategy Bt LocalDatas StockApi '
    + 'PlotInfo LineStyle SignalStyle BandStyle SpanStyle TableStyle '
    + 'CandleStyle WaterMark VPStyle BtStop tq_auth tq_account '
    + 'kline_random get_kline indicator_step indicator '
    + 'lines params overlap isplot ismain iscandles next buy sell close '
    + 'position get_kline plotinfo linestyle signalstyle bandstyle '
    + 'spanstyle tablestyle candlestyle legend order size stop_step')
    .split(' ');

const KLINE_FIELDS = ('open high low close volume amount open_interest '
    + 'datetime duration symbol position')
    .split(' ');

/** 指标族（`kline.` 后面紧跟的库访问器 ✓） */
const KLINE_LIBS = ('pta tulip talib finta tqta tqfunc btind pine tradingview '
    + 'pairtrading factors indicators').split(' ');

/** 下单 / 交易相关（`api.` / `self.` 后面 ✓） */
const ORDER_API = ('insert_order get_order get_position get_position_list '
    + 'get_account cancel_order wait_update is_changing get_quote '
    + 'get_kline_serial insert_order_target insert_order_volume target_pos '
    + 'get_trade_list quote account position').split(' ');

/** 指标绘制相关（`plotinfo.` / `PlotInfo(` 里的常客 ✓） */
const PLOT_KEYS = ('overlap isplot ismain iscandles linestyle bandstyle '
    + 'signalstyle tablestyle spanstyle candlestyle category plot_index '
    + 'isresample iscustom lines params').split(' ');

function words(list: string[]): Completion[] {
    return list.map((label) => ({ label, type: 'keyword' }));
}

function apiWords(list: string[]): Completion[] {
    return list.map((label) => ({ label, type: 'function' }));
}

/** 各指标库的**常用**函数名（两级前缀 `kline.<lib>.` 时给这些 ✓） */
const INDICATOR_HINTS: Record<string, string[]> = {
    pta: ('sma ema wma rsi macd bbands atr obv stoch adx cci mfi '
        + 'supertrend vwap kc donchian').split(' '),
    talib: ('SMA EMA RSI MACD BBANDS ATR ADX CCI OBV STOCH SAR MIN MAX '
        + 'MOM ROC TRIX WILLR').split(' '),
    tulip: ('sma ema wma rsi macd atr bbands stoch adx cci obv mfi '
        + 'supertrend vwap').split(' '),
    finta: ('SMA EMA RSI MACD BBANDS ATR ADX CCI OBV STOCH').split(' '),
    tqta: ('SMA EMA RSI MACD BBANDS ATR ADX CCI OBV STOCH SAR').split(' '),
    tqfunc: ('SMA EMA RSI MACD BBANDS ATR').split(' '),
    btind: ('supertrend pmax zigzag kama mama rngfilt vwap_window '
        + 'gaussian_smoothed divergence').split(' '),
    pine: ('ta sma ema rsi macd atr stoch').split(' '),
    tradingview: ('UT_Bot_Alerts SuperTrend MACD RSI BollingerBands '
        + 'RollingVolumeProfile').split(' '),
};

/** 依据光标前的 `xxx.` 选补全表 ✓ */
function pythonCompletions(context: CompletionContext):
    CompletionResult | null {
    const word = context.matchBefore(/[\w.]*/);
    if (!word) return null;
    if (word.from === word.to && !context.explicit) return null;
    const text = word.text;
    // 光标前 24 个字符用来判断 `np.` / `pd.` / `self.kline.` 这类前缀 ✓
    const before = context.state.sliceDoc(
        Math.max(0, word.from - 24), word.from);
    const match = /([A-Za-z_][\w]*)\.\w*$/.exec(`${before}${text}`);
    const owner = match ? match[1] : '';
    // `kline.pta.` / `self.kline.talib.` → 两级前缀也要认（指标库访问器 ✓）
    const double = /\w*(kline|self\.kline)\.(\w+)\.\w*$/.exec(
        `${before}${text}`);
    let options: Completion[];
    if (double) {
        // 指标库里的函数名太多 → 给常用的一批（`INIDCATOR_HINTS` ✓）
        options = apiWords(INDICATOR_HINTS[double[2]] || []);
    } else if (!owner) {
        options = [...words(PY_KEYWORDS), ...apiWords(MINIBT_API)];
    } else if (owner === 'np' || owner === 'numpy') {
        options = apiWords(NUMPY_API);
    } else if (owner === 'pd' || owner === 'pandas') {
        options = apiWords(PANDAS_API);
    } else if (owner === 'minibt' || owner === 'bt') {
        options = apiWords(MINIBT_API);
    } else if (owner === 'kline' || owner === 'self') {
        options = [...apiWords(KLINE_FIELDS), ...apiWords(KLINE_LIBS),
                   ...apiWords(MINIBT_API)];
    } else if (owner === 'api' || owner === 'self.api') {
        options = [...apiWords(ORDER_API), ...apiWords(MINIBT_API)];
    } else if (owner === 'plotinfo' || owner === 'PlotInfo') {
        options = apiWords(PLOT_KEYS);
    } else {
        options = words(PY_KEYWORDS);
    }
    // 只替换**最后一个点之后**的那段（`np.ar` → 补 `arange` 不吞掉 `np.` ✓）
    const dot = text.lastIndexOf('.');
    return {
        from: word.from + (dot >= 0 ? dot + 1 : 0),
        options,
        validFor: /^[\w]*$/,
    };
}

type EditorLanguage = 'python' | 'markdown' | 'json' | 'plain';

/**
 * 按后缀挑语言：`.py`/`.pyi` → Python，`.md` → Markdown，`.json` → JSON，
 * 其它（txt / yaml / toml / csv / log / sh…）→ 纯文本（行号 / 查找 / 折叠照常）✓
 *
 * Markdown / JSON 语法包（含 HTML/JS 依赖）拆到 `desk-editor-langs.js`，
 * 只有打开 md / json 文件才下载，Python 编辑器不再背这份体积 ✓
 */
function languageKindOf(path?: string): EditorLanguage {
    const name = String(path || '').toLowerCase();
    if (name.endsWith('.md') || name.endsWith('.markdown')) return 'markdown';
    if (name.endsWith('.json')) return 'json';
    if (!name || name.endsWith('.py') || name.endsWith('.pyi')) return 'python';
    return 'plain';
}

function languageOf(path?: string): Extension {
    return languageKindOf(path) === 'python'
        ? pythonLang() as unknown as Extension
        : [] as unknown as Extension;      // md / json 稍后按需加载 ✓
}

interface EditorLangsBundle {
    markdown: () => Extension;
    json: () => Extension;
}

declare global {
    interface Window {
        DeskEditorLangs?: EditorLangsBundle;
        __deskEditorLangs?: Promise<EditorLangsBundle>;
    }
}

function editorAssetVersion(): string {
    try {
        const nodes = document.querySelectorAll('script[src]');
        for (const node of Array.from(nodes)) {
            const src = String((node as HTMLScriptElement).src || '');
            const match = src.match(/desk\.js\?v=([^&#]+)/);
            if (match && match[1]) return match[1];
        }
    } catch { /* ignore */ }
    return `${Date.now().toString(36)}`;
}

interface EditorLspSpec {
    path?: string;
    lsp?: { url: string; root: string };
    onLspStatus?: (text: string, level?: 'ok' | 'error' | 'off') => void;
    t?: (key: string, params?: Record<string, string | number | boolean>) => string;
}

interface EditorLspBundle {
    createClient(spec: EditorLspSpec): unknown | null;
    extensions(spec: EditorLspSpec, client: unknown): Extension[];
    request(client: unknown, method: string,
            params: Record<string, unknown>): Promise<unknown>;
    formatDocument(view: EditorView): void;
}

declare global {
    interface Window {
        DeskEditorLsp?: EditorLspBundle;
        __deskEditorLsp?: Promise<EditorLspBundle>;
    }
}

/** 加载 LSP chunk（全局 `DeskEditorLsp`，只下载一次 ✓） */
function loadEditorLsp(): Promise<EditorLspBundle> {
    if (window.DeskEditorLsp) return Promise.resolve(window.DeskEditorLsp);
    if (window.__deskEditorLsp) return window.__deskEditorLsp;
    const promise = new Promise<EditorLspBundle>((resolve, reject) => {
        const script = document.createElement('script');
        const started = Date.now();
        script.src = `./desk-editor-lsp.js?v=${editorAssetVersion()}`;
        script.async = true;
        script.onload = () => {
            try {
                const record = (window as unknown as {
                    __deskRecordChunk?: (file: string, ms: number,
                                         source?: string) => void;
                }).__deskRecordChunk;
                record?.('desk-editor-lsp.js', Date.now() - started,
                    'editor');
            } catch { /* ignore */ }
            const bundle = window.DeskEditorLsp;
            if (bundle) resolve(bundle);
            else reject(new Error(
                t('desk-editor-lsp.js 加载了但没有挂上 DeskEditorLsp')));
        };
        script.onerror = () => reject(new Error(t('desk-editor-lsp.js 加载失败')));
        document.head.appendChild(script);
    });
    window.__deskEditorLsp = promise;
    promise.catch(() => { window.__deskEditorLsp = undefined; });
    return promise;
}

interface EditorMergeBundle {
    unifiedMergeView(options: Record<string, unknown>): Extension;
}

declare global {
    interface Window {
        DeskEditorMerge?: EditorMergeBundle;
        __deskEditorMerge?: Promise<EditorMergeBundle>;
    }
}

/** 加载 diff 合并视图 chunk（只在 showDiff 时下载 ✓） */
function loadEditorMerge(): Promise<EditorMergeBundle> {
    if (window.DeskEditorMerge) return Promise.resolve(window.DeskEditorMerge);
    if (window.__deskEditorMerge) return window.__deskEditorMerge;
    const promise = new Promise<EditorMergeBundle>((resolve, reject) => {
        const script = document.createElement('script');
        const started = Date.now();
        script.src = `./desk-editor-merge.js?v=${editorAssetVersion()}`;
        script.async = true;
        script.onload = () => {
            try {
                const record = (window as unknown as {
                    __deskRecordChunk?: (file: string, ms: number,
                                         source?: string) => void;
                }).__deskRecordChunk;
                record?.('desk-editor-merge.js', Date.now() - started,
                    'editor');
            } catch { /* ignore */ }
            const bundle = window.DeskEditorMerge;
            if (bundle) resolve(bundle);
            else reject(new Error(
                t('desk-editor-merge.js 加载了但没有挂上 DeskEditorMerge')));
        };
        script.onerror = () => reject(
            new Error(t('desk-editor-merge.js 加载失败')));
        document.head.appendChild(script);
    });
    window.__deskEditorMerge = promise;
    promise.catch(() => { window.__deskEditorMerge = undefined; });
    return promise;
}

/** 加载 Markdown / JSON 语言包（全局 `DeskEditorLangs`，只下载一次 ✓） */
function loadEditorLangs(): Promise<EditorLangsBundle> {
    if (window.DeskEditorLangs) return Promise.resolve(window.DeskEditorLangs);
    if (window.__deskEditorLangs) return window.__deskEditorLangs;
    const promise = new Promise<EditorLangsBundle>((resolve, reject) => {
        const script = document.createElement('script');
        const started = Date.now();
        script.src = `./desk-editor-langs.js?v=${editorAssetVersion()}`;
        script.async = true;
        script.onload = () => {
            try {
                const record = (window as unknown as {
                    __deskRecordChunk?: (file: string, ms: number,
                                         source?: string) => void;
                }).__deskRecordChunk;
                record?.('desk-editor-langs.js', Date.now() - started,
                    'editor');
            } catch { /* ignore */ }
            const bundle = window.DeskEditorLangs;
            if (bundle) resolve(bundle);
            else reject(new Error(
                t('desk-editor-langs.js 加载了但没有挂上 DeskEditorLangs')));
        };
        script.onerror = () => reject(new Error(t('desk-editor-langs.js 加载失败')));
        document.head.appendChild(script);
    });
    window.__deskEditorLangs = promise;
    promise.catch(() => { window.__deskEditorLangs = undefined; });
    return promise;
}

let editorVimLoading: Promise<EditorVimBundleLike> | null = null;

/** 懒加载 Vim 模式 chunk（`desk-editor-vim.js`；默认不加载 ✓） */
function loadEditorVim(): Promise<EditorVimBundleLike> {
    const existing = (window as unknown as { DeskEditorVim?: EditorVimBundleLike })
        .DeskEditorVim;
    if (existing?.vimExtension) return Promise.resolve(existing);
    if (editorVimLoading) return editorVimLoading;
    const promise = new Promise<EditorVimBundleLike>((resolve, reject) => {
        const script = document.createElement('script');
        script.src = `./desk-editor-vim.js?v=${editorAssetVersion()}`;
        script.async = true;
        script.onload = () => {
            const bundle = (window as unknown as {
                DeskEditorVim?: EditorVimBundleLike;
            }).DeskEditorVim;
            if (bundle?.vimExtension) resolve(bundle);
            else reject(new Error(t('desk-editor-vim.js 加载了但没有挂上 DeskEditorVim')));
        };
        script.onerror = () => reject(new Error(t('desk-editor-vim.js 加载失败')));
        document.head.appendChild(script);
    });
    editorVimLoading = promise;
    return promise;
}

/** 后缀 → LSP 的 `languageId`（目前只有 Python 有服务端 ✓） */
function languageIdOf(path?: string): string {
    const name = String(path || '').toLowerCase();
    if (!name || name.endsWith('.py') || name.endsWith('.pyi')) return 'python';
    if (name.endsWith('.md')) return 'markdown';
    if (name.endsWith('.json')) return 'json';
    return 'plaintext';
}

/** Windows 路径分隔符（写成常量，避免源码里出现难转义的反斜杠 ✓） */
const BACKSLASH = String.fromCharCode(92);

/** 绝对路径 → `file:///C:/...`（LSP 的 uri 格式 ✓） */
function fileUri(path: string): string {
    const text = String(path || '').split(BACKSLASH).join('/');
    if (!text) return 'file:///';
    return text.startsWith('/') ? `file://${text}` : `file:///${text}`;
}

/**
 * LSP 扩展：连到 desk 后端自带的 jedi 服务（`minibt/desk/lsp.py`）✓
 *
 * 提供：补全（带文档）/ 悬停 / 跳转定义 / 引用 / 签名 / **语法诊断浪线**。
 * 连不上就静默降级（只保留本地语法高亮），不影响编辑 ✓
 */
// ------------------------------------------------------------ 断点（v1.3.7）
/** 设置断点行（0 基）→ 左侧红点（`gutter` 标记 ✓） */
const setBreakpointsEffect = StateEffect.define<number[]>();

class BreakpointMarker extends GutterMarker {
    toDOM(): Node {
        const dot = document.createElement('span');
        dot.className = 'cm-bp-dot';
        dot.textContent = '●';
        return dot;
    }
}

const breakpointMarker = new BreakpointMarker();

/** 行号集合 → `RangeSet`（升序、去重、越界丢弃 ✓） */
function breakpointSet(state: EditorState, lines: number[]):
    RangeSet<GutterMarker> {
    const builder = new RangeSetBuilder<GutterMarker>();
    const unique = [...new Set((lines || [])
        .map((line) => Number(line))
        .filter((line) => Number.isFinite(line) && line >= 0
            && line < state.doc.lines))].sort((a, b) => a - b);
    for (const line of unique) {
        const at = state.doc.line(line + 1).from;
        builder.add(at, at, breakpointMarker);
    }
    return builder.finish();
}

/** 智能体文件位置高亮（临时闪烁，不抢焦点）✓ */
interface FollowFlash {
    from: number;
    to: number;
    lineFrom: number;
    lineTo: number;
}
const setFollowFlashEffect = StateEffect.define<FollowFlash | null>();
const followFlashField = StateField.define<DecorationSet>({
    create: () => Decoration.none,
    update(value, tr) {
        let next = value.map(tr.changes);
        for (const effect of tr.effects) {
            if (!effect.is(setFollowFlashEffect)) continue;
            const flash = effect.value;
            if (!flash) {
                next = Decoration.none;
                continue;
            }
            const ranges = [
                Decoration.line({class: 'cm-pi-follow-line'})
                    .range(flash.lineFrom),
            ];
            if (flash.to > flash.from) {
                ranges.push(Decoration.mark({class: 'cm-pi-follow-range'})
                    .range(flash.from, flash.to));
            }
            next = Decoration.set(ranges, true);
        }
        return next;
    },
    provide: (field) => EditorView.decorations.from(field),
});

const breakpointField = StateField.define<RangeSet<GutterMarker>>({
    create: (state) => breakpointSet(state, []),
    update(value, tr) {
        for (const effect of tr.effects) {
            if (effect.is(setBreakpointsEffect)) {
                return breakpointSet(tr.state, effect.value);
            }
        }
        if (!tr.docChanged) return value;
        // 文档编辑 → 断点按**位置映射**换到新行（不会因为加了一行就错位 ✓）
        const lines: number[] = [];
        const iter = value.iter();
        while (iter.value) {
            const pos = tr.changes.mapPos(iter.from);
            lines.push(tr.state.doc.lineAt(
                Math.min(pos, tr.state.doc.length)).number - 1);
            iter.next();
        }
        return breakpointSet(tr.state, lines);
    },
});

/** `#RRGGBB` → `rgba(r, g, b, a)`（给选区 / 高亮用；解析不了就退回半透明 ✓） */
function accentWash(hex: string, alpha: number): string {
    const text = String(hex || '').trim();
    if (!/^#[0-9a-fA-F]{6}$/.test(text)) {
        return `rgba(58, 120, 200, ${alpha})`;
    }
    const r = parseInt(text.slice(1, 3), 16);
    const g = parseInt(text.slice(3, 5), 16);
    const b = parseInt(text.slice(5, 7), 16);
    return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

export function mount(spec: MountSpec): EditorHandle {
    const tokens = themeTokens(spec.theme || 'graphite');
    const dark = themeMode(spec.theme || 'graphite') !== 'light';
    const solar = tokens.id === 'solarized-light';
    // ★ 2026-12-26：自定义底色 / 强调色 / 对比度生效时，编辑器也吃派生色板
    //   （以前只有 solarized 用 tokens，别的预设一律写死 → 自定义底色下
    //    编辑器还是旧底色，色差明显 ✗）；没覆盖时行为**逐字节不变** ✓
    const custom = hasThemeOverride();
    const tokensThemed = solar || custom;
    // ★ Solarized 暖色：代码编辑器 / MD 源码 / txt 全部跟随暖色米黄底，
    //   不再沿用浅色主题的纯白 #ffffff（用户 2026-12-18 实测 ✗）
    const editorBg = tokensThemed ? tokens.bg
        : (dark ? '#14181e' : '#ffffff');
    const editorGutterBg = tokensThemed ? tokens.panel
        : (dark ? '#14181e' : '#f6f7f9');
    const editorText = tokensThemed ? tokens.text
        : (dark ? '#d8d9db' : '#1f2329');
    const editorMuted = tokensThemed ? tokens.muted
        : (dark ? '#5c6470' : '#98a0ab');
    const editorBorder = tokensThemed ? tokens.border
        : (dark ? '#262c36' : '#e3e6ea');
    const editorActiveLine = tokensThemed ? tokens.hover
        : (dark ? '#1b2027' : '#f3f5f8');
    const editorActiveGutter = tokensThemed ? tokens.active
        : (dark ? '#1b2027' : '#eef1f5');
    const editorPanelBg = tokensThemed ? tokens.panel
        : (dark ? '#14181e' : '#f6f7f9');
    const editorSelection = custom
        ? accentWash(tokens.accent, 0.26)
        : solar
            ? 'rgba(38, 139, 210, .24)'
            : (dark ? 'rgba(58, 120, 200, .45)' : 'rgba(58, 120, 200, .26)');
    const editorSelectionFocus = custom
        ? accentWash(tokens.accent, 0.36)
        : solar
            ? 'rgba(38, 139, 210, .34)'
            : (dark ? 'rgba(64, 132, 220, .55)' : 'rgba(58, 120, 200, .30)');
    const editorNativeSelection = custom
        ? accentWash(tokens.accent, 0.30)
        : solar
            ? 'rgba(38, 139, 210, .28)'
            : (dark ? 'rgba(64, 132, 220, .55)' : 'rgba(58, 120, 200, .30)');
    const editorMatch = solar
        ? 'rgba(181, 137, 0, .22)'
        : (dark ? 'rgba(255, 213, 79, .18)' : 'rgba(255, 193, 7, .22)');
    // 语言服务客户端（只有 Python 才有）；按需加载 desk-editor-lsp.js ✓
    const languageId = languageIdOf(spec.path);
    const canLsp = languageId === 'python' && !!spec.lsp?.url;
    let client: unknown | null = null;
    let lspModule: EditorLspBundle | null = null;
    let lspLoading: Promise<EditorLspBundle> | null = null;
    if (languageId !== 'python') {
        spec.onLspStatus?.(t('editor.lsp.noService'), 'off');
    } else if (!canLsp) {
        spec.onLspStatus?.(t('editor.lsp.notEnabled'), 'off');
    }
    const documentUri = fileUri(spec.path || '');
    /** 跳到某一行（大纲 / 跳转定义 / 符号搜索都用 ✓） */
    const jumpTo = (line: number) => {
        const target = view.state.doc.line(
            Math.max(1, Math.min(view.state.doc.lines, Number(line) + 1)));
        view.dispatch({
            selection: { anchor: target.from },
            effects: EditorView.scrollIntoView(target.from,
                                               { y: 'center' }),
        });
        view.focus();
    };

    /**
     * 折叠到第 N 层（VS Code `Ctrl+K Ctrl+N`）✓
     *
     * 和用户给的键位表一致：**保留前 N 层展开，更深的全部折叠** ——
     * `N = 1` 只留最外层展开，`N = 0` 就是「全部折叠」。
     *
     * 用 `foldable()` 把**每一行**能折的范围都取出来，再算嵌套深度
     * （被多少个更大的范围包住 = 第几层）✓
     */
    const foldToLevel = (level: number) => {
        const state = view.state;
        const doc = state.doc;
        const found: Array<{ from: number; to: number }> = [];
        const seen = new Set<string>();
        for (let n = 1; n <= doc.lines; n += 1) {
            const line = doc.line(n);
            const range = foldable(state, line.from, line.to);
            if (!range || range.to <= range.from) continue;
            const key = `${range.from}:${range.to}`;
            if (seen.has(key)) continue;
            seen.add(key);
            if (doc.lineAt(range.from).number !== n) continue;
            found.push({ from: range.from, to: range.to });
        }
        // ★ 深度 / 该折该展开都由 `editor-fold.ts` 的纯函数算（可单测 ✓）
        //   先把 `depth <= level` 的**展开**，再折 `depth > level` ——
        //   不然 `Ctrl+K Ctrl+1` 之后再按 `Ctrl+K Ctrl+2` 看着像没反应 ✗
        const picked = foldLevelSelection(found, level);
        const effects = [
            ...picked.unfolds.map((item) => unfoldEffect.of(
                { from: item.from, to: item.to })),
            ...picked.folds.map((item) => foldEffect.of(
                { from: item.from, to: item.to })),
        ];
        if (effects.length) view.dispatch({ effects });
    };

    /**
     * 折叠范围兜底（LSP 没给 / 不是 Python 文件时用 ✓）
     *
     * 按 `doc` 缓存：文档一改 `state.doc` 就是新对象 → WeakMap 自动失效 ✓
     */
    const fallbackCache = new WeakMap<object, Map<number, number>>();
    const fallbackRanges = (state: EditorState): Map<number, number> => {
        const doc = state.doc;
        const cached = fallbackCache.get(doc as unknown as object);
        if (cached) return cached;
        const map = new Map<number, number>();
        for (const span of fallbackFoldSpans(doc.toString())) {
            const start = span.from - 1;     // 0 基行号（和 LSP 的 startLine 对齐 ✓）
            const end = span.to - 1;
            if (!map.has(start)) map.set(start, end);
        }
        fallbackCache.set(doc as unknown as object, map);
        return map;
    };

    /** 格式化：走后端 LSP（ruff / black / yapf）+ 应用到编辑器 ✓ */
    const formatDocumentText = () => {
        if (languageId !== 'python') {
            spec.onLspStatus?.(t('editor.format.notPython'), 'off');
            return;
        }
        if (!canLsp) {
            spec.onLspStatus?.(t('editor.lsp.notEnabled'), 'off');
            return;
        }
        const run = (mod: EditorLspBundle) => {
            try {
                mod.formatDocument(view);
                spec.onLspStatus?.(t('editor.format.done'), 'ok');
            } catch {
                spec.onLspStatus?.(t('editor.format.failed'), 'error');
            }
        };
        if (lspModule) {
            run(lspModule);
        } else if (lspLoading) {
            void lspLoading.then(run).catch(() => undefined);
        } else {
            spec.onLspStatus?.(t('editor.lsp.notLoaded'), 'off');
        }
    };
    const foldRanges = new Map<number, number>();      // 行 → 结束行
    const foldProvider = (state: EditorState, lineStart: number,
                          lineEnd: number) => {
        const line = state.doc.lineAt(lineStart).number - 1;
        // ★ LSP 的 `foldingRange` 优先；没有就**兜底**（缩进块 / 跨行括号）——
        //   以前只有 LSP → 离线时 Ctrl+K Ctrl+0 / J / 1 / 2 全按不动 ✗
        const end = foldRanges.get(line) ?? fallbackRanges(state).get(line);
        if (end === undefined) return null;
        const target = state.doc.line(Math.min(end + 1, state.doc.lines));
        return { from: lineEnd, to: target.to };
    };
    const readOnlyCompartment = new Compartment();
    const diffCompartment = new Compartment();
    const languageCompartment = new Compartment();
    const lspCompartment = new Compartment();
    const languageKind = languageKindOf(spec.path);
    let editorMerge: EditorMergeBundle | null = null;
    let diffSeq = 0;
    // ★ 外观 / 行为选项（设置 → 编辑器 ✓ 2026-12-19）：一个 compartment
    //   就能在运行时换掉（行号 / 自动换行 / 括号闭合 / 缩进宽度 / 高亮当前行）✓
    const optionsCompartment = new Compartment();
    const keymapCompartment = new Compartment();
    const vimCompartment = new Compartment();
    const signatureCompartment = new Compartment();
    let keymapPreset: KeymapPreset = normalizeKeymapPreset(spec.keymap);
    let signatureTimer: number | undefined;
    let signatureSeq = 0;
    let lastDiagCount = -1;
    let lastDiagHash = '';
    let docVersion = 0;
    let diagAtVersion = -1;
    let diagWatchdog: number | undefined;
    let scheduleSignature = (typing: boolean): void => { void typing; };
    let triggerQuickFix = (): boolean => false;
    const options = normalizeEditorOptions(spec);
    const viewOptions = (value: Required<EditorOptions>): Extension[] => [
        value.lineNumbers
            ? [lineNumbers(), highlightActiveLineGutter()] : [],
        value.highlightLine ? highlightActiveLine() : [],
        value.wordWrap ? EditorView.lineWrapping : [],
        value.autoCloseBrackets ? closeBrackets() : [],
        EditorState.tabSize.of(value.tabSize),
        indentUnit.of(' '.repeat(value.tabSize)),
    ];
    /** 小地图（要 `view`，建好编辑器之后再挂 ✓） */
    let minimap: MinimapHandle | null = null;
    /** 键位方案：default = 当前键位；vscode 额外补 VS Code 高频键位 ✓ */
    const buildEditorKeymap = (preset: KeymapPreset): Extension => keymap.of([
                    {
                        key: 'Mod-s',
                        preventDefault: true,
                        run: () => {
                            spec.onSave?.();
                            return true;
                        },
                    },
                    {
                        key: 'F12',
                        preventDefault: true,
                        run: () => {
                            gotoDefinition();
                            return true;
                        },
                    },
                    {
                        // Shift+Alt+F：格式化（和「格式化」按钮同一个函数 ✓）
                        key: 'Shift-Alt-f',
                        preventDefault: true,
                        run: () => {
                            formatDocumentText();
                            return true;
                        },
                    },
                    // ★ VS Code 同款注释快捷键（用户要求 ✓）：
                    //   `Ctrl+K Ctrl+C` 注释选中行 / `Ctrl+/` 切换注释
                    { key: 'Mod-k Mod-c', run: toggleComment,
                      preventDefault: true },
                    { key: 'Mod-/', run: toggleComment,
                      preventDefault: true },
                    { key: 'Ctrl-/', run: toggleComment,
                      preventDefault: true },
                    { key: 'Ctrl-K Ctrl-C', run: toggleComment,
                      preventDefault: true },
                    // ★ VS Code 同款**按层级折叠**（用户 2026-12-19 给的键位表）：
                    //   `Ctrl+K Ctrl+0` 全部折叠 · `Ctrl+K Ctrl+J` 全部展开 ·
                    //   `Ctrl+K Ctrl+1..7` 折叠到第 N 层（保留前 N 层展开）✓
                    { key: 'Mod-k Mod-0', preventDefault: true,
                      run: () => { foldAll(view); return true; } },
                    { key: 'Ctrl-k Ctrl-0', preventDefault: true,
                      run: () => { foldAll(view); return true; } },
                    { key: 'Mod-k Mod-j', preventDefault: true,
                      run: () => { unfoldAll(view); return true; } },
                    { key: 'Ctrl-k Ctrl-j', preventDefault: true,
                      run: () => { unfoldAll(view); return true; } },
                    ...[1, 2, 3, 4, 5, 6, 7].map((level) => ({
                        key: `Mod-k Mod-${level}`,
                        preventDefault: true,
                        run: () => { foldToLevel(level); return true; },
                    })),
                    ...[1, 2, 3, 4, 5, 6, 7].map((level) => ({
                        key: `Ctrl-k Ctrl-${level}`,
                        preventDefault: true,
                        run: () => { foldToLevel(level); return true; },
                    })),
                    {
                        key: 'Mod-g',
                        preventDefault: true,
                        run: (target) => {
                            const active = document.activeElement as HTMLElement
                                | null;
                            if (active && typeof active.closest === 'function'
                                    && active.closest('.cm-search')) {
                                return false;
                            }
                            return gotoLine(target);
                        },
                    },
                    {
                        key: 'Mod-.',
                        preventDefault: true,
                        run: () => triggerQuickFix(),
                    },
                    ...closeBracketsKeymap,
                    indentWithTab,
                    ...completionKeymap,
                    ...defaultKeymap,
                    ...historyKeymap,
                    ...foldKeymap,
                    ...searchKeymap,
        ...(preset === 'vscode' ? [
            {
                key: 'Mod-h',
                preventDefault: true,
                run: openSearchPanel,
            },
            {
                key: 'F8',
                preventDefault: true,
                run: nextDiagnostic,
            },
            {
                key: 'Shift-F8',
                preventDefault: true,
                run: previousDiagnostic,
            },
        ] : []),
    ]);

    const view = new EditorView({
        parent: spec.parent,
        state: EditorState.create({
            doc: spec.value || '',
            extensions: [
                optionsCompartment.of(viewOptions(options)),
                highlightSpecialChars(),
                history(),
                foldGutter(),
                // ★ VS Code 风格多光标：Alt+点击加光标 / Alt+Shift+点击
                //   从当前光标行到点击行批量加光标（见下面的 mousedown）✓
                EditorState.allowMultipleSelections.of(true),
                EditorView.clickAddsSelectionRange.of(
                    (event) => event.altKey && event.button === 0),
                drawSelection(),
                dropCursor(),
                // Python 习惯：Enter / Tab 缩进 4 个空格（默认是 2 ✗）
                // ★ 只读（指标源码预览）：能选 / 能搜，不能改 ✓
                readOnlyCompartment.of(spec.readOnly
                    ? [EditorState.readOnly.of(true),
                       EditorView.editable.of(false)]
                    : []),
                diffCompartment.of([]),
                indentOnInput(),
                bracketMatching(),
                rectangularSelection(),
                // ★ 以前这里有 `crosshairCursor()` → 鼠标进编辑器变成**大十字**
                //   （用户实测：太抢眼、不像编辑器 ✗）。去掉后 CodeMirror 用
                //   默认的文本光标（同字号高度的「I」），矩形选择仍可用
                //   （`rectangularSelection()` 保留：Alt+拖拽 ✓）
                highlightSelectionMatches(),
                // ★ 搜索/替换面板放在编辑器**顶部**（工具栏下面），
                //   默认在底部会被状态栏挡住（用户实测 ✗）
                search({ top: true }),
                syntaxHighlighting(
                    solar ? SOLARIZED_LIGHT
                        : (dark ? VSCODE_DARK : VSCODE_LIGHT),
                    { fallback: true }),
                // 代码补全（Python 关键词 / numpy / pandas / minibt ✓）
                pythonLanguage.data.of({ autocomplete: pythonCompletions }),
                autocompletion({
                    activateOnTyping: true,
                    maxRenderedOptions: 40,
                    defaultKeymap: true,
                }),
                languageCompartment.of(languageOf(spec.path)),
                // 语法诊断的左侧标记（浪线由 LSP 的 setDiagnostics 画 ✓）
                lintGutter(),
                // 诊断 hover：显示消息 + 「快速修复」入口 ✓
                hoverTooltip((hoverView, pos) => {
                    let hit: {
                        severity: string; message: string;
                        from: number; to: number;
                    } | null = null;
                    forEachDiagnostic(hoverView.state,
                        (diag, from, to) => {
                            if (hit) return;
                            if (pos >= from && pos <= to) {
                                hit = {
                                    severity: String(diag.severity || 'error'),
                                    message: String(diag.message || ''),
                                    from, to,
                                };
                            }
                        });
                    if (!hit) return null;
                    const target = hit as {
                        severity: string; message: string;
                        from: number; to: number;
                    };
                    return {
                        pos: target.from,
                        end: target.to,
                        above: true,
                        create: () => {
                            const dom = document.createElement('div');
                            dom.className = 'cm-diagnostic-tooltip';
                            const text = document.createElement('div');
                            text.className = 'cm-diagnostic-message';
                            text.textContent = target.message;
                            const button = document.createElement('button');
                            button.type = 'button';
                            button.className = 'cm-diagnostic-fix';
                            button.textContent = t('editor.menu.quickFix', {
                                key: formatShortcutKeys('Ctrl+.'),
                            });
                            button.addEventListener('click', (event) => {
                                event.preventDefault();
                                event.stopPropagation();
                                triggerQuickFix();
                            });
                            dom.append(text, button);
                            return { dom };
                        },
                    };
                }),
                // ★ 断点栏（v1.3.7）：点一下打 / 取消断点 → 回调面板 ✓
                breakpointField,
                followFlashField,
                gutter({
                    class: 'cm-bp-gutter',
                    markers: (v) => v.state.field(breakpointField),
                    initialSpacer: () => breakpointMarker,
                    domEventHandlers: {
                        mousedown: (v, line) => {
                            const number = v.state.doc.lineAt(line.from)
                                .number - 1;
                            spec.onGutterClick?.(number);
                            return true;
                        },
                    },
                }),
                foldService.of(foldProvider),
                // Ctrl / Cmd + 点击：跳转定义（跨文件由面板打开 ✓）
                EditorView.domEventHandlers({
                    mousedown: (event) => {
                        // ★ Alt+Shift+左击：从当前主光标所在行到点击行，
                        //   每行在**点击列**放一个光标（VS Code 式多行光标）。
                        //   Alt+单击由 CodeMirror 的 clickAddsSelectionRange
                        //   + 矩形选择处理，只加一个光标；Alt+拖拽仍是矩形选择 ✓
                        if (event.altKey && event.shiftKey
                            && event.button === 0) {
                            const pos = view.posAtCoords({
                                x: event.clientX, y: event.clientY,
                            });
                            if (pos == null) return false;
                            const anchor = view.state.selection.main.head;
                            const anchorLine = view.state.doc.lineAt(anchor);
                            const targetLine = view.state.doc.lineAt(pos);
                            const column = pos - targetLine.from;
                            // 从主光标行朝点击行逐行加，最后加的是点击行 →
                            // 主光标 / 状态栏停在左击位置（向上框选也一致 ✓）
                            const step = targetLine.number >= anchorLine.number
                                ? 1 : -1;
                            let selection = view.state.selection;
                            for (let lineNo = anchorLine.number; ;
                                 lineNo += step) {
                                const line = view.state.doc.line(lineNo);
                                // 短行钳到行尾，避免光标跑到下一行 ✓
                                const at = Math.min(line.from + column,
                                                    line.to);
                                selection = selection.addRange(
                                    EditorSelection.cursor(at));
                                if (lineNo === targetLine.number) break;
                            }
                            view.dispatch({ selection,
                                            scrollIntoView: true });
                            view.focus();
                            return true;
                        }
                        if (!(event.ctrlKey || event.metaKey)) return false;
                        if (!client) return false;
                        event.preventDefault();
                        gotoDefinition();
                        return true;
                    },
                }),
                // 光标移动 → 状态栏（行 / 列 ✓）
                EditorView.updateListener.of((update) => {
                    if (!update.selectionSet && !update.docChanged) return;
                    const head = update.state.selection.main.head;
                    const line = update.state.doc.lineAt(head);
                    spec.onCursor?.(line.number, head - line.from + 1);
                }),
                lspCompartment.of([]),
                vimCompartment.of([]),
                signatureCompartment.of([]),
                keymapCompartment.of(buildEditorKeymap(
                    keymapPreset === 'vim' ? 'default' : keymapPreset)),
                placeholder(t('editor.placeholder', {
                    save: formatShortcutKeys('Ctrl+S', isMacPlatform()),
                })),
                EditorView.theme({
                    '&': {
                        height: '100%',
                        fontSize: '12.5px',
                        backgroundColor: editorBg,
                        color: editorText,
                    },
                    '.cm-scroller': {
                        fontFamily:
                            '"JetBrains Mono", "SF Mono", Menlo, Consolas, '
                            + '"Noto Sans Mono", "Noto Sans Mono CJK SC", '
                            + '"Microsoft YaHei", "PingFang SC", monospace',
                        lineHeight: '1.5',
                        backgroundColor: editorBg,
                    },
                    '.cm-gutters': {
                        backgroundColor: editorGutterBg,
                        color: editorMuted,
                        border: 'none',
                    },
                    // ★ 选中文本：`drawSelection()` 画的是
                    //   `.cm-selectionBackground` 图层，默认几乎透明 →
                    //   选中的字看着像没选中（用户实测 ✗）。这里给足对比度，
                    //   焦点内 / 失焦两种状态都设一遍 ✓
                    '.cm-selectionBackground, &.cm-focused .cm-selectionBackground':
                        {
                            backgroundColor: editorSelection,
                        },
                    '&.cm-focused > .cm-scroller > .cm-selectionLayer .cm-selectionBackground':
                        {
                            backgroundColor: editorSelectionFocus,
                        },
                    // 原生选区（输入框 / 未用 drawSelection 的场景）✓
                    '& ::selection': {
                        backgroundColor: editorNativeSelection,
                        color: 'inherit',
                    },
                    // 同词高亮（选中一个词时高亮其它出现处）稍微淡一点 ✓
                    '.cm-selectionMatch': {
                        backgroundColor: editorMatch,
                    },
                    '.cm-activeLine': {
                        backgroundColor: editorActiveLine,
                    },
                    '.cm-activeLineGutter': {
                        backgroundColor: editorActiveGutter,
                    },
                    '.cm-content': {
                        caretColor: tokensThemed ? tokens.accent : editorText,
                        color: editorText,
                    },
                    '.cm-diagnostic-error': {
                        borderLeft: '3px solid #ef5350',
                        paddingLeft: '4px',
                    },
                    // ★ 搜索 / 替换面板、输入框、按钮、补全浮层也跟随主题 ✓
                    '.cm-panels': {
                        backgroundColor: editorPanelBg,
                        color: editorText,
                        borderColor: editorBorder,
                    },
                    '.cm-panels.cm-panels-top': {
                        borderBottom: `1px solid ${editorBorder}`,
                    },
                    '.cm-panel.cm-search': {
                        backgroundColor: editorPanelBg,
                        color: editorText,
                    },
                    '.cm-textfield': {
                        backgroundColor: solar ? tokens.bg : editorBg,
                        color: editorText,
                        border: `1px solid ${editorBorder}`,
                    },
                    '.cm-button': {
                        backgroundImage: 'none',
                        backgroundColor: editorActiveLine,
                        color: editorText,
                        border: `1px solid ${editorBorder}`,
                    },
                    '.cm-searchMatch': {
                        backgroundColor: editorMatch,
                    },
                    '.cm-searchMatch.cm-searchMatch-selected': {
                        backgroundColor: solar
                            ? 'rgba(203, 75, 22, .26)'
                            : 'rgba(255, 152, 0, .30)',
                    },
                    '.cm-tooltip': {
                        backgroundColor: editorPanelBg,
                        color: editorText,
                        border: `1px solid ${editorBorder}`,
                    },
                    '.cm-tooltip-autocomplete > ul > li[aria-selected]': {
                        backgroundColor: editorActiveLine,
                        color: editorText,
                    },
                    '.cm-foldPlaceholder': {
                        backgroundColor: editorActiveLine,
                        border: `1px solid ${editorBorder}`,
                        color: editorMuted,
                    },
                    // ★ 断点栏（v1.3.7）：窄条 + 红点，跟 VS Code 一个观感 ✓
                    '.cm-bp-gutter': {
                        width: '12px', cursor: 'pointer',
                        backgroundColor: editorGutterBg,
                    },
                    '.cm-bp-gutter .cm-bp-dot': {
                        color: '#e5534b', fontSize: '10px', lineHeight: '1',
                    },
                    // ★ 小地图（2026-12-19）：开着的时候正文右边留 80px ✓
                    '&.cm-minimap-on .cm-scroller': {
                        paddingRight: `${MINIMAP_WIDTH + 6}px`,
                    },
                    '.cm-minimap': {
                        position: 'absolute', top: '0', right: '0',
                        width: `${MINIMAP_WIDTH}px`, height: '100%',
                        display: 'none', overflow: 'hidden',
                        cursor: 'pointer', zIndex: '3',
                        backgroundColor: editorGutterBg,
                        borderLeft: `1px solid ${editorBorder}`,
                    },
                    '.cm-minimap-viewport': {
                        position: 'absolute', left: '0', right: '0', top: '0',
                        minHeight: '10px', pointerEvents: 'none',
                        border: '1px solid', borderRadius: '2px',
                    },
                }, { dark }),
                EditorView.updateListener.of((update) => {
                    if (update.docChanged) {
                        docVersion += 1;
                        quickFixCache.clear();
                        // 诊断看门狗：文档变了但 9s 内没有新诊断 → 提示降级 ✓
                        if (diagWatchdog !== undefined) {
                            window.clearTimeout(diagWatchdog);
                        }
                        const watchVersion = docVersion;
                        diagWatchdog = window.setTimeout(() => {
                            diagWatchdog = undefined;
                            if (watchVersion !== docVersion) return;
                            if (diagAtVersion === docVersion) return;
                            if (!client) return;
                            spec.onNotify?.(t('editor.lsp.diagTimeout'));
                        }, 9000) as unknown as number;
                        spec.onChange?.(update.state.doc.toString());
                        scheduleSignature(true);
                    }
                    // ★ 小地图跟着重画（文档 / 视口变了 ✓）
                    if (update.docChanged || update.viewportChanged) {
                        minimap?.onUpdate();
                    }
                    // ★ 诊断数量 / 内容摘要（问题面板徽标 + 超时判定）✓
                    let count = 0;
                    let hash = 5381;
                    forEachDiagnostic(update.state, (diag, from, to) => {
                        count += 1;
                        const text = `${from}:${to}:${diag.severity}:${diag.message}`;
                        for (let i = 0; i < text.length; i += 1) {
                            hash = ((hash * 33) ^ text.charCodeAt(i)) >>> 0;
                        }
                    });
                    const hashText = `${count}:${hash}`;
                    if (hashText !== lastDiagHash) {
                        lastDiagHash = hashText;
                        diagAtVersion = docVersion;
                    }
                    if (count !== lastDiagCount) {
                        lastDiagCount = count;
                        spec.onDiagnostics?.(count);
                    }
                }),
            ],
        }),
    });
    minimap = createMinimap(view, {
        enabled: options.minimap,
        barColor: tokensThemed ? tokens.scrollbar
            : (dark ? 'rgba(190, 198, 210, 0.42)'
                : 'rgba(72, 82, 98, 0.42)'),
        viewportColor: solar ? 'rgba(38, 139, 210, .16)'
            : (dark ? 'rgba(120, 150, 200, .18)'
                : 'rgba(60, 90, 150, .14)'),
        bg: editorGutterBg,
        border: editorBorder,
    });
    view.dom.classList.toggle('cm-minimap-on', options.minimap);
    if (languageKind === 'markdown' || languageKind === 'json') {
        void loadEditorLangs().then((langs) => {
            try {
                const extension = languageKind === 'markdown'
                    ? langs.markdown() : langs.json();
                view.dispatch({
                    effects: languageCompartment.reconfigure(extension),
                });
            } catch { /* 语言包失败不影响编辑 */ }
        }).catch(() => undefined);
    }

    const lspRequest = (target: unknown, method: string,
                        params: Record<string, unknown>): Promise<unknown> => {
        if (!lspModule) return Promise.reject(new Error(t('editor.lsp.notLoaded')));
        return lspModule.request(target, method, params);
    };

    /** 跳到定义：同文件直接跳；别的文件交给面板打开 ✓ */
    const gotoDefinition = () => {
        if (!client) return;
        const head = view.state.selection.main.head;
        const line = view.state.doc.lineAt(head);
        const character = head - line.from;
        lspRequest(client, 'textDocument/definition', {
            textDocument: { uri: documentUri },
            position: { line: line.number - 1, character },
        }).then((result) => {
            const list = (Array.isArray(result) ? result : [result])
                .filter(Boolean) as Array<Record<string, any>>;
            const first = list[0];
            if (!first) return;
            const uri = String(first.uri || '');
            const start = ((first.range || {}).start || {}).line;
            const target = typeof start === 'number' ? start : 0;
            if (!uri || uri === documentUri) {
                jumpTo(target);
                return;
            }
            const path = uri.replace(/^file:\/\//, '')
                .replace(/^\/([A-Za-z]:)/, '$1');
            spec.onOpenLocation?.(path, target);
        }).catch(() => undefined);
    };

    /**
     * 签名帮助（jedi `textDocument/signatureHelp`）✓ 2026-12-24
     *
     * 输入 `(` 或 `,` 且光标在未闭合的调用里时请求；结果显示为
     * CodeMirror tooltip（showTooltip 用 compartment 动态 reconfigure，
     * 不需要额外依赖 ✓）。`Esc` / 离开调用后自动隐藏。
     */
    const clearSignature = (): void => {
        signatureSeq += 1;
        if (signatureTimer !== undefined) {
            window.clearTimeout(signatureTimer);
            signatureTimer = undefined;
        }
        try {
            view.dispatch({
                effects: signatureCompartment.reconfigure([]),
            });
        } catch { /* 视图已销毁 */ }
    };

    const showSignature = (
        signatures: Array<{ label: string; params: string[]; doc: string }>,
        activeSignature: number,
        activeParam: number,
    ): void => {
        const pos = view.state.selection.main.head;
        const dom = document.createElement('div');
        dom.className = 'cm-signature-tooltip';
        signatures.forEach((sig, index) => {
            const item = document.createElement('div');
            item.className = 'cm-signature-item'
                + (index === activeSignature ? ' active' : '');
            const head = document.createElement('div');
            head.className = 'cm-signature-label';
            head.textContent = sig.label;
            item.appendChild(head);
            if (sig.params.length) {
                const list = document.createElement('div');
                list.className = 'cm-signature-params';
                sig.params.forEach((param, paramIndex) => {
                    if (paramIndex) list.appendChild(document.createTextNode(', '));
                    const span = document.createElement('span');
                    span.className = 'cm-signature-param'
                        + (index === activeSignature
                            && paramIndex === activeParam ? ' active' : '');
                    span.textContent = param;
                    list.appendChild(span);
                });
                item.appendChild(list);
            }
            if (index === activeSignature && sig.doc) {
                const info = document.createElement('div');
                info.className = 'cm-signature-doc';
                info.textContent = sig.doc.length > 400
                    ? `${sig.doc.slice(0, 400)}…` : sig.doc;
                item.appendChild(info);
            }
            dom.appendChild(item);
        });
        if (signatures.length > 1) {
            const counter = document.createElement('div');
            counter.className = 'cm-signature-counter';
            counter.textContent = `${activeSignature + 1}/${signatures.length}`;
            dom.appendChild(counter);
        }
        view.dispatch({
            effects: signatureCompartment.reconfigure(showTooltip.of({
                pos, above: true,
                create: () => ({ dom }),
            })),
        });
    };

    const requestSignature = (): void => {
        if (!client) return;
        const seq = ++signatureSeq;
        const version = docVersion;
        const head = view.state.selection.main.head;
        const line = view.state.doc.lineAt(head);
        const character = head - line.from;
        lspRequest(client, 'textDocument/signatureHelp', {
            textDocument: { uri: documentUri },
            position: { line: line.number - 1, character },
        }).then((result) => {
            if (seq !== signatureSeq || version !== docVersion) return;
            const data = (result || {}) as Record<string, unknown>;
            const signaturesRaw = Array.isArray(data.signatures)
                ? data.signatures as Array<Record<string, unknown>> : [];
            if (!signaturesRaw.length) { clearSignature(); return; }
            const activeSig = Math.max(0, Math.min(signaturesRaw.length - 1,
                Number(data.activeSignature) || 0));
            const signatures = signaturesRaw.map((sig) => {
                const params = Array.isArray(sig.parameters)
                    ? (sig.parameters as Array<Record<string, unknown>>)
                        .map((item) => String(item.label || '')) : [];
                let doc = '';
                const documentation = sig.documentation;
                if (typeof documentation === 'string') doc = documentation;
                else if (documentation && typeof documentation === 'object') {
                    doc = String((documentation as { value?: unknown }).value
                        || '');
                }
                return { label: String(sig.label || ''), params, doc };
            });
            showSignature(signatures, activeSig,
                Number(data.activeParameter) || 0);
        }).catch(() => {
            if (seq === signatureSeq) clearSignature();
        });
    };

    const insideCall = (): boolean => {
        const head = view.state.selection.main.head;
        const line = view.state.doc.lineAt(head);
        let depth = 0;
        for (let index = head - line.from - 1; index >= 0; index -= 1) {
            const ch = line.text[index];
            if (ch === ')' || ch === ']' || ch === '}') depth += 1;
            else if (ch === '(' || ch === '[' || ch === '{') {
                if (depth === 0) return ch === '(';
                depth -= 1;
            } else if (ch === '#') {
                break;
            }
        }
        return false;
    };

    scheduleSignature = (typing: boolean): void => {
        const head = view.state.selection.main.head;
        const before = view.state.sliceDoc(Math.max(0, head - 2), head);
        const last = before.slice(-1);
        if (last === ')' || last === ']' || last === '}') {
            clearSignature();
            return;
        }
        if (!insideCall()) return;
        if (signatureTimer !== undefined) window.clearTimeout(signatureTimer);
        signatureTimer = window.setTimeout(() => {
            signatureTimer = undefined;
            if (!typing || insideCall()) requestSignature();
        }, 160);
    };

    // 文档变了就刷新折叠范围（防抖 500ms ✓）
    let foldTimer: number | undefined;
    const refreshFolds = () => {
        if (!client) return;
        if (foldTimer !== undefined) window.clearTimeout(foldTimer);
        foldTimer = window.setTimeout(() => {
            lspRequest(client, 'textDocument/foldingRange',
                       { textDocument: { uri: documentUri } })
                .then((ranges: unknown) => {
                    foldRanges.clear();
                    for (const item of (ranges || []) as Array<
                        { startLine: number; endLine: number }>) {
                        const start = Number(item.startLine);
                        const end = Number(item.endLine);
                        if (Number.isFinite(start) && Number.isFinite(end)
                            && end > start) {
                            foldRanges.set(start, end);
                        }
                    }
                    view.dispatch({});
                })
                .catch(() => undefined);
        }, 500);
    };
    window.setTimeout(refreshFolds, 800);
    if (canLsp) {
        lspLoading = loadEditorLsp();
        void lspLoading.then((mod) => {
            lspModule = mod;
            const created = mod.createClient({ ...spec, t });
            client = created;
            if (!created) return;
            try {
                const extensions = mod.extensions({ ...spec, t }, created);
                view.dispatch({ effects: lspCompartment.reconfigure(extensions) });
                refreshFolds();
            } catch (error) {
                spec.onLspStatus?.(
                    t('editor.lsp.mountFailed', { error: String(error) }), 'error');
            }
        }).catch((error) => {
            spec.onLspStatus?.(t('editor.lsp.loadFailed', { error: String(error) }), 'error');
        });
    }

    // ---- 快速修复 / codeAction（2026-12-24）----
    let quickFixMenu: HTMLElement | null = null;
    let quickFixClose: ((event: Event) => void) | null = null;
    let quickFixSeq = 0;
    const quickFixCache = new Map<string, Array<Record<string, unknown>>>();

    const closeQuickFixMenu = (): void => {
        if (quickFixMenu) {
            try { quickFixMenu.remove(); } catch { /* ignore */ }
            quickFixMenu = null;
        }
        if (quickFixClose) {
            document.removeEventListener('mousedown', quickFixClose, true);
            document.removeEventListener('keydown', quickFixClose, true);
            quickFixClose = null;
        }
    };

    const lspDiagnosticsAtCursor = (): Array<Record<string, unknown>> => {
        const head = view.state.selection.main.head;
        const line = view.state.doc.lineAt(head);
        const out: Array<Record<string, unknown>> = [];
        forEachDiagnostic(view.state, (diagnostic, from, to) => {
            const startLine = view.state.doc.lineAt(
                Math.max(0, Math.min(from, view.state.doc.length)));
            const endLine = view.state.doc.lineAt(
                Math.max(0, Math.min(to, view.state.doc.length)));
            // 只把光标所在行附近的诊断交给后端（和 VS Code 一致 ✓）
            if (line.number < startLine.number - 1
                    || line.number > endLine.number + 1) return;
            const severity = diagnostic.severity === 'warning' ? 2
                : (diagnostic.severity === 'info' ? 3 : 1);
            out.push({
                range: {
                    start: { line: startLine.number - 1,
                             character: from - startLine.from },
                    end: { line: endLine.number - 1,
                           character: to - endLine.from },
                },
                severity,
                source: String(diagnostic.source || 'minibt'),
                code: (diagnostic as unknown as { code?: unknown }).code || '',
                message: String(diagnostic.message || ''),
            });
        });
        return out;
    };

    const applyLspEdits = (edits: Array<Record<string, unknown>>): number => {
        const spans = edits.map((item) => {
            const range = (item.range || {}) as Record<
                string, Record<string, number>>;
            const start = range.start || {};
            const end = range.end || {};
            const fromLine = view.state.doc.line(Math.max(1, Math.min(
                view.state.doc.lines, Number(start.line || 0) + 1)));
            const toLine = view.state.doc.line(Math.max(1, Math.min(
                view.state.doc.lines, Number(end.line || 0) + 1)));
            const from = Math.min(fromLine.to, fromLine.from
                + Math.max(0, Number(start.character || 0)));
            const to = Math.min(toLine.to, toLine.from
                + Math.max(0, Number(end.character || 0)));
            return {
                from, to: Math.max(from, to),
                insert: String(item.newText ?? ''),
            };
        }).sort((a, b) => b.from - a.from || b.to - a.to);
        if (!spans.length) return 0;
        // 拒绝重叠 / 反向区间，避免把文档改坏（服务端异常数据兜底 ✓）
        let lastFrom = view.state.doc.length + 1;
        for (const span of spans) {
            if (span.to < span.from || span.to > lastFrom) {
                throw new Error(t('editor.rename.errorOverlap'));
            }
            lastFrom = span.from;
        }
        view.dispatch({ changes: spans });
        view.focus();
        return spans.length;
    };

    const showQuickFixMenu = async (): Promise<boolean> => {
        closeQuickFixMenu();
        if (!client) {
            spec.onNotify?.(t('editor.quickfix.noLsp'));
            return false;
        }
        const head = view.state.selection.main.head;
        const line = view.state.doc.lineAt(head);
        const diagnostics = lspDiagnosticsAtCursor();
        const cacheKey = `${docVersion}:${line.number}`;
        const seq = ++quickFixSeq;
        try {
            let actions: Array<Record<string, unknown>>;
            const cached = quickFixCache.get(cacheKey);
            if (cached) {
                actions = cached;
            } else {
                const result = await lspRequest(client, 'textDocument/codeAction', {
                    textDocument: { uri: documentUri },
                    range: {
                        start: { line: line.number - 1, character: 0 },
                        end: { line: line.number - 1,
                               character: line.length },
                    },
                    context: { diagnostics, only: ['quickfix', 'source.fixAll'] },
                });
                if (seq !== quickFixSeq) return false;
                actions = (Array.isArray(result) ? result : [])
                    .filter((item): item is Record<string, unknown> =>
                        !!item && typeof item === 'object');
                quickFixCache.set(cacheKey, actions);
            }
            if (!actions.length) {
                spec.onNotify?.(t('editor.quickfix.none'));
                return false;
            }
            const menu = document.createElement('div');
            menu.className = 'cm-quickfix-menu';
            menu.setAttribute('role', 'menu');
            menu.setAttribute('aria-label', 'Quick Fix');
            const title = document.createElement('div');
            title.className = 'cm-quickfix-title';
            title.textContent = t('editor.quickfix.title');
            menu.appendChild(title);
            for (const action of actions) {
                const button = document.createElement('button');
                button.type = 'button';
                button.className = 'cm-quickfix-item';
                button.setAttribute('role', 'menuitem');
                button.textContent = String(action.title || 'Fix');
                button.addEventListener('click', (event) => {
                    event.preventDefault();
                    event.stopPropagation();
                    const edit = (action.edit || {}) as Record<string, unknown>;
                    const changes = (edit.changes || {}) as Record<
                        string, Array<Record<string, unknown>>>;
                    const edits = changes[documentUri] || [];
                    try {
                        const changed = applyLspEdits(edits);
                        closeQuickFixMenu();
            if (diagWatchdog !== undefined) {
                window.clearTimeout(diagWatchdog);
                diagWatchdog = undefined;
            }
                        spec.onNotify?.(changed
                            ? t('editor.quickfix.applied', {
                            title: String(action.title || t('editor.quickfix.title')),
                        })
                            : t('editor.quickfix.noChange'));
                    } catch (error) {
                        closeQuickFixMenu();
                        spec.onNotify?.(
                            t('editor.quickfix.invalid', { error: String(error) }));
                    }
                });
                menu.appendChild(button);
            }
            const coords = view.coordsAtPos(head);
            const box = view.dom.getBoundingClientRect();
            const left = Math.max(8, Math.min(
                window.innerWidth - 300,
                (coords?.left || box.left + 40)));
            const top = Math.min(window.innerHeight - 40,
                (coords?.bottom || box.top + 40) + 4);
            menu.style.position = 'fixed';
            menu.style.left = `${left}px`;
            menu.style.top = `${top}px`;
            menu.style.zIndex = '80';
            document.body.appendChild(menu);
            quickFixMenu = menu;
            quickFixClose = (event: Event) => {
                if (event.type === 'keydown') {
                    if ((event as KeyboardEvent).key !== 'Escape') return;
                } else if (quickFixMenu
                    && event.target instanceof Node
                    && quickFixMenu.contains(event.target)) {
                    return;
                }
                closeQuickFixMenu();
            };
            document.addEventListener('mousedown', quickFixClose, true);
            document.addEventListener('keydown', quickFixClose, true);
            const first = menu.querySelector('button');
            try { (first as HTMLButtonElement | null)?.focus(); }
            catch { /* ignore */ }
            return true;
        } catch (error) {
            spec.onNotify?.(t('editor.quickfix.failed', {
                error: String(error),
            }));
            return false;
        }
    };
    triggerQuickFix = (): boolean => {
        void showQuickFixMenu();
        return true;
    };

    // ---- Vim 模式（可选懒加载，默认关闭 ✓ 2026-12-24）----
    const applyKeymapPreset = async (preset: KeymapPreset): Promise<void> => {
        const next = normalizeKeymapPreset(preset);
        keymapPreset = next;
        try {
            if (next === 'vim') {
                const mod = await loadEditorVim();
                if (keymapPreset !== 'vim') return;
                view.dispatch({
                    effects: [
                        vimCompartment.reconfigure(mod.vimExtension({
                            onSave: () => spec.onSave?.(),
                        })),
                        keymapCompartment.reconfigure(
                            buildEditorKeymap('default')),
                    ],
                });
                spec.onNotify?.(t('editor.vim.enabled'));
            } else {
                view.dispatch({
                    effects: [
                        vimCompartment.reconfigure([]),
                        keymapCompartment.reconfigure(
                            buildEditorKeymap(next)),
                    ],
                });
            }
        } catch (error) {
            if (next !== 'vim' || keymapPreset !== 'vim') return;
            keymapPreset = 'default';
            view.dispatch({
                effects: [
                    vimCompartment.reconfigure([]),
                    keymapCompartment.reconfigure(buildEditorKeymap('default')),
                ],
            });
            spec.onNotify?.(
                t('editor.vim.loadFailed', { error: String(error) }));
        }
    };
    if (keymapPreset === 'vim') void applyKeymapPreset('vim');

    let followTimer: number | undefined;
    return {
        getValue: () => view.state.doc.toString(),
        getSelection: () => {
            const range = view.state.selection.main;
            return view.state.sliceDoc(range.from, range.to);
        },
        insert: (text: string) => {
            const range = view.state.selection.main;
            view.dispatch({
                changes: { from: range.from, to: range.to, insert: text },
                selection: { anchor: range.from + text.length },
            });
            view.focus();
        },
        selectAll: () => {
            view.dispatch({
                selection: { anchor: 0, head: view.state.doc.length },
            });
            view.focus();
        },
        outline: async () => {
            if (!client) return [];
            try {
                const symbols = await lspRequest(
                    client, 'textDocument/documentSymbol',
                    { textDocument: { uri: documentUri } }) as Array<Record<
                    string, any>>;
                const flatten = (items: Array<Record<string, any>>,
                                 depth: number): Array<{
                                     name: string; kind: number;
                                     line: number; depth: number;
                                 }> => {
                    const out: Array<{ name: string; kind: number;
                                       line: number; depth: number }> = [];
                    for (const item of items || []) {
                        const start = ((item.range || {}).start || {}).line;
                        if (typeof start !== 'number') continue;
                        out.push({
                            name: String(item.name || ''),
                            kind: Number(item.kind) || 0,
                            depth: Number(item.depth ?? depth) || 0,
                            line: start,
                        });
                        if (Array.isArray(item.children)) {
                            out.push(...flatten(item.children, depth + 1));
                        }
                    }
                    return out;
                };
                return flatten(symbols, 0);
            } catch {
                return [];
            }
        },
        format: () => formatDocumentText(),
        searchSymbols: async (query: string) => {
            if (!client) return [];
            try {
                const items = await lspRequest(client, 'workspace/symbol',
                                               { query }) as Array<Record<
                    string, any>>;
                return (items || []).map((item) => {
                    const uri = String(((item.location || {}).uri) || '');
                    const start = (((item.location || {}).range || {})
                        .start || {}).line;
                    return {
                        name: String(item.name || ''),
                        kind: Number(item.kind) || 0,
                        path: uri.replace(/^file:\/\//, ''),
                        line: typeof start === 'number' ? start : 0,
                    };
                });
            } catch {
                return [];
            }
        },
        jumpToLine: (line: number) => jumpTo(line),
        showDiff: (original: string, interactive = false) => {
            const token = ++diffSeq;
            const mergeControls = interactive
                ? ((type: 'reject' | 'accept',
                    action: (event: MouseEvent) => void) => {
                    const button = document.createElement('button');
                    button.type = 'button';
                    button.name = type;
                    button.textContent = type === 'accept'
                        ? t('editor.diff.accept') : t('editor.diff.reject');
                    button.title = type === 'accept'
                        ? t('editor.diff.acceptTitle') : t('editor.diff.rejectTitle');
                    button.addEventListener('click', (event) => {
                        event.preventDefault();
                        event.stopPropagation();
                        action(event);
                    });
                    return button;
                })
                : false;
            const options = {
                original: String(original ?? ''),
                highlightChanges: true,
                gutter: true,
                syntaxHighlightDeletions: false,
                allowInlineDiffs: true,
                mergeControls,
                collapseUnchanged: {margin: 2, minSize: 4},
            };
            const apply = (mod: EditorMergeBundle): void => {
                if (token !== diffSeq) return;
                view.dispatch({
                    effects: [
                        readOnlyCompartment.reconfigure([
                            EditorState.readOnly.of(true),
                            EditorView.editable.of(false),
                        ]),
                        diffCompartment.reconfigure(
                            mod.unifiedMergeView(options)),
                    ],
                });
            };
            if (editorMerge) {
                apply(editorMerge);
                return;
            }
            void loadEditorMerge().then((mod) => {
                editorMerge = mod;
                apply(mod);
            }).catch(() => undefined);
        },
        clearDiff: () => {
            diffSeq += 1;
            view.dispatch({
                effects: [
                    diffCompartment.reconfigure([]),
                    readOnlyCompartment.reconfigure(spec.readOnly
                        ? [EditorState.readOnly.of(true),
                           EditorView.editable.of(false)]
                        : []),
                ],
            });
        },
        revealLocation: (opts) => {
            const doc = view.state.doc;
            const rawLine = Math.max(0, Math.floor(Number(opts?.line) || 0));
            const start = doc.line(Math.max(1, Math.min(doc.lines,
                rawLine + 1)));
            const endLineRaw = Number(opts?.endLine);
            const endLine = doc.line(Math.max(1, Math.min(doc.lines,
                (Number.isFinite(endLineRaw) ? Math.floor(endLineRaw) : rawLine)
                + 1)));
            const fromCol = Math.max(0, Math.floor(Number(opts?.column) || 0));
            const endCol = Number(opts?.endColumn);
            const from = Math.min(start.to, start.from + fromCol);
            const to = Math.min(endLine.to, endLine.from
                + (Number.isFinite(endCol) ? Math.floor(endCol) : fromCol));
            if (followTimer !== undefined) {
                window.clearTimeout(followTimer);
            }
            view.dispatch({
                effects: [
                    EditorView.scrollIntoView(start.from, {y: 'center'}),
                    setFollowFlashEffect.of({
                        from, to: Math.max(from, to),
                        lineFrom: start.from, lineTo: Math.max(start.from, endLine.from),
                    }),
                ],
            });
            followTimer = window.setTimeout(() => {
                followTimer = undefined;
                try { view.dispatch({ effects: setFollowFlashEffect.of(null) }); }
                catch { /* 视图已销毁 */ }
            }, 1800);
        },
        setValue: (text: string) => {
            // 保存 / 格式化后替换全文时保留当前滚动位置和大致光标位置；
            // 否则 CodeMirror 的整篇 replace 会把视口拉回第 1 行（用户实测 ✗）。
            const selection = view.state.selection.main;
            const scrollTop = view.scrollDOM.scrollTop;
            const anchor = Math.min(selection.anchor, text.length);
            const head = Math.min(selection.head, text.length);
            view.dispatch({
                changes: { from: 0, to: view.state.doc.length, insert: text },
                selection: { anchor, head },
            });
            view.scrollDOM.scrollTop = scrollTop;
        },
        focus: () => view.focus(),
        // ---- v1.3.7 ----
        setBreakpoints: (lines: number[]) => {
            view.dispatch({ effects: setBreakpointsEffect.of(lines || []) });
        },
        setFontSize: (px: number) => {
            const size = Math.max(9, Math.min(28, Number(px) || 12.5));
            view.dom.style.fontSize = `${size}px`;
        },
        getSelectionRange: () => {
            const range = view.state.selection.main;
            return {
                from: range.from, to: range.to,
                text: view.state.sliceDoc(range.from, range.to),
            };
        },
        replaceSelection: (text: string) => {
            const range = view.state.selection.main;
            view.dispatch({
                changes: { from: range.from, to: range.to, insert: text },
                selection: { anchor: range.from + text.length },
            });
            view.focus();
        },
        renameSymbolPreview: async (newName: string) => {
            const empty = {
                ok: false, total: 0, currentPath: spec.path || '',
                files: [], error: '',
            };
            if (!client) {
                return { ...empty,
                         error: t('editor.rename.errorUnsupported') };
            }
            if (!String(newName || '').trim()) {
                return { ...empty, error: t('editor.rename.errorEmpty') };
            }
            const head = view.state.selection.main.head;
            const line = view.state.doc.lineAt(head);
            try {
                const result = await lspRequest(client, 'textDocument/rename', {
                    textDocument: { uri: documentUri },
                    position: { line: line.number - 1,
                                character: head - line.from },
                    newName: String(newName),
                }) as Record<string, unknown> | null;
                const rawChanges = ((result || {}).changes || {}) as Record<
                    string, Array<Record<string, unknown>>>;
                const rawPreview = ((result || {}).preview || {}) as Record<
                    string, Record<string, string>>;
                const rawFingerprints = ((result || {}).fingerprints
                    || {}) as Record<string, Record<string, unknown>>;
                const toPath = (uri: string) => uri.replace(/^file:\/\//, '')
                    .replace(/^\/([A-Za-z]:)/, '$1');
                const currentAbs = String(spec.path || '')
                    .replace(/\\/g, '/').toLowerCase();
                const files = Object.keys(rawChanges)
                    .filter((uri) => Array.isArray(rawChanges[uri])
                        && rawChanges[uri].length)
                    .map((uri) => {
                        const edits = rawChanges[uri];
                        const path = toPath(uri);
                        const norm = path.replace(/\\/g, '/').toLowerCase();
                        const lines = Array.from(new Set(edits.map((item) => {
                            const range = (item.range || {}) as Record<
                                string, Record<string, number>>;
                            return Number(((range.start || {}).line) || 0) + 1;
                        }))).sort((a, b) => a - b);
                        const previewMap = rawPreview[uri] || {};
                        const snippets = lines.slice(0, 8).map((line) => ({
                            line,
                            text: String(previewMap[String(line - 1)]
                                ?? previewMap[String(line)] ?? ''),
                        })).filter((item) => item.text);
                        return {
                            path, uri, edits, count: edits.length, lines,
                            snippets,
                            fingerprint: rawFingerprints[uri] || null,
                            isCurrent: !!currentAbs && norm === currentAbs,
                        };
                    })
                    .sort((a, b) => (Number(b.isCurrent) - Number(a.isCurrent))
                        || a.path.localeCompare(b.path));
                if (!files.length) {
                    return { ...empty, error: t('editor.rename.errorNoSymbol') };
                }
                const total = files.reduce((sum, item) => sum + item.count, 0);
                return {
                    ok: true, total, currentPath: spec.path || '',
                    files, error: '',
                };
            } catch (error) {
                return { ...empty,
                         error: String((error as Error).message || error) };
            }
        },
        applyEdits: (edits) => applyLspEdits(edits || []),
        renameSymbol: async (newName: string) => {
            const preview = await (async () => {
                if (!client) {
                    return { ok: false, changed: 0, others: [],
                             error: t('editor.rename.errorUnsupported') };
                }
                if (!String(newName || '').trim()) {
                    return { ok: false, changed: 0, others: [],
                             error: t('名字为空') };
                }
                const head = view.state.selection.main.head;
                const line = view.state.doc.lineAt(head);
                try {
                    const result = await lspRequest(
                        client, 'textDocument/rename', {
                            textDocument: { uri: documentUri },
                            position: { line: line.number - 1,
                                        character: head - line.from },
                            newName: String(newName),
                        }) as Record<string, unknown> | null;
                    const changes = ((result || {}).changes || {}) as Record<
                        string, Array<Record<string, unknown>>>;
                    const edits = changes[documentUri] || [];
                    const others = Object.keys(changes)
                        .filter((key) => key !== documentUri);
                    const changed = applyLspEdits(edits);
                    if (changed) view.focus();
                    return { ok: changed > 0, changed, others,
                             error: changed ? '' : t('editor.rename.errorNoSymbol') };
                } catch (error) {
                    return { ok: false, changed: 0, others: [],
                             error: String((error as Error).message
                                          || error) };
                }
            })();
            return preview;
        },
        findReferences: async () => {
            if (!client) return [];
            const head = view.state.selection.main.head;
            const line = view.state.doc.lineAt(head);
            try {
                const items = await lspRequest(
                    client, 'textDocument/references', {
                        textDocument: { uri: documentUri },
                        position: { line: line.number - 1,
                                    character: head - line.from },
                        context: { includeDeclaration: true },
                    }) as Array<Record<string, unknown>>;
                const word = view.state.sliceDoc(
                    view.state.wordAt(head)?.from ?? head,
                    view.state.wordAt(head)?.to ?? head) || '';
                return (items || []).map((item) => {
                    const uri = String(item.uri || '');
                    const start = ((item.range || {}) as Record<
                        string, Record<string, number>>).start || {};
                    return {
                        path: uri.replace(/^file:\/\//, '')
                            .replace(/^\/([A-Za-z]:)/, '$1'),
                        line: Number(start.line) || 0,
                        name: word,
                    };
                });
            } catch {
                return [];
            }
        },
        // ---- 2026-12-19：外观选项 / 折叠 / 小地图 ----
        setEditorOptions: (next: EditorOptions) => {
            const merged = normalizeEditorOptions({ ...options, ...next });
            const wrapChanged = merged.wordWrap !== options.wordWrap
                || merged.lineNumbers !== options.lineNumbers
                || merged.highlightLine !== options.highlightLine
                || merged.autoCloseBrackets !== options.autoCloseBrackets
                || merged.tabSize !== options.tabSize;
            Object.assign(options, merged);
            if (wrapChanged) {
                view.dispatch({
                    effects: optionsCompartment.reconfigure(
                        viewOptions(options)),
                });
            }
            minimap?.setEnabled(merged.minimap);
        },
        getDiagnostics: () => {
            const rows: Array<{
                line: number; column: number; severity: string; message: string;
            }> = [];
            forEachDiagnostic(view.state, (diagnostic, from) => {
                const at = Math.max(0, Math.min(from, view.state.doc.length));
                const line = view.state.doc.lineAt(at);
                rows.push({
                    line: line.number - 1,
                    column: from - line.from,
                    severity: String(diagnostic.severity || 'error'),
                    message: String(diagnostic.message || ''),
                });
            });
            return rows.sort((a, b) => a.line - b.line
                || a.column - b.column);
        },
        setKeymapPreset: (preset: KeymapPreset) => {
            void applyKeymapPreset(preset);
        },
        quickFix: () => showQuickFixMenu(),
        foldToLevel: (level: number) => {
            foldToLevel(Math.max(0, Math.floor(Number(level) || 0)));
        },
        foldEverything: () => {
            foldAll(view);
        },
        unfoldEverything: () => {
            unfoldAll(view);
        },
        destroy: () => {
            if (followTimer !== undefined) {
                window.clearTimeout(followTimer);
                followTimer = undefined;
            }
            if (signatureTimer !== undefined) {
                window.clearTimeout(signatureTimer);
                signatureTimer = undefined;
            }
            closeQuickFixMenu();
            try {
                view.destroy();
            } catch {
                /* ignore */
            }
        },
    };
}

/** 语言包 chunk 复用的 CodeMirror 运行时（必须同一实例 ✓） */
Object.assign(window as unknown as Record<string, unknown>, {
    __DeskEdState: cmState,
    __DeskEdView: cmView,
    __DeskEdLanguage: cmLanguage,
    __DeskEdAutocomplete: cmAutocomplete,
    __DeskEdLint: cmLint,
    __DeskEdCommands: cmCommands,
    __DeskEdSearch: cmSearch,
    __DeskEdLezerCommon: lezerCommon,
    __DeskEdLezerHighlight: lezerHighlight,
    __DeskEdLezerLr: lezerLr,
});

/** 给 `code-editor.ts` 用的全局入口 ✓ */
(window as unknown as { DeskCodeEditor?: unknown }).DeskCodeEditor = {
    ready: true, mount,
};
