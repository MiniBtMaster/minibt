/**
 * EditorPanel —— 「代码」页签（资源管理器 + CodeMirror ✓）
 *
 * 结构（`tradingview/vscode资源管理器.png`）：
 *
 *   ┌ 工具栏：打开目录 / 新建▾ / 保存 / 语法检查 / 格式化 / 加到图表 / 删除 /
 *   │        刷新 / 刷新指标策略  … 打开的标签页                    ┐
 *   ├─────────────┬─────────────────────────────────────────────────┤
 *   │ 资源管理器   │ CodeMirror（Python 高亮，右键菜单 ✓）            │
 *   │ ▾ my_root    │                                                 │
 *   │   ▸ sub      │                                                 │
 *   │    a.py      │                                                 │
 *   └─────────────┴─────────────────────────────────────────────────┘
 *
 * 文件树是**真的文件系统**（`explorer_list`），不是「个人指标 / 策略」两栏；
 * 根目录可以用「打开目录」换，并存在 `settings.explorer_root` ✓
 */
import { CodeEditor } from './code-editor';
import { createTerminalView, TerminalView } from './terminal-view';
import { showMenuBelow, type MenuItem } from './menu';
import { SNIPPETS, indentSnippet } from './editor-snippets';
import { formatShortcutKeys } from './editor-shortcuts';
import {
    normalizeKeymapPreset, type KeymapPreset,
} from './editor-keymaps';
import {
    mergeEditorOptions,
} from './editor-options';
import { t } from './i18n';
import { PiPanel, type PiSessionRow } from './pi-panel';
import type { PiChat, PiAttachment } from './pi-chat';
import { createLazyPiChat } from './pi-chat-loader';
import { PiModelsDialog } from './pi-models';
import { PiSkillsDialog } from './pi-skills';
import { PiWelcome } from './pi-welcome';
import {
    followLabel, normalizePiFollow, sameFsPath,
    type PiFollowLocation,
} from './pi-follow';
import {
    normalizeInputHistory, normalizePiAssistantSettings,
    type PiAssistantSettings,
} from './pi-settings';
import { shortPath as piShortPath } from './pi-util';
import { themeMode } from './theme';
import { SaveAsDialog, type SaveListPayload } from './save-dialog';
/** 反斜杠（`Ctrl + \` 分屏开关）；用 charCode 写，避免转义坑 ✓ */
const BACKSLASH = String.fromCharCode(92);

/** 资源管理器拖文件用的 MIME（和 PI 会话输入框收附件同一个键 ✓） */
const PATH_MIME = 'application/x-minibt-path';

/** 没装 pi 时的统一提示（按钮 tooltip / toast 共用 ✓） */
const PI_INSTALL_HINT = t('此功能需要安装 pi')
    + '（npm install -g @earendil-works/pi-coding-agent）';
import {
    ICON_COPY, ICON_ERASER, ICON_PENCIL, ICON_REFRESH, ICON_TRASH,
} from './icons';

export interface ExplorerItem {
    name: string;
    path: string;
    dir: boolean;
    py?: boolean;
    /** 文本类文件（md / txt / json…）：也能在编辑器里打开 ✓ */
    text?: boolean;
    /** 图片 / 图表（png / jpg / svg…）：只读预览 ✓ */
    image?: boolean;
    size?: number;
    mtime?: number;
    editable?: boolean;
}

export interface ExplorerData {
    ok: boolean;
    root: string;
    path: string;
    parent?: string;
    items: ExplorerItem[];
    error?: string;
}

export interface EditorCheckResult {
    ok: boolean;
    line?: number;
    col?: number;
    error?: string;
    defines?: Array<{ kind: string; name: string }>;
}

/** PI 草稿的进程内共享缓存：关闭 / 重开 PI 页后仍能立即恢复最新草稿 ✓
 *  （`pi_drafts` 后端落盘但不再回推整份 settings；重启后由 boot settings 初始化） */
let sharedPiDrafts: Record<string, unknown> | null = null;
/** PI 输入历史共享缓存（`pi_input_history` 后端落盘、不回推 settings）✓ */
let sharedPiHistories: Record<string, string[]> | null = null;
/** 每个 PI 会话的跟随开关共享缓存（`pi_follow_sessions`，默认全关）✓ */
let sharedPiFollowSessions: Record<string, boolean> | null = null;

/** 一个 pane 上次开的标签（`file:<path>` / `pi:<id>`）✓ */
export interface PiPaneSnapshot {
    tabs: string[];
    active: string;
}

/**
 * PI 页布局快照（`settings.pi_layout`）—— 关掉 PI 页 / 退出程序后**还原** ✓
 *
 * 用户 2026-12-19：上次是左右（上下）分屏 + 两个 pane 各开了几个标签 +
 * 底部终端展开着 → 再打开要跟关掉前一模一样（以前只记左栏宽度 / 输入框比例
 * / 上次的一个会话 ✗）。
 */
export interface PiLayoutSnapshot {
    v: number;
    split: 'none' | 'h' | 'v';
    ratio: number;
    activePane: number;
    panes: [PiPaneSnapshot, PiPaneSnapshot];
    console: {
        on: boolean;
        tab: 'terminal' | 'repl';
        height: number;
        max: boolean;
    };
}

/** PI 页布局共享缓存（`pi_layout` 落盘但不回推 settings → 进程内先记一份 ✓） */
let sharedPiLayout: PiLayoutSnapshot | null = null;

/** 把存下来的 `pi_layout` 收成干净结构（坏数据 → null，别把 PI 页搞崩 ✓） */
export function normalizePiLayout(raw: unknown): PiLayoutSnapshot | null {
    if (!raw || typeof raw !== 'object') return null;
    const data = raw as Record<string, unknown>;
    const splitRaw = String(data.split || 'none');
    const ratio = Number(data.ratio);
    const panesRaw: unknown[] = Array.isArray(data.panes) ? data.panes : [];
    const panes: [PiPaneSnapshot, PiPaneSnapshot] = [
        { tabs: [], active: '' }, { tabs: [], active: '' },
    ];
    for (const index of [0, 1]) {
        const item = (panesRaw[index] || {}) as Record<string, unknown>;
        const tabs = (Array.isArray(item.tabs) ? item.tabs : [])
            .map((key) => String(key || ''))
            .filter((key) => /^pi:.+$/.test(key) || /^file:.+$/.test(key));
        const active = String(item.active || '');
        panes[index] = { tabs, active: tabs.includes(active) ? active : '' };
    }
    const consoleRaw = (data.console || {}) as Record<string, unknown>;
    const height = Number(consoleRaw.height);
    return {
        v: 1,
        split: splitRaw === 'h' || splitRaw === 'v' ? splitRaw : 'none',
        ratio: Number.isFinite(ratio)
            ? Math.min(0.85, Math.max(0.15, ratio)) : 0.5,
        activePane: Number(data.activePane) === 1 ? 1 : 0,
        panes,
        console: {
            on: consoleRaw.on === true,
            tab: consoleRaw.tab === 'repl' ? 'repl' : 'terminal',
            height: Number.isFinite(height) && height >= 120
                ? Math.round(height) : 220,
            max: consoleRaw.max === true,
        },
    };
}

export interface EditorPanelOptions {
    theme: 'light' | 'dark';
    onCommand: (cmd: string, payload?: unknown) => void;
    onToast?: (level: string, text: string, actions?: unknown[],
               detail?: string, placement?: 'bottom' | 'top') => void;
    /** 本地图表：加到图表走 `local_add_indicator`（不带实时合约 ✓） */
    local?: boolean;
    /** 本地图表的 CSV 名（`local` 时用 ✓） */
    symbol?: () => string;
    /** 本地图表当前格号（多布局；`local` 时用 ✓） */
    cell?: () => number;
    /** 是否显示「策略实盘 / 停止实盘」（**实时图表**才有；本地图表隐藏 ✓） */
    allowLive?: boolean;
    /** `desk vX` / `pi vY`：初始化页右上角版本号（用户 2026-11-08 ✓） */
    version?: string;
    piVersion?: string;
    /** 策略回测 / 参数优化入口（只在本地图表提供 ✓） */
    onBacktest?: (path: string) => void;
    onOptimize?: (path: string) => void;
    /** LSP 服务地址（后端起好后 app 传进来；undefined = 还没起来 ✓） */
    lsp?: () => {
        url: string; root: string;
        minibtPath?: string; sysPathCount?: number;
    } | undefined;
    /** 初始值：保存时自动格式化（设置 → 编辑器 ✓） */
    formatOnSave?: boolean;
    /**
     * `desk`（默认）= 图表里的编辑器；`pi` = **PI 独立界面**
     * （同一套编辑器代码，只隐藏「加到图表 / 策略 / 帮助」等桌面专属功能 ✓）
     */
    variant?: 'desk' | 'pi';
    /**
     * 是否启用 PI 交互能力：图表底部编辑器传 false（只做文件编辑），
     * PI 助手页传 true（完整会话 + 编辑 + 终端）；默认 true 保持兼容 ✓
     */
    piEnabled?: boolean;
    /** PI 独立界面：目录和资源管理器分开（`pi_root`）✓ */
    piRoot?: boolean;
    /** 初始目录（PI 页用上次记住的 `pi_root` ✓） */
    rootHint?: string;
    /** 键位方案（default / vscode；设置 → 编辑器 ✓） */
    keymap?: string;
    /** 编辑器外观 / 行为选项（设置 → 编辑器 ✓） */
    editorOptions?: {
        wordWrap?: boolean; lineNumbers?: boolean; highlightLine?: boolean;
        autoCloseBrackets?: boolean; tabSize?: number; minimap?: boolean;
    };
}

/** 极简 Markdown → HTML（标题 / 粗斜体 / 行内码 / 代码块 / 列表 / 链接 / 分隔线 ✓） */
function renderMarkdown(source: string): string {
    const lines = String(source || '').replace(/\r\n?/g, '\n').split('\n');
    const out: string[] = [];
    let inCode = false;
    let listType = '';
    let inTable = false;
    let skipLines = 0;
    let cursor = 0;
    const inline = (text: string) => esc(text)
        .replace(/`([^`]+)`/g, '<code>$1</code>')
        .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
        .replace(/(^|[^*])\*([^*]+)\*/g, '$1<i>$2</i>')
        .replace(/\[([^\]]+)\]\((https?:[^)]+)\)/g,
                 '<a href="$2" target="_blank" rel="noreferrer">$1</a>');
    const closeList = () => {
        if (listType) {
            out.push(listType === 'ol' ? '</ol>' : '</ul>');
            listType = '';
        }
    };
    for (let index = 0; index < lines.length; index += 1) {
        const line = lines[index];
        cursor = index;
        if (skipLines > 0) {           // 表格已整块输出 → 跳过后续行 ✓
            skipLines -= 1;
            continue;
        }
        if (line.trim().startsWith('```')) {
            if (inCode) {
                out.push('</code></pre>');
                inCode = false;
            } else {
                closeList();
                out.push('<pre><code>');
                inCode = true;
            }
            continue;
        }
        if (inCode) {
            out.push(`${esc(line)}\n`);
            continue;
        }
        const heading = /^(#{1,6})\s+(.*)$/.exec(line);
        if (heading) {
            closeList();
            const level = heading[1].length;
            out.push(`<h${level}>${inline(heading[2])}</h${level}>`);
            continue;
        }
        if (/^\s*([-*_])\1{2,}\s*$/.test(line)) {
            closeList();
            out.push('<hr/>');
            continue;
        }
        const ordered = /^\s*\d+\.\s+(.*)$/.exec(line);
        const bullet = /^\s*[-*+]\s+(.*)$/.exec(line);
        if (ordered || bullet) {
            const want = ordered ? 'ol' : 'ul';
            if (listType !== want) {
                closeList();
                out.push(want === 'ol' ? '<ol>' : '<ul>');
                listType = want;
            }
            const text = (ordered || bullet || ['', ''])[1];
            out.push(`<li>${inline(text)}</li>`);
            continue;
        }
        if (!line.trim()) {
            closeList();
            out.push('');
            continue;
        }
        // ★ 表格（GFM）：`| a | b |` + `|---|---|` → `<table>`（用户实测
        //   md 预览里表格被当成普通段落 ✗）
        if (/^\s*\|.*\|\s*$/.test(line) && !inTable) {
            const rows: string[] = [];
            let index = lines.indexOf(line, cursor);
            const start = index < 0 ? 0 : index;
            for (let k = start; k < lines.length; k += 1) {
                if (!/^\s*\|.*\|\s*$/.test(lines[k])) break;
                rows.push(lines[k]);
            }
            const parsed = rows.map((row) => row.trim()
                .replace(/^\||\|$/g, '').split('|').map((cell) => cell.trim()));
            const isDivider = (cells: string[]) => cells.every(
                (cell) => /^:?-{2,}:?$/.test(cell));
            if (parsed.length >= 2 && isDivider(parsed[1])) {
                closeList();
                const head = parsed[0].map((cell) => `<th>${inline(cell)}</th>`);
                const body = parsed.slice(2)
                    .filter((cells) => !isDivider(cells))
                    .map((cells) => '<tr>'
                        + cells.map((cell) => `<td>${inline(cell)}</td>`).join('')
                        + '</tr>');
                out.push('<table><thead><tr>' + head.join('') + '</tr></thead>'
                    + '<tbody>' + body.join('') + '</tbody></table>');
                skipLines = rows.length - 1;
                continue;
            }
        }
        out.push(`<p>${inline(line)}</p>`);
    }
    closeList();
    if (inCode) out.push('</code></pre>');
    return out.join('\n');
}

function esc(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch] || ch));
}

const STYLE_ID = 'desk-editor-style';

const CSS = `
/* ★ 2026-11-08：窗口缩放时整页不能横向溢出（以前 flex 项的 min-width:auto
   把编辑器顶到 1179px，右侧工具栏 / 对话导航 / 发送按钮全被挤到屏幕外）
   → 每一层都允许收缩（min-width: 0），内部各自滚动 */
.desk-editor { flex: 1 1 auto; display: flex; min-height: 0; min-width: 0;
    width: 100%; height: 100%; position: relative; }
/* ★ 图片 / 图表预览浮层（用户 2026-11 ✓） */
.desk-editor-image { position: absolute; inset: 0; z-index: 40;
    display: flex; flex-direction: column; background: var(--desk-bg); }
.desk-editor-image-head { flex: 0 0 auto; display: flex; align-items: center;
    gap: 8px; padding: 6px 10px; border-bottom: 1px solid var(--desk-border);
    font-size: 12px; color: var(--desk-text); }
.desk-editor-image-name { margin-right: auto; font-weight: 600;
    overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.desk-editor-image-count { flex: 0 0 auto; font-size: 11.5px;
    color: var(--desk-muted); font-variant-numeric: tabular-nums; }
.desk-editor-image-btn { border: 1px solid var(--desk-border);
    background: transparent; color: var(--desk-text); border-radius: 6px;
    padding: 2px 9px; font-size: 11.5px; cursor: pointer; }
.desk-editor-image-btn:hover { background: var(--desk-hover); }
.desk-editor-image-stage { flex: 1 1 auto; min-height: 0; min-width: 0;
    position: relative; display: flex; }
.desk-editor-image-body { flex: 1 1 auto; min-height: 0; overflow: auto;
    display: flex; align-items: center; justify-content: center;
    padding: 12px; background: var(--desk-panel); }
.desk-editor-image-img { max-width: 100%; max-height: 100%;
    object-fit: contain; }
/* ★ 左右翻页箭头（用户 2026-11：翻目录内所有图片 ✓） */
.desk-editor-image-nav { position: absolute; top: 50%;
    transform: translateY(-50%); width: 40px; height: 72px;
    display: flex; align-items: center; justify-content: center;
    border: 1px solid var(--desk-border); border-radius: 10px;
    background: rgba(0, 0, 0, 0.42); color: #fff; font-size: 26px;
    line-height: 1; cursor: pointer; opacity: 0.42; z-index: 5;
    transition: opacity 0.12s ease, background 0.12s ease;
    -webkit-user-select: none; user-select: none; }
.desk-editor-image-nav:hover { opacity: 1; background: rgba(0, 0, 0, 0.62); }
.desk-editor-image-nav.prev { left: 10px; }
.desk-editor-image-nav.next { right: 10px; }
.desk-editor-image-nav[hidden] { display: none; }
.desk-editor-image-hint { position: absolute; left: 50%; bottom: 10px;
    transform: translateX(-50%); padding: 3px 10px; border-radius: 999px;
    background: rgba(0, 0, 0, 0.42); color: #fff; font-size: 11px;
    white-space: nowrap; opacity: 0.9; pointer-events: none; z-index: 5; }
.desk-editor-image-hint[hidden] { display: none; }
.desk-editor-side { flex: 0 0 220px; display: flex; flex-direction: column;
    min-height: 0; min-width: 0; max-width: 400px; overflow: hidden;
    border-right: 1px solid var(--desk-border); }
.desk-editor-resizer { flex: 0 0 5px; width: 5px; margin-left: -3px;
    margin-right: -2px; cursor: col-resize; position: relative; z-index: 6;
    background: transparent; }
.desk-editor-resizer::after { content: ''; position: absolute;
    inset: 0 2px; width: 1px; background: transparent; transition: background .12s ease; }
.desk-editor-resizer:hover::after,
body.desk-resizing-h .desk-editor-resizer::after {
    background: var(--desk-accent); }
body.desk-resizing-h { cursor: col-resize !important; user-select: none; }
/* 资源管理器 ↔ 大纲 之间的横向分隔条（可上下拖动调高度 ✓） */
.desk-editor-vresizer { flex: 0 0 5px; height: 5px; margin: -2px 0 -3px;
    cursor: row-resize; position: relative; z-index: 6; background: transparent; }
.desk-editor-vresizer::after { content: ''; position: absolute; inset: 2px 0;
    height: 1px; background: transparent; transition: background .12s ease; }
.desk-editor-vresizer:hover::after,
body.desk-resizing-v .desk-editor-vresizer::after {
    background: var(--desk-accent); }
body.desk-resizing-v { cursor: row-resize !important; user-select: none; }
.desk-editor-node.dragging { opacity: .55; }
.desk-editor-sidehead { flex: 0 0 auto; display: flex; align-items: center;
    gap: 4px; padding: 4px 6px; font-size: 10.5px; letter-spacing: .4px;
    color: var(--desk-muted); border-bottom: 1px solid var(--desk-border); }
.desk-editor-sidehead .grow { flex: 1 1 auto; overflow: hidden;
    text-overflow: ellipsis; white-space: nowrap; }
.desk-editor-tree { flex: 1 1 auto; overflow: auto; padding: 2px 0 8px; }
.desk-editor-node { display: flex; align-items: center; gap: 4px;
    padding: 3px 6px; font-size: 12px; cursor: pointer; user-select: none;
    white-space: nowrap; }
.desk-editor-node:hover { background: var(--desk-hover); }
.desk-editor-node.on { background: var(--desk-active);
    color: var(--desk-accent); }
/* 切换标签时在资源管理器里"定位"到该文件（短暂高亮 ✓） */
.desk-editor-node.reveal {
    background: var(--desk-active);
    box-shadow: inset 2px 0 0 var(--desk-accent);
}
.desk-editor-node .twist { width: 12px; flex: 0 0 auto; opacity: .7;
    font-size: 10px; }
.desk-editor-node .name { flex: 1 1 auto; overflow: hidden;
    text-overflow: ellipsis; }
.desk-editor-node .dirty { color: var(--desk-up); }
.desk-editor-node .ico { flex: 0 0 auto; opacity: .8; }
.desk-editor-main { flex: 1 1 auto; display: flex; flex-direction: column;
    min-width: 0; min-height: 0; }
.desk-editor-toolbar { flex: 0 0 auto; display: flex; align-items: center;
    gap: 4px; padding: 4px 8px; border-bottom: 1px solid var(--desk-border);
    background: var(--desk-panel); overflow-x: auto; min-width: 0;
    /* ★ 窄窗口下**自动换行**：右对齐的按钮（预览 / 分屏 / 片段…）不会被切掉 ✓ */
    flex-wrap: wrap; row-gap: 3px; }
/* ★ 标签栏（文件 / PI 会话）= **工具栏下面单独一行**（用户 2026-12-18）
   以前标签和按钮挤在同一条工具栏里 → 文件一多就放不下 ✗ */
.desk-editor-tabbar { flex: 0 0 auto; display: flex; align-items: center;
    gap: 4px; padding: 3px 8px; min-width: 0; overflow: hidden;
    border-bottom: 1px solid var(--desk-border);
    background: var(--desk-bg); }
.desk-editor-tabbar[hidden] { display: none; }
/* ★ 真分屏（用户 2026-12-18）：每个 pane = 标签条 + 编辑器 ✓ */
.desk-editor-panes { flex: 1 1 auto; min-width: 0; min-height: 0;
    display: flex; flex-direction: row; }
.desk-editor-panes[data-split="v"] { flex-direction: column; }
.desk-editor-pane { flex: 1 1 0; min-width: 0; min-height: 0;
    display: flex; flex-direction: column; overflow: hidden; }
.desk-editor-pane[data-active="1"] > .desk-editor-tabbar {
    box-shadow: inset 0 -2px 0 var(--desk-accent); }
.desk-editor-panes > .desk-editor-pane-second { display: none; }
.desk-editor-panes[data-split="h"] > .desk-editor-pane-second,
.desk-editor-panes[data-split="v"] > .desk-editor-pane-second {
    display: flex; }
.desk-editor-pane > .desk-editor-host { flex: 1 1 auto; min-height: 0;
    min-width: 0; }
/* 分隔条：拖动改两个 pane 的大小（要求 3）✓ */
.desk-editor-pane-divider { flex: 0 0 5px; background: transparent;
    position: relative; z-index: 6; display: none; }
.desk-editor-panes[data-split="h"] > .desk-editor-pane-divider {
    display: block; cursor: col-resize; }
.desk-editor-panes[data-split="v"] > .desk-editor-pane-divider {
    display: block; cursor: row-resize; }
.desk-editor-pane-divider::after { content: ''; position: absolute;
    background: transparent; transition: background .12s ease; }
.desk-editor-panes[data-split="h"] > .desk-editor-pane-divider::after {
    inset: 0 2px; width: 1px; }
.desk-editor-panes[data-split="v"] > .desk-editor-pane-divider::after {
    inset: 2px 0; height: 1px; }
.desk-editor-pane-divider:hover::after { background: var(--desk-accent); }
body.desk-resizing-split-h { cursor: col-resize !important;
    user-select: none; }
body.desk-resizing-split-v { cursor: row-resize !important;
    user-select: none; }
/* 标签拖拽：跨 pane 移动（要求 4）✓ */
.desk-editor-tab.dragging { opacity: .5; }
.desk-editor-pane.drop-target > .desk-editor-tabbar {
    background: var(--desk-active); }
.desk-editor-pane.drop-target > .desk-editor-host {
    outline: 1px dashed var(--desk-accent); outline-offset: -2px; }
.desk-editor-tabs { display: flex; align-items: center; gap: 2px;
    overflow-x: auto; flex: 1 1 auto; min-width: 0;
    /* ★ 文件多了不显示滚动条，但**鼠标滚轮**能横向翻（用户要求 ✓） */
    scrollbar-width: none; -ms-overflow-style: none; }
.desk-editor-tabs::-webkit-scrollbar { height: 0; width: 0; }
.desk-editor-tab { display: inline-flex; align-items: center; gap: 4px;
    padding: 3px 8px; border-radius: 4px; cursor: pointer; font-size: 12px;
    /* 未选中：灰底、无描边 ✓ */
    background: var(--desk-hover); color: var(--desk-muted);
    border: 1px solid transparent; white-space: nowrap; }
/* ★ 选中（**每个分屏各一个** ✓ 用户 2026-12-25）：**主题色半透明底** +
   主题色文字 / 描边；切到别的标签后自动恢复成上面的灰底 ✓ */
.desk-editor-tab.on {
    background: color-mix(in srgb, var(--desk-accent) 22%, transparent);
    color: var(--desk-accent);
    border-color: color-mix(in srgb, var(--desk-accent) 55%, transparent);
}
/* 标签文字太长 / 标签太多 → 省略号（不然一个标签就占半屏 ✗） */
.desk-editor-tab { max-width: 220px; }
.desk-editor-tab > span:first-child { overflow: hidden;
    text-overflow: ellipsis; white-space: nowrap; }
.desk-editor-tab .x { opacity: .6; }
.desk-editor-tab .x:hover { opacity: 1; }
.desk-editor-host { flex: 1 1 auto; min-height: 0; overflow: hidden;
    display: flex; }
.desk-editor-host > div { flex: 1 1 auto; min-height: 0; min-width: 0;
    display: flex; }
.desk-editor-host .cm-editor { height: 100%; flex: 1 1 auto; min-height: 0; }
/* 代码长了要能滚动（以前 overflow:hidden 把后面的代码剪掉了 ✗） */
.desk-editor-host .cm-scroller { overflow: auto; }
/* ★ 主题跟随（Solarized 暖色 / 多主题）：CodeMirror light 默认会刷白底，
   这里用高优先级 + CSS 变量盖住 gutters / 搜索面板 / 补全浮层 ✓ */
.desk-editor-host .cm-editor .cm-gutters {
    background: var(--desk-panel);
    color: var(--desk-muted);
}
.desk-editor-host .cm-editor .cm-activeLine { background: var(--desk-hover); }
.desk-editor-host .cm-editor .cm-activeLineGutter {
    background: var(--desk-active);
}
.desk-editor-host .cm-editor .cm-panels {
    background: var(--desk-panel);
    color: var(--desk-text);
    border-color: var(--desk-border);
}
.desk-editor-host .cm-editor .cm-panel.cm-search {
    background: var(--desk-panel);
    color: var(--desk-text);
}
.desk-editor-host .cm-editor .cm-panels-top {
    border-bottom: 1px solid var(--desk-border);
}
.desk-editor-host .cm-editor .cm-textfield {
    background: var(--desk-bg);
    color: var(--desk-text);
    border: 1px solid var(--desk-border);
}
.desk-editor-host .cm-editor .cm-button {
    background: var(--desk-hover);
    color: var(--desk-text);
    background-image: none;
    border: 1px solid var(--desk-border);
}
.desk-editor-host .cm-editor .cm-tooltip {
    background: var(--desk-panel);
    color: var(--desk-text);
    border-color: var(--desk-border);
}
.desk-editor-host .cm-editor
    .cm-tooltip-autocomplete > ul > li[aria-selected] {
    background: var(--desk-active);
    color: var(--desk-text);
}
.desk-editor-host .cm-editor .cm-foldPlaceholder {
    background: var(--desk-hover);
    border: 1px solid var(--desk-border);
    color: var(--desk-muted);
}

/* ------------------------------------------------------------------ 悬停提示
   对齐 VS Code：限定宽度 / 高度，**内容可滚动**（以前文档一长就超出
   底部面板被裁掉、还滚不动 ✗），等宽字体 + 更紧凑的标题。 */
.desk-editor-host .cm-tooltip {
    max-width: min(680px, 62vw);
    padding: 0;
    border: 1px solid var(--desk-border);
    border-radius: 6px;
    background: var(--desk-panel);
    box-shadow: 0 10px 28px rgba(0, 0, 0, .30);
    overflow: hidden;
    pointer-events: auto;
    z-index: 40;
}
.desk-editor-host .cm-tooltip-hover {
    max-height: min(420px, 52vh);
    overflow-y: auto;                 /* ★ 可以滚轮翻看完整文档 ✓ */
    overscroll-behavior: contain;
}
.desk-editor-host .cm-tooltip-hover::-webkit-scrollbar { width: 8px; }
.desk-editor-host .cm-tooltip-hover::-webkit-scrollbar-thumb {
    background: var(--desk-border); border-radius: 4px;
}
.desk-editor-host .cm-tooltip .documentation {
    padding: 8px 11px;
    max-width: 100%;
    color: var(--desk-text);
    font-family: Consolas, "Cascadia Mono", Menlo, monospace;
    font-size: 11.5px;
    line-height: 1.6;
    word-break: break-word;
}
.desk-editor-host .cm-tooltip .documentation p { margin: 4px 0; }
.desk-editor-host .cm-tooltip .documentation h1,
.desk-editor-host .cm-tooltip .documentation h2,
.desk-editor-host .cm-tooltip .documentation h3,
.desk-editor-host .cm-tooltip .documentation h4 {
    margin: 8px 0 4px; font-size: 12px; font-weight: 700;
}
.desk-editor-host .cm-tooltip .documentation ul,
.desk-editor-host .cm-tooltip .documentation ol {
    margin: 4px 0 4px 18px; padding: 0;
}
.desk-editor-host .cm-tooltip .documentation li { margin: 1px 0; }
.desk-editor-host .cm-tooltip .documentation pre {
    margin: 6px 0; padding: 7px 9px; border-radius: 5px;
    background: var(--desk-bg); border: 1px solid var(--desk-border);
    overflow-x: auto; font-size: 11px; line-height: 1.5;
}
.desk-editor-host .cm-tooltip .documentation code {
    padding: 0 3px; border-radius: 3px; background: var(--desk-hover);
    font-family: inherit; font-size: 11px;
}
.desk-editor-host .cm-tooltip .documentation pre code {
    background: transparent; padding: 0;
}
.desk-editor-host .cm-tooltip .documentation a { color: var(--desk-accent); }
.desk-editor-host .cm-tooltip .documentation hr {
    border: 0; border-top: 1px solid var(--desk-border); margin: 8px 0;
}
.desk-editor-host .cm-tooltip .documentation table {
    border-collapse: collapse; font-size: 11px;
}
.desk-editor-host .cm-tooltip .documentation th,
.desk-editor-host .cm-tooltip .documentation td {
    border: 1px solid var(--desk-border); padding: 2px 6px;
}
.desk-editor-status { flex: 0 0 auto; padding: 2px 8px; font-size: 11px;
    color: var(--desk-muted); border-top: 1px solid var(--desk-border);
    display: flex; gap: 12px; align-items: center; min-width: 0;
    /* ★ 窄窗口：状态栏文字自己省略，不把整页顶宽 ✓ */
    overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.desk-editor-status .err { color: var(--desk-up); }
/* 窄窗口：文字自己省略，右侧元信息 / LSP 徽标永远看得见 */
.desk-editor-status-text { flex: 0 1 auto; min-width: 0; overflow: hidden;
    text-overflow: ellipsis; white-space: nowrap; }
.desk-editor-status .ok { color: var(--desk-down); }
.desk-editor-empty { color: var(--desk-muted); font-size: 11.5px;
    padding: 10px 12px; }
.desk-editor-btn { height: 22px; padding: 0 8px; border-radius: 4px;
    border: 1px solid var(--desk-border); background: transparent;
    color: var(--desk-text); font-size: 11.5px; cursor: pointer;
    display: inline-flex; align-items: center; gap: 3px; white-space: nowrap; }
.desk-editor-btn:hover { background: var(--desk-hover); }
.desk-editor-btn.on { border-color: var(--desk-accent); color: var(--desk-accent); }
.desk-editor-btn:disabled { opacity: .4; cursor: default; }
/* ★ 快速修复菜单（codeAction ✓） */
.cm-diagnostic-tooltip {
    max-width: min(460px, 70vw);
    padding: 7px 10px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 11.5px;
    color: var(--desk-text);
}
.cm-diagnostic-message {
    white-space: pre-wrap;
    word-break: break-word;
}
.cm-diagnostic-fix {
    align-self: flex-start;
    padding: 3px 8px;
    border-radius: 4px;
    border: 1px solid var(--desk-border);
    background: var(--desk-hover);
    color: var(--desk-text);
    cursor: pointer;
    font-size: 11px;
}
.cm-diagnostic-fix:hover,
.cm-diagnostic-fix:focus-visible {
    border-color: var(--desk-accent);
    color: var(--desk-accent);
}
.cm-quickfix-menu {
    min-width: 220px;
    max-width: min(420px, 80vw);
    max-height: 320px;
    overflow-y: auto;
    padding: 4px;
    border-radius: 6px;
    border: 1px solid var(--desk-border);
    background: var(--desk-panel);
    color: var(--desk-text);
    box-shadow: 0 10px 28px rgba(0, 0, 0, .30);
    font-size: 12px;
}
.cm-quickfix-title {
    padding: 4px 8px;
    color: var(--desk-muted);
    font-size: 11px;
}
.cm-quickfix-item {
    display: block;
    width: 100%;
    text-align: left;
    padding: 5px 8px;
    border: 0;
    border-radius: 4px;
    background: transparent;
    color: var(--desk-text);
    cursor: pointer;
    font-size: 12px;
}
.cm-quickfix-item:hover,
.cm-quickfix-item:focus-visible {
    background: var(--desk-hover);
    outline: 1px solid var(--desk-accent);
}
/* ★ 跨文件重命名预览弹窗 ✓ */
.desk-rename-preview {
    position: absolute;
    inset: 0;
    z-index: 70;
    background: rgba(0, 0, 0, .42);
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 16px;
}
.desk-rename-preview-card {
    width: min(620px, 94%);
    max-height: 80%;
    display: flex;
    flex-direction: column;
    gap: 8px;
    padding: 14px;
    border-radius: 8px;
    border: 1px solid var(--desk-border);
    background: var(--desk-panel);
    color: var(--desk-text);
    box-shadow: 0 16px 40px rgba(0, 0, 0, .35);
}
.desk-rename-preview-title {
    font-size: 13px;
    font-weight: 600;
}
.desk-rename-preview-desc {
    font-size: 12px;
    color: var(--desk-muted);
}
.desk-rename-preview-list {
    overflow-y: auto;
    border: 1px solid var(--desk-border);
    border-radius: 6px;
    padding: 4px;
    min-height: 60px;
}
.desk-rename-preview-row {
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 5px 6px;
    border-bottom: 1px solid var(--desk-border);
    font-size: 11.5px;
}
.desk-rename-preview-row:last-child { border-bottom: 0; }
.desk-rename-preview-path {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
}
.desk-rename-preview-meta { color: var(--desk-muted); }
.desk-rename-preview-snippet {
    display: block;
    padding: 1px 4px;
    border-radius: 3px;
    background: var(--desk-bg);
    color: var(--desk-muted);
    font-family: Consolas, "JetBrains Mono", Menlo, monospace;
    font-size: 11px;
    white-space: pre;
    overflow: hidden;
    text-overflow: ellipsis;
}
.desk-rename-preview-actions {
    display: flex;
    justify-content: flex-end;
    gap: 6px;
}
/* ★ 可访问性（2026-12-24）：键盘焦点环 + 问题按钮有诊断时高亮 ✓ */
.desk-editor-btn:focus-visible,
.desk-editor-tab:focus-visible {
    outline: 2px solid var(--desk-accent);
    outline-offset: 1px;
}
.desk-editor-problems.on {
    border-color: var(--desk-up);
    color: var(--desk-up);
}
.desk-editor-external {
    border-color: var(--desk-border);
}
/* ★ 签名帮助 tooltip（jedi signatureHelp ✓） */
.desk-editor-host .cm-tooltip:has(.cm-signature-tooltip) {
    max-width: min(560px, 60vw);
}
.cm-signature-tooltip {
    padding: 7px 10px;
    font-family: Consolas, "JetBrains Mono", Menlo, monospace;
    font-size: 11.5px;
    line-height: 1.55;
    color: var(--desk-text);
}
.cm-signature-label {
    font-weight: 600;
    color: var(--desk-text);
    white-space: pre-wrap;
    word-break: break-word;
}
.cm-signature-item {
    padding: 3px 0;
}
.cm-signature-item + .cm-signature-item {
    border-top: 1px solid var(--desk-border);
}
.cm-signature-item.active .cm-signature-label {
    color: var(--desk-accent);
}
.cm-signature-param.active {
    color: var(--desk-accent);
    font-weight: 700;
}
.cm-signature-counter {
    margin-top: 4px;
    color: var(--desk-muted);
    font-size: 10.5px;
    text-align: right;
}
.cm-signature-params {
    margin-top: 2px;
    color: var(--desk-muted);
    white-space: pre-wrap;
    word-break: break-word;
}
.cm-signature-doc {
    margin-top: 5px;
    padding-top: 5px;
    border-top: 1px solid var(--desk-border);
    color: var(--desk-muted);
    white-space: pre-wrap;
    word-break: break-word;
}
/* ★ 高对比度 / 强制色彩模式（2026-12-24 a11y 专项） */
@media (prefers-contrast: more) {
    .desk-editor .desk-editor-btn,
    .desk-editor .desk-editor-tab,
    .desk-editor .cm-quickfix-item {
        border-color: var(--desk-text);
    }
    .desk-editor .desk-editor-btn:focus-visible,
    .desk-editor .desk-editor-tab:focus-visible,
    .cm-quickfix-item:focus-visible {
        outline: 3px solid var(--desk-accent);
        outline-offset: 2px;
    }
    .desk-editor .cm-signature-doc,
    .desk-editor .desk-editor-status {
        color: var(--desk-text);
    }
}
@media (forced-colors: active) {
    .desk-editor .desk-editor-btn,
    .desk-editor .desk-editor-tab,
    .desk-editor .desk-rename-preview-card,
    .cm-diagnostic-tooltip {
    max-width: min(460px, 70vw);
    padding: 7px 10px;
    display: flex;
    flex-direction: column;
    gap: 6px;
    font-size: 11.5px;
    color: var(--desk-text);
}
.cm-diagnostic-message {
    white-space: pre-wrap;
    word-break: break-word;
}
.cm-diagnostic-fix {
    align-self: flex-start;
    padding: 3px 8px;
    border-radius: 4px;
    border: 1px solid var(--desk-border);
    background: var(--desk-hover);
    color: var(--desk-text);
    cursor: pointer;
    font-size: 11px;
}
.cm-diagnostic-fix:hover,
.cm-diagnostic-fix:focus-visible {
    border-color: var(--desk-accent);
    color: var(--desk-accent);
}
.cm-quickfix-menu {
        border: 1px solid CanvasText;
        forced-color-adjust: auto;
    }
    .desk-editor .desk-editor-problems.on {
        forced-color-adjust: none;
        color: Mark;
    }
    .desk-editor .cm-editor .cm-activeLine,
    .desk-editor .cm-editor .cm-activeLineGutter {
        forced-color-adjust: none;
        background: Highlight;
        color: HighlightText;
    }
    .desk-editor .desk-editor-toolbar:focus-within {
        outline: 2px solid Highlight;
    }
}
/* ★ 减少动画偏好 ✓ */
@media (prefers-reduced-motion: reduce) {
    .desk-editor *,
    .desk-editor *::before,
    .desk-editor *::after {
        transition-duration: 0.01ms !important;
        animation-duration: 0.01ms !important;
    }
}
`;

/** 预览标签页（**每条 md 一个** ✓ 用户 2026-12-25） */
interface PreviewTab {
    /** 对应的 md 文件路径 */
    path: string;
    /** 标签条上的按钮（可拖到另一个分屏 ✓） */
    button: HTMLButtonElement;
    /** 预览内容容器（显示时挂到那个分屏里 ✓） */
    view: HTMLDivElement;
    /** 上次渲染用的 markdown 源（没变就不重排 ✓） */
    html: string;
}

interface OpenTab {
    path: string;
    name: string;
    kind: 'indicator' | 'strategy' | 'file';
    text: string;
    saved: string;
    editor: CodeEditor;
    button: HTMLButtonElement;
    /** ★ **临时文件**（打开指标 / 策略时自动生成，未写盘 ✓） */
    temp?: boolean;
    /** 临时文件「另存为」的默认路径（个人指标 / 策略目录 ✓） */
    suggested?: string;
    /** 磁盘 mtime（打开 / 保存时记录；用于外部修改冲突检测 ✓） */
    mtime?: number;
    baseMtime?: number;
    /** 草稿 / 冲突提示横幅 ✓ */
    draftBanner?: HTMLDivElement | null;
    conflictBanner?: HTMLDivElement | null;
    /** 当前诊断数量（状态栏「问题」徽标 ✓） */
    diagCount?: number;
}

/** 找到 `params = dict(` 的**配对右括号**（支持嵌套 dict / tuple / 字符串）

以前用 `/params\s*=\s*dict\s*\([^)]*\)/`，遇到
`params = dict(fast=(5, 20), nested={'a': (1, 2)})` 会在第一个 `)` 截断，
把文件写坏 ✗。这里做括号配对 + 字符串/注释跳过。
*/
function replaceParamsDict(text: string, replacement: string): string | null {
    const match = /params\s*=\s*dict\s*\(/m.exec(text);
    if (!match) return null;
    let index = match.index + match[0].length;
    let depth = 1;
    let quote = '';
    let escaped = false;
    for (; index < text.length; index += 1) {
        const ch = text[index];
        if (quote) {
            if (escaped) { escaped = false; continue; }
            if (ch === '\\') { escaped = true; continue; }
            if (ch === quote) quote = '';
            continue;
        }
        if (ch === "'" || ch === '"') { quote = ch; continue; }
        if (ch === '#') {
            while (index < text.length && text[index] !== '\n') index += 1;
            continue;
        }
        if (ch === '(') depth += 1;
        else if (ch === ')') {
            depth -= 1;
            if (depth === 0) {
                return text.slice(0, match.index) + replacement
                    + text.slice(index + 1);
            }
        }
    }
    return null;
}

export class EditorPanel {
    readonly element: HTMLDivElement;
    private readonly sideHead: HTMLDivElement;
    private readonly tree: HTMLDivElement;
    private readonly tabs: HTMLDivElement;
    /** 标签栏（工具栏**下面**单独一行：文件 / PI 会话标签 ✓） */
    private readonly tabBar: HTMLDivElement;
    private readonly host: HTMLDivElement;
    private readonly status: HTMLDivElement;
    private readonly saveButton: HTMLButtonElement;
    private readonly checkButton: HTMLButtonElement;
    private readonly formatButton: HTMLButtonElement;
    private readonly addButton: HTMLButtonElement;
    private readonly overlayButton: HTMLButtonElement;
    private readonly manageButton: HTMLButtonElement;
    private readonly backtestButton: HTMLButtonElement;
    private readonly optimizeButton: HTMLButtonElement;
    private readonly refreshPersonalButton: HTMLButtonElement;
    private readonly options: EditorPanelOptions;
    private readonly open = new Map<string, OpenTab>();
    /** 「另存为」对话框（用户 2026-11-22：像微信那样选文件夹 + 改名字 ✓） */
    private saveAsDialog: SaveAsDialog | null = null;
    /** LSP 补连的定时器（就绪后清空 ✓） */
    private lspRetried: number[] = [];
    /** 编辑器是否**真的连上**了 LSP（`onLspStatus('ok')` 才算 ✓） */
    private lspConnected = false;
    /** `path → 子项`（展开过的目录缓存 ✓） */
    private readonly children = new Map<string, ExplorerItem[]>();
    private readonly expanded = new Set<string>();
    /** 待「在资源管理器里定位」的文件（目录懒加载回来后再滚 ✓） */
    private pendingReveal = '';
    /** 大纲（文档符号 / 当前 PI 会话节点）容器 ✓ */
    private readonly outline: HTMLDivElement;
    private readonly outlineHead: HTMLDivElement;
    /** 资源管理器 ↔ 大纲 高度拖动分隔条 ✓ */
    private readonly outlineResizer: HTMLDivElement;
    /** 大纲上次写入的 HTML（内容没变就不重建 DOM，避免长任务反复重建 ✓） */
    private outlineHtml = '';
    /** 大纲占左侧栏高度比例（默认 0.4，可拖动并记 localStorage ✓） */
    private outlineRatio = 0.4;
    private previewButton: HTMLButtonElement | null = null;
    /**
     * 预览**标签页**：md path → 按钮 + 内容容器 ✓
     *
     * ★ 用户 2026-12-25：**每条 md 各一个**（以前全局只存一个 path → 再打开
     *   另一个 md 的预览就把前一个「替换」掉了 ✗）
     */
    private readonly previewTabs = new Map<string, PreviewTab>();
    /** 每个分屏当前显示的是**预览**（= 那个 md 的 path；'' = 没在显示预览）✓ */
    private readonly panePreview: [string, string] = ['', ''];
    /** 保存时自动格式化（设置里可开关 ✓） */
    private formatOnSave = false;
    /** 键位方案（设置 → 编辑器 ✓） */
    private keymapPreset: KeymapPreset = 'default';
    /** 编辑器外观 / 行为选项（设置 → 编辑器 ✓） */
    private editorOptions: {
        wordWrap?: boolean; lineNumbers?: boolean; highlightLine?: boolean;
        autoCloseBrackets?: boolean; tabSize?: number; minimap?: boolean;
    } = {};
    /** 当前光标（在 VS Code 中打开定位用 ✓） */
    private cursorLine = 1;
    private cursorColumn = 1;
    /** 状态栏「问题 N」徽标 & 当前诊断 ✓ */
    private problemsButton: HTMLButtonElement | null = null;
    private problemCount = 0;
    private problemFilter: 'all' | 'error' | 'warning' = 'all';
    private externalButton: HTMLButtonElement | null = null;
    /** 工作区符号搜索（跨文件 ✓） */
    private symbolButton: HTMLButtonElement | null = null;
    private symbolBox: HTMLDivElement | null = null;
    private symbolTimer: number | undefined;
    private previewTimer: number | undefined;
    /** 等待后端体检的「回测 / 参数优化」请求（id → 动作 ✓） */
    private readonly pendingStrategy = new Map<string,
        { path: string; mode: 'backtest' | 'optimize' }>();
    private liveButton: HTMLButtonElement | null = null;
    private stopLiveButton: HTMLButtonElement | null = null;
    private root = '';
    private activePath = '';
    private activeDir = '';
    private mounted = false;
    /** 「刷新指标策略」是否可用（当前目录 = 我的脚本 / 我的策略 ✓） */
    private personalKind: 'indicator' | 'strategy' | '' = '';

    // ---------------------------------------------------- v1.3.7 编辑器增强
    /** 分屏（左右两栏，各自一个文件 ✓） */
    private splitButton: HTMLButtonElement | null = null;
    private paneB: HTMLDivElement | null = null;
    private splitOn = false;
    /**
     * **真分屏**（用户 2026-12-18 要求）：
     * `none` = 单屏 / `h` = 左右 / `v` = 上下 ✓
     *
     * 每个 pane 自带一条**标签条**（`file:` / `pi:` 标签各自归属一个 pane），
     * 点标签只在它自己的 pane 里打开，不会跑到另一个 pane ✓
     */
    private splitMode: 'none' | 'h' | 'v' = 'none';
    /** 标签归属（key = `file:<path>` / `pi:<id>` → pane 0 / 1）✓ */
    private readonly tabPane = new Map<string, number>();
    /** pane 1 的标签容器 / 标签条（pane 0 沿用 `this.tabs` / `this.tabBar`）✓ */
    private tabsB: HTMLDivElement | null = null;
    private tabBarB: HTMLDivElement | null = null;
    private paneBoxA: HTMLDivElement | null = null;
    private paneBoxB: HTMLDivElement | null = null;
    private paneDivider: HTMLDivElement | null = null;
    private panesWrap: HTMLDivElement | null = null;
    /** 分屏比例（左 / 上占多大，0.15 ~ 0.85）✓ */
    private splitRatio = 0.5;
    /** 下一个要打开的标签放哪个 pane（-1 = 当前激活的）✓ */
    private pendingPane = -1;
    /** 恢复布局用：**指定某个文件**开到哪个 pane（`setFile` 里消耗掉 ✓） */
    private readonly pendingFilePane = new Map<string, number>();
    /** 正在拖的标签 key（跨 pane 拖拽用 ✓） */
    private draggingTab = '';
    private activePane = 0;
    private readonly panePath: [string, string] = ['', ''];
    /** 每个 pane 当前显示的**会话** id（和 panePath 互斥 ✓） */
    private readonly paneSession: [string, string] = ['', ''];
    /** 代码片段按钮 */
    private snippetButton: HTMLButtonElement | null = null;
    /** 右侧 dock（调试 / AI） */
    private dock: HTMLDivElement | null = null;
    private dockBody: HTMLDivElement | null = null;
    /** 断点：`路径 → [行号(0 基)]` */
    private readonly breakpoints = new Map<string, number[]>();
    /** 调试状态（后端 `debug_state` 补丁 ✓） */
    private debugState: Record<string, unknown> | null = null;
    /** 调试输出（启动 / print / 报错，最多留 500 行 ✓） */
    private debugOutput: string[] = [];
    /** 控制台面板（终端 / REPL 两个页签 ✓） */
    private consoleOn = false;
    private consoleRows: Record<string, HTMLDivElement> | null = null;
    private consoleTabs: Record<string, HTMLButtonElement> | null = null;
    /** 终端是否跟随最新输出（用户往上翻时暂停 ✓） */
    private terminalPinned = true;
    /** 终端 / REPL 历史（↑↓ 翻，对齐 shell ✓） */
    private readonly terminalHistory: string[] = [];
    private terminalHistoryAt = -1;
    private readonly replHistory: string[] = [];
    private replHistoryAt = -1;
    private consoleTab: 'terminal' | 'repl' = 'terminal';
    /** 控制台高度（拖动上沿可改，用户 2026-11-08 要求 ✓） */
    private consoleHeight = 220;
    /** ★ 2026-12-19：终端「放大」（编辑区隐藏，终端占满到工具栏 ✓） */
    private consoleMax = false;
    private consoleMaxButton: HTMLButtonElement | null = null;
    /** 编辑器内容区（放大终端时 `display: none` ✓） */
    private editorBody: HTMLDivElement | null = null;
    /** 「发给 AI → 新建会话」时暂存的待插入文本（等 `pi_session` 回来 ✓） */
    private pendingAi = '';
    /** 文件没打开时：先让后端读（`editor_file` 回来再发 ✓） */
    private pendingAiRead: { target: string; path: string } | null = null;
    /** 终端当前目录（`cd` 后提示符跟着变 → 不会再搞不清在哪 ✓） */
    private terminalCwd = '';
    /** 终端子进程是否已经起过（再点「终端」就不能把 cwd 重置回资源管理器 ✗） */
    private terminalLive = false;
    private terminalPromptEl: HTMLSpanElement | null = null;
    private consolePane: HTMLDivElement | null = null;
    private terminalOutput: HTMLDivElement | null = null;
    private terminalInput: HTMLInputElement | null = null;
    /** 真终端（xterm.js）容器 —— 老的行输入 UI 在 PTY 模式下隐藏 ✓ */
    private xtermHost: HTMLDivElement | null = null;
    private xtermView: TerminalView | null = null;
    /** 后端是不是真 PTY（`terminal_mode` 补丁 ✓） */
    private terminalPty = false;
    /** 正在加载 xterm（避免重复建）✓ */
    private xtermCreating = false;
    private replOutput: HTMLDivElement | null = null;
    private replInput: HTMLInputElement | null = null;
    /** 编辑器字号（跟 desk 缩放联动 ✓） */
    private fontPx = 12.5;
    /** `beforeunload` 只绑一次 ✓ */
    private unloadBound = false;
    /** beforeunload 监听器引用（销毁时解绑 ✓） */
    private unloadHandler: ((event: BeforeUnloadEvent) => void) | null = null;
    /** 上次上报给后端的「未保存文件名」（变了才发，避免刷屏 ✓） */
    private reportedDirty = '';
    // -------------------------------------------------- v1.3.7-9：PI 助手
    /** 左栏是否切到「PI 会话」（再点一次回资源管理器 ✓） */
    private piOpen = false;
    private piButton: HTMLButtonElement | null = null;
    private piPanel: PiPanel | null = null;
    /** PI 助手设置（记录上限 / 刷新 / 字号 / 工具显示）✓ */
    private piSettings: PiAssistantSettings =
        normalizePiAssistantSettings({});
    private piModels: PiModelsDialog | null = null;
    private piSkills: PiSkillsDialog | null = null;
    /** 打开的 PI 会话标签：`id → {name, button, chat, messages}` */
    private readonly piTabs = new Map<string, {
        id: string;
        name: string;
        button: HTMLButtonElement;
        chat: PiChat;
    }>();
    private activePi = '';
    /**
     * 最近激活过的标签（`file:<path>` / `pi:<id>`，最新的在最前）✓
     *
     * ★ 用户 2026-12-18：关掉一个标签后要回到**上一次打开的**那个（文件 / 会话
     *   都算）。以前 `_closeTab()` 只回退到「最后打开的**文件**」→ 没有文件时
     *   直接清空 host → 编辑器一片空白 ✗
     */
    private readonly tabHistory: string[] = [];
    private piRows: PiSessionRow[] = [];
    /** 后端 `pi_sessions.defaultSession`（默认会话；侧栏「PI 助手打开 / 编辑器打开」用 ✓） */
    private piDefaultSession = '';
    private piOpenDefaultPending = false;
    /** 最近一次 `pi_models` / `pi_skills` 补丁（对话框后开也能立刻显示 ✓） */
    private piModelsPatch: Record<string, unknown> | null = null;
    private piSkillsPatch: Record<string, unknown> | null = null;
    private piStatusPatch: Record<string, unknown> | null = null;
    /** `pi` 装了没（`null` = 还不知道 → 先按可用处理 ✓） */
    private piInstalled: boolean | null = null;
    /** 后端没响应 PI 命令（1.5s 超时）✓ */
    private piOffline = false;
    /** 是不是「PI 独立界面」（同一个编辑器，隐藏桌面版专属功能 ✓） */
    private readonly piOnly: boolean;
    /** 本实例是否启用 PI 交互（图表编辑器 false：隐藏 PI 按钮 / 会话 / 发给 AI；模块不删 ✓） */
    readonly piEnabled: boolean;

    /** 方法形式暴露给懒加载代理 / app 广播过滤用 ✓ */
    piCapable(): boolean {
        return this.piEnabled;
    }
    /** 初始化页（独立界面的首页；不是页签 ✓） */
    private welcome: PiWelcome | null = null;
    /** 初始化页发送后、等新会话建好再发这句话 ✓ */
    private pendingPiSend = '';
    // ★ PI 页布局（用户 2026-11 要求：关掉 / 退出程序都要记住 ✓）
    private piSideWidth = 0;
    private piInputHeight = 0;
    /** 文件检查点：历史按钮 / 差异视图 / 回退 ✓ */
    private historyButton: HTMLButtonElement | null = null;
    /** D4：恢复中心（未保存草稿）与开发者工具菜单 ✓ */
    private draftsButton: HTMLButtonElement | null = null;
    private devButton: HTMLButtonElement | null = null;
    private draftTimers = new Map<string, number>();
    private checkpointDiffState: {
        kind: 'checkpoint' | 'proposal';
        path: string;
        checkpointId: string;
        proposalId?: string;
        previousText: string;
        previousSaved: string;
        banner: HTMLDivElement | null;
        fresh?: boolean;
        createdNew?: boolean;
    } | null = null;
    private pendingCheckpointDiff: {
        id: string;
        path: string;
        record: Record<string, unknown>;
    } | null = null;
    private pendingProposal: {
        id: string;
        path: string;
        patch: Record<string, unknown>;
    } | null = null;
    /** 输出区 : 输入框 的比例（用户 2026-11 要求：存比例，下次还原 ✓） */
    private piInputRatio = 0;
    private piLastSession = '';
    private piLastFile = '';
    /** 每个 PI 会话自己的跟随开关（默认关闭；只在 PI 独立页面启用）✓ */
    private piFollowSessions: Record<string, boolean> = {};
    private pendingFollowLocation: PiFollowLocation | null = null;
    private pendingFollowSession = '';
    private pendingFollowTimer: number | undefined;
    private pendingFollowOpen: PiFollowLocation | null = null;
    private followLastKey = '';
    private followLastAt = 0;
    /** 每个会话**没发出去的草稿**（文字 + 附件；用户 2026-11 要求 ✓） */
    private piDrafts: Record<string, unknown> = {};
    /** 每个会话输入框 ↑↓ 历史问题（最新 N 条，默认 10 ✓） */
    private piHistories: Record<string, string[]> = {};
    /** 后端设置到了没（没到就不自动恢复，免得白开一个空标签 ✗） */
    private piLayoutSeen = false;
    /** 上次存下来的 PI 页布局（分屏 / 标签 / 终端，来自 `pi_layout` ✓） */
    private piLayoutSaved: PiLayoutSnapshot | null = null;
    /** 最近一次写盘的 `pi_layout`（内容没变就别重复发 `set_setting` ✓） */
    private piLayoutSent = '';
    /** 正在按布局还原 → 中途别把「半成品」写回去 ✓ */
    private piLayoutRestoring = false;
    /** 已经恢复过上一次的会话 / 文件（只恢复一次 ✓） */
    private piRestored = false;
    private sideBox: HTMLDivElement | null = null;
    private side: HTMLDivElement | null = null;

    constructor(options: EditorPanelOptions) {
        this.options = options;
        this.piOnly = options.variant === 'pi';
        this.piEnabled = options.piEnabled !== false;
        this.formatOnSave = !!options.formatOnSave;
        this.keymapPreset = normalizeKeymapPreset(options.keymap);
        this.editorOptions = { ...(options.editorOptions || {}) };
        this._ensureStyle();
        this.element = document.createElement('div');
        this.element.className = 'desk-editor';
        this.element.style.position = 'relative';
        this.element.setAttribute('role', 'region');
        this.element.setAttribute('aria-label', 'Code Editor');
        // ★ 图表预览里 ← → 翻页 / Esc 关闭（捕获阶段，抢在 CodeMirror 前面 ✓）
        document.addEventListener('keydown', this.imageKeys, true);

        // ---- 左侧资源管理器 ---------------------------------------------
        const side = document.createElement('div');
        this.side = side;
        side.className = 'desk-editor-side';
        // PI 会话面板（懒创建，和文件树互换显示 ✓）
        this.sideHead = document.createElement('div');
        this.sideHead.className = 'desk-editor-sidehead';
        this.tree = document.createElement('div');
        this.tree.className = 'desk-editor-tree';
        // ★ 大纲（文档符号）：只有 .py 才有（jedi 的 documentSymbol ✓）
        this.outlineHead = document.createElement('div');
        this.outlineHead.className = 'desk-editor-sidehead desk-editor-outline-head';
        this.outlineHead.textContent = t('editor.outline');
        this.outline = document.createElement('div');
        this.outline.className = 'desk-editor-outline';
        // ★ 资源管理器与大纲之间可拖动调高度 ✓
        this.outlineResizer = document.createElement('div');
        this.outlineResizer.className = 'desk-editor-vresizer';
        this.outlineResizer.title = t('editor.outline.resize');
        try {
            const savedRatio = Number(window.localStorage.getItem(
                'desk.editor.outlineRatio') || 0);
            if (Number.isFinite(savedRatio)
                    && savedRatio >= 0.15 && savedRatio <= 0.8) {
                this.outlineRatio = savedRatio;
            }
        } catch { /* ignore */ }
        this.outlineResizer.addEventListener('pointerdown',
            (event: PointerEvent) => this._startOutlineResize(event));
        // 大纲点击 → 跳到对应行 / 会话节点 ✓
        this.symbolBox?.addEventListener('click', (event) => {
            const item = (event.target as HTMLElement).closest<HTMLElement>(
                '[data-symbol-path]');
            if (!item) return;
            const target = String(item.dataset.symbolPath || '');
            const line = Number(item.dataset.symbolLine || 0);
            if (this.symbolBox) this.symbolBox.style.display = 'none';
            this.options.onCommand('editor_open', { path: target });
            // 等文件打开 + 编辑器挂载后再跳行 ✓
            window.setTimeout(() => {
                const tab = this.open.get(target);
                const handle = tab?.editor.handle as unknown as {
                    jumpToLine?: (value: number) => void;
                } | null;
                handle?.jumpToLine?.(line);
            }, 900);
        });
        this.outline.addEventListener('click', (event) => {
            const chatItem = (event.target as HTMLElement).closest<HTMLElement>(
                '[data-outline-index]');
            if (chatItem) {
                const chat = this._activePiChat();
                chat?.jumpToOutline(Number(
                    chatItem.dataset.outlineIndex || 0));
                return;
            }
            const item = (event.target as HTMLElement).closest<HTMLElement>(
                '[data-outline-line]');
            if (!item) return;
            const current = this.open.get(this.activePath);
            const handle = current?.editor.handle as unknown as {
                jumpToLine?: (line: number) => void;
            } | null;
            handle?.jumpToLine?.(Number(item.dataset.outlineLine || 0));
        });
        side.append(this.sideHead, this.tree, this.outlineResizer,
                    this.outlineHead, this.outline);

        // ---- 右侧编辑区 -------------------------------------------------
        const main = document.createElement('div');
        main.className = 'desk-editor-main';
        const toolbar = document.createElement('div');
        toolbar.className = 'desk-editor-toolbar';
        toolbar.setAttribute('role', 'toolbar');
        toolbar.setAttribute('aria-label', 'Editor toolbar');
        // ① 「系统目录 ▾」放最左边：系统个人指标 / 系统个人策略（用户要求 ✓）
        const folderButton = this._button(t('editor.sidebar.systemDir'), (button) => {
            showMenuBelow(button, [
                // ★ 第一项：整个 personal 根目录（indicators + strategies 都在里面 ✓）
                { label: t('editor.sidebar.systemAll'),
                  run: () => this.options.onCommand(
                      'explorer_system_dir', { kind: 'all' }) },
                { label: t('editor.sidebar.systemIndicators'),
                  run: () => this.options.onCommand(
                      'explorer_system_dir', { kind: 'indicator' }) },
                { label: t('editor.sidebar.systemStrategies'),
                  run: () => this.options.onCommand(
                      'explorer_system_dir', { kind: 'strategy' }) },
                { label: '', separator: true },
                { label: t('editor.sidebar.otherDirs'), run: () => this.options.onCommand(
                    'explorer_pick', this._piFlag()) },
            ]);
        });
        const newButton = this._button(t('editor.toolbar.new'), (button) => {
            showMenuBelow(button, [
                { label: t('editor.new.file'), run: () => this._newEntry('new_file') },
                { label: t('editor.new.folder'), run: () => this._newEntry('new_folder') },
                { label: t('editor.new.indicatorTemplate'), separator: true,
                  run: () => this._newPersonal('indicator') },
                { label: t('editor.new.strategyTemplate'),
                  run: () => this._newPersonal('strategy') },
            ]);
        });
        this.saveButton = this._button(t('editor.toolbar.save'), () => this._save());
        this.saveButton.innerHTML = `${ICON_PENCIL}<span>${t('editor.toolbar.save')}</span>`;
        this.checkButton = this._button(t('editor.toolbar.check'), () => this._check());
        this.problemsButton = this._button(t('editor.toolbar.problems'),
            () => this._showProblems());
        this.problemsButton.classList.add('desk-editor-problems');
        this.problemsButton.title = t('editor.problems.title', {
            key: formatShortcutKeys('Ctrl+Shift+M'),
        });
        this.problemsButton.setAttribute('aria-label',
            t('editor.problems.aria'));
        this.formatButton = this._button(t('editor.toolbar.format'), () => this._format());
        this.externalButton = this._button(t('editor.toolbar.vscode'),
            () => this._openExternal());
        this.externalButton.classList.add('desk-editor-external');
        this.externalButton.title = t('editor.external.title', {
            key: formatShortcutKeys('Ctrl+Alt+O'),
        });
        this.externalButton.setAttribute('aria-label',
            t('editor.external.aria'));
        this.historyButton = this._button(t('editor.toolbar.history'),
            () => this._requestCheckpointList());
        this.historyButton.title = t('editor.history.title');
        this.draftsButton = this._button(t('editor.toolbar.drafts'), () => {
            this.options.onCommand('editor_drafts', {action: 'list'});
        });
        this.draftsButton.title = t('editor.drafts.title');
        this.devButton = this._button(t('editor.toolbar.dev'), (button) => {
            showMenuBelow(button, [
                { label: t('editor.dev.templates'),
                  run: () => this.options.onCommand('dev_tool', {
                      action: 'templates' }) },
                { label: t('editor.dev.reload'),
                  run: () => {
                      const path = this.activePath;
                      if (!path) {
                          this._toastTop('warning', t('editor.status.noFile'));
                          return;
                      }
                      this.options.onCommand('dev_tool', {
                          action: 'reload', path });
                  } },
                { label: t('editor.dev.attach'),
                  run: () => this.options.onCommand('dev_tool', {
                      action: 'attach_config', root: this.root || '' }) },
                { label: '', separator: true },
                { label: t('editor.dev.drafts'),
                  run: () => this.options.onCommand('editor_drafts', {
                      action: 'list' }) },
            ]);
        });
        this.devButton.title = t('editor.dev.title');
        this.addButton = this._button(t('editor.toolbar.addChart'),
            () => this._addToChart());
        // ★ 只读叠加：策略只画线、不跑 next / 不交易（本地图表可叠多个 ✓）
        this.overlayButton = this._button(t('editor.toolbar.overlay'),
            () => this._addToChart(
            undefined, true));
        this.overlayButton.title = t('editor.overlay.title');
        // ★ 「策略管理」紧跟在「加到图表」后面（用户要求 ✓）——
        //   和看盘窗口工具栏「指标 → 策略管理…」是**同一个弹窗**：
        //   列出所有图表（含多布局每格）已加载的策略，可改自动运行 / 实盘 ✓
        this.manageButton = this._button(t('editor.toolbar.manage'), () => {
            this.options.onCommand('strategy_manage', {});
        });
        this.manageButton.title = t('editor.manage.title');
        this.backtestButton = this._button(t('editor.toolbar.backtest'),
            () => this._strategyAction('backtest'));
        this.optimizeButton = this._button(t('editor.toolbar.optimize'),
            () => this._strategyAction('optimize'));
        this.backtestButton.title = t('editor.backtest.title');
        this.optimizeButton.title = t('editor.optimize.title');
        if (!this.options.onBacktest && !this.options.onOptimize) {
            this.backtestButton.style.display = 'none';
            this.optimizeButton.style.display = 'none';
        }
        // ★ 「策略实盘 / 模拟盘」：把当前策略文件**常驻运行**
        //   （`Bt(live=True)` + 快期模拟账号 → 真下单 ✓）
        //   「加到图表」只是图上回放（跑完就停），要连续交易点这里 ✓
        this.liveButton = this._button(t('editor.toolbar.live'), () => {
            const path = this.activePath;
            if (!path) {
                this._toastTop('warning', t('editor.status.noFile'));
                return;
            }
            // ★ 策略实盘会**真下单**（模拟号也会）；启动前必须人工确认 ✓
            const ok = window.confirm(t('editor.live.confirm'));
            if (!ok) return;
            this.options.onCommand('strategy_live_start',
                                   { file: path, confirm: true });
        });
        this.liveButton.title = t('editor.live.title');
        this.liveButton.classList.add('desk-editor-live');
        this.stopLiveButton = this._button(t('editor.toolbar.stopLive'), () => {
            // 不带 file = 停止并删除**所有**后台运行的策略实盘 ✓
            this.options.onCommand('strategy_live_stop', {});
        });
        this.stopLiveButton.title = t('editor.stopLive.title');
        // ★ 本地图表是离线 CSV → 策略实盘 / 停止都隐藏；
        //   实时图表 → 两个按钮都显示（停止在未运行时禁用）✓
        const allowLive = this.options.allowLive !== false;
        this.liveButton.style.display = allowLive ? '' : 'none';
        this.stopLiveButton.style.display = allowLive ? '' : 'none';
        this.stopLiveButton.disabled = true;
        const removeButton = this._button('', () => this._removeFile());
        removeButton.innerHTML = ICON_TRASH;
        removeButton.title = t('editor.delete.title');
        removeButton.setAttribute('aria-label', t('editor.delete.title'));
        const refreshButton = this._button('', () => this._refreshAll());
        refreshButton.innerHTML = ICON_REFRESH;
        refreshButton.title = t('editor.refresh.title');
        refreshButton.setAttribute('aria-label', t('editor.refresh.title'));
        // 「刷新指标策略」按用户要求删掉：
        // 个人指标 / 策略在打开「更多指标和策略」时才按目录扫描 ✓
        this.refreshPersonalButton = this._button('', () => undefined);
        this.refreshPersonalButton.style.display = 'none';
        const shotButton = this._button('', () => this._copyAll());
        shotButton.innerHTML = ICON_COPY;          // 复制图标（以前是相机 ✗）
        shotButton.title = t('editor.copyAll.title');
        shotButton.setAttribute('aria-label', t('editor.copyAll.title'));
        // 「帮助」放**最右边**（和 MiniQT 编辑器的帮助按钮一致 ✓）
        const helpButton = this._button(t('editor.toolbar.help'), () => {
            this.options.onCommand('editor_help', {});
        });
        helpButton.title = t('editor.help.title');
        helpButton.classList.add('desk-editor-help');
        this.tabs = document.createElement('div');
        this.tabs.className = 'desk-editor-tabs';
        // ★ 鼠标滚轮 → **横向翻页**（竖向滚轮也认；文件多了不用拖滚动条 ✓）
        const onTabWheel = (event: WheelEvent) => {
            // ★ 用**事件自己的**容器：分屏后有两个标签条，各自滚自己 ✓
            const host = ((event.currentTarget as HTMLElement | null)
                || this.tabs) as HTMLDivElement;
            const strip = host.classList?.contains('desk-editor-tabbar')
                ? (host.firstElementChild as HTMLElement | null) || host : host;
            if (strip.scrollWidth <= strip.clientWidth) return;
            const delta = event.deltaY || event.deltaX;
            if (!delta) return;
            event.preventDefault();
            strip.scrollLeft += delta;
        };
        this.tabs.addEventListener('wheel', onTabWheel, { passive: false });
        // ★ 标签单独一行（用户 2026-12-18）：工具栏只放按钮，标签挂在下面这条
        //   里 → 打开很多文件 / 会话也放得下（超了横向滚动 / 滚轮翻页）✓
        this.tabBar = document.createElement('div');
        this.tabBar.className = 'desk-editor-tabbar';
        this.tabBar.append(this.tabs);
        this.tabBar.addEventListener('wheel', onTabWheel,
                                     { passive: false });
        // ★ pane 1 的标签容器 / 标签条（真分屏：两个 pane 各自一条 ✓）
        this.tabsB = document.createElement('div');
        this.tabsB.className = 'desk-editor-tabs';
        this.tabsB.addEventListener('wheel', onTabWheel, { passive: false });
        this.tabBarB = document.createElement('div');
        this.tabBarB.className = 'desk-editor-tabbar';
        this.tabBarB.append(this.tabsB);
        this.tabBarB.hidden = true;
        this.tabBarB.addEventListener('wheel', onTabWheel, { passive: false });
        // ★ PI 独立界面：这些桌面专属按钮**隐藏**（不是删代码 ✓）
        if (this.piOnly) {
            for (const button of [this.addButton, this.overlayButton,
                                  this.manageButton, this.backtestButton,
                                  this.optimizeButton, this.liveButton,
                                  this.stopLiveButton, helpButton]) {
                button.style.display = 'none';
            }
        }
        // ★ 这里**只放工具按钮**；文件 / 会话标签在下面那条 `tabBar` 里 ✓
        toolbar.append(folderButton, newButton, this.saveButton,
                       this.checkButton, this.problemsButton, this.formatButton,
                       this.externalButton, this.historyButton,
                       this.draftsButton, this.devButton,
                       this.addButton,
                       this.overlayButton, this.manageButton,
                       this.backtestButton, this.optimizeButton,
                       this.liveButton, this.stopLiveButton,
                       removeButton, refreshButton, shotButton,
                       helpButton);

        // ★ 用户 2026-11-08：按钮名「符号」→「预览」（功能不变：跨文件符号预览）
        this.symbolButton = this._button(t('editor.toolbar.symbols'),
            () => this._toggleSymbols());
        this.symbolButton.title = t('editor.symbols.title', {
            key: formatShortcutKeys('Ctrl+T'),
        });
        this.symbolButton.style.display = 'none';
        toolbar.appendChild(this.symbolButton);
        this.symbolBox = document.createElement('div');
        this.symbolBox.className = 'desk-editor-symbols';
        this.symbolBox.style.display = 'none';
        // ---- v1.3.7：分屏 / 片段 / 调试 / AI / REPL ----
        // ★ 「分屏 ▾」菜单（用户 2026-12-18）：左右 / 上下 / 取消 ✓
        this.splitButton = this._button(t('editor.toolbar.split'), (button) => {
            showMenuBelow(button, [
                { label: t('editor.split.horizontal'),
                  run: () => this._setSplitMode('h') },
                { label: t('editor.split.vertical'),
                  run: () => this._setSplitMode('v') },
                { label: t('editor.split.off'),
                  run: () => this._setSplitMode('none') },
            ]);
        });
        this.splitButton.title = t('editor.split.title', {
            key: formatShortcutKeys('Ctrl+\\'),
        });
        toolbar.appendChild(this.splitButton);
        this.snippetButton = this._button(t('editor.toolbar.snippets'), (button) => {
            showMenuBelow(button, SNIPPETS.map((item) => ({
                label: t(item.label),
                run: () => this._insertSnippet(item.key),
            })));
        });
        this.snippetButton.title = t('editor.snippets.title');
        toolbar.appendChild(this.snippetButton);
        const debugButton = this._button(t('editor.toolbar.debug'),
            () => this._startDebug());
        debugButton.title = t('editor.debug.title');
        toolbar.appendChild(debugButton);
        // ★ 终端 + REPL 合成**一个**按钮：点了打开「上次用的页签」
        //   （没有就用终端）；右键可以直接选另一个页签 ✓
        const consoleButton = this._button(t('editor.toolbar.console'), () => {
            this.openConsole(this.consoleTab);
        });
        consoleButton.title = t('editor.console.title');
        consoleButton.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            showMenuBelow(consoleButton, [
                { label: t('editor.toolbar.console'), run: () => this.openConsole('terminal') },
                { label: 'REPL', run: () => this.openConsole('repl') },
            ]);
        });
        toolbar.appendChild(consoleButton);
        const aiButton = this._button(t('editor.toolbar.ai'), (button) => {
            const box = button.getBoundingClientRect();
            this._sendToAiMenu(box.left, box.bottom);
        });
        aiButton.title = t('editor.ai.title');
        if (this.piEnabled === false) aiButton.style.display = 'none';
        toolbar.appendChild(aiButton);
        this.previewButton = this._button(t('editor.toolbar.preview'),
            () => this._onPreviewButton());
        this.previewButton.title = t('editor.preview.title', {
            key: formatShortcutKeys('Ctrl+Shift+V'),
        });
        this.previewButton.style.display = 'none';
        toolbar.appendChild(this.previewButton);
        this.host = document.createElement('div');
        this.host.className = 'desk-editor-host';
        this.status = document.createElement('div');
        this.status.className = 'desk-editor-status';
        this.status.setAttribute('role', 'status');
        this.status.setAttribute('aria-live', 'polite');
        this.status.setAttribute('aria-atomic', 'true');
        this._writeStatus(t('editor.welcome', {
            save: formatShortcutKeys('Ctrl+S'),
        }));
        const body = document.createElement('div');
        body.className = 'desk-editor-body';
        // ★ 放大终端要把它藏起来（终端 ~ 上方工具栏之间那块 ✓）
        this.editorBody = body;
        // ★ 真分屏（用户 2026-12-18）：每个 pane = **自己的标签条 + 自己的编辑器**
        const paneWrap = document.createElement('div');
        paneWrap.className = 'desk-editor-panes';
        paneWrap.dataset.split = 'none';
        this.panesWrap = paneWrap;
        this.paneBoxA = document.createElement('div');
        this.paneBoxA.className = 'desk-editor-pane';
        this.paneBoxA.dataset.pane = '0';
        this.paneBoxA.append(this.tabBar, this.host);
        this.paneB = document.createElement('div');
        this.paneB.className = 'desk-editor-host desk-editor-pane-b';
        this.paneBoxB = document.createElement('div');
        this.paneBoxB.className = 'desk-editor-pane desk-editor-pane-second';
        this.paneBoxB.dataset.pane = '1';
        this.paneBoxB.style.display = 'none';
        this.paneBoxB.append(this.tabBarB, this.paneB);
        this.paneDivider = document.createElement('div');
        this.paneDivider.className = 'desk-editor-pane-divider';
        this.paneDivider.style.display = 'none';
        this._bindPaneDivider(this.paneDivider);
        paneWrap.append(this.paneBoxA, this.paneDivider, this.paneBoxB);
        // ★ 拖标签到另一个 pane（要求 4）✓
        this._bindPaneDrop(this.paneBoxA, 0);
        this._bindPaneDrop(this.paneBoxB, 1);
        body.append(paneWrap);
        // ★ PI 独立界面的初始化页（不是页签；没有会话时显示 ✓）
        if (this.piOnly) {
            this.welcome = new PiWelcome({
                theme: themeMode(this.options.theme),
                model: '',
                version: String(this.options.version || ''),
                piVersion: String(this.options.piVersion || ''),
                onModels: () => this._openPiModels(),
                onSend: (text) => this._sendFromWelcome(text),
                onOpenSession: (id) => this.openPiSession(id),
                onToast: (level, text) => this.options.onToast?.(
                    level, text),
                suggestions: [
                    t('读一下当前项目，告诉我可以改进什么'),
                    t('帮我写一个 MACD 金叉的指标'),
                    t('这个文件里的 bug 在哪？'),
                ],
            });
            this.welcome.element.style.display = 'none';
            body.appendChild(this.welcome.element);
        }
        // 右侧 dock（调试 / AI，默认收起 ✓）
        this.dock = document.createElement('div');
        this.dock.className = 'desk-editor-dock';
        this.dock.style.display = 'none';
        const dockHead = document.createElement('div');
        dockHead.className = 'desk-editor-dock-head';
        const debugTab = this._button(t('editor.dock.debug'), () => this._openDock());
        const dockClose = this._button('×', () => {
            if (this.dock) this.dock.style.display = 'none';
        });
        dockClose.classList.add('desk-editor-dock-close');
        dockHead.append(debugTab, dockClose);
        this.dockBody = document.createElement('div');
        this.dockBody.className = 'desk-editor-dock-body';
        this.dock.append(dockHead, this.dockBody);
        body.appendChild(this.dock);
        // 底部控制台（终端 / REPL 两个页签，默认收起 ✓）
        this.consolePane = document.createElement('div');
        this.consolePane.className = 'desk-editor-repl desk-editor-console';
        this.consolePane.style.display = 'none';
        const consoleHead = document.createElement('div');
        consoleHead.className = 'desk-editor-console-head';
        const makeTab = (label: string, key: 'terminal' | 'repl') => {
            const button = this._button(label, () => this.openConsole(key));
            button.classList.toggle('on', this.consoleTab === key);
            return button;
        };
        const terminalTab = makeTab(t('editor.console.tabTerminal'), 'terminal');
        const replTab = makeTab('REPL', 'repl');
        const consoleClose = this._button('×', () => {
            // ★ 放大着关掉 → 先把编辑区放回来（不然整页只剩一条状态栏 ✗）
            if (this.consoleMax) {
                this.consoleMax = false;
                this._syncConsoleMax();
            }
            if (this.consolePane) this.consolePane.style.display = 'none';
            this.consoleOn = false;
            this.consoleTab = this.consoleTab || 'terminal';
            this.touchPiLayout();
        });
        consoleClose.classList.add('desk-editor-dock-close');
        consoleClose.classList.add('desk-editor-console-close');
        consoleClose.title = t('editor.console.closeTitle');
        // ★ 2026-12-19（用户）：× 左边一个「放大 / 恢复」✓
        const expandBtn = this._button('⤢', () => this._toggleConsoleMax());
        expandBtn.classList.add('desk-editor-console-max');
        expandBtn.title = t('editor.console.maxTitle');
        expandBtn.setAttribute('aria-label', t('editor.console.maxAria'));
        this.consoleMaxButton = expandBtn;
        consoleHead.append(terminalTab, replTab);
        this.terminalOutput = document.createElement('div');
        this.terminalOutput.className = 'desk-editor-repl-out';
        // ★ 真终端（xterm.js）容器：`display:none` 起，等 `terminal_mode{pty}`
        //   说「后端是真 PTY」再显示（老 UI 同时隐藏 ✓）
        this.xtermHost = document.createElement('div');
        this.xtermHost.className = 'desk-editor-xterm-host';
        this.xtermHost.style.display = 'none';
        this.replOutput = document.createElement('div');
        this.replOutput.className = 'desk-editor-repl-out';
        this.replOutput.style.display = 'none';
        const terminalRow = document.createElement('div');
        terminalRow.className = 'desk-editor-repl-row';
        const terminalPrompt = document.createElement('span');
        terminalPrompt.className = 'desk-editor-repl-prompt';
        terminalPrompt.textContent = '$';
        this.terminalInput = document.createElement('input');
        this.terminalInput.className = 'desk-editor-repl-input';
        this.terminalInput.placeholder = t('editor.terminal.placeholder');
        this.terminalOutput.addEventListener('scroll', () => {
            const node = this.terminalOutput;
            if (!node) return;
            this.terminalPinned = node.scrollHeight - node.scrollTop
                - node.clientHeight < 24;
        });
        this.terminalInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                this._sendTerminal(this.terminalInput?.value || '');
            } else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
                event.preventDefault();
                this._historyStep(this.terminalInput, this.terminalHistory,
                                  event.key === 'ArrowUp', 'terminal');
            }
        });
        this.terminalPromptEl = terminalPrompt;
        terminalRow.append(terminalPrompt, this.terminalInput);
        const replRow = document.createElement('div');
        replRow.className = 'desk-editor-repl-row';
        replRow.style.display = 'none';
        const prompt = document.createElement('span');
        prompt.className = 'desk-editor-repl-prompt';
        prompt.textContent = '>>>';
        this.replInput = document.createElement('input');
        this.replInput.className = 'desk-editor-repl-input';
        this.replInput.placeholder = t('editor.repl.placeholder');
        this.replInput.addEventListener('keydown', (event) => {
            if (event.key === 'Enter') {
                event.preventDefault();
                this._sendRepl(this.replInput?.value || '');
            } else if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
                event.preventDefault();
                this._historyStep(this.replInput, this.replHistory,
                                  event.key === 'ArrowUp', 'repl');
            }
        });
        replRow.append(prompt, this.replInput);
        const consoleActions = document.createElement('div');
        consoleActions.className = 'desk-editor-console-actions';
        const addAction = (label: string, run: () => void) => {
            const button = this._button(label, run);
            button.style.height = '20px';
            button.style.fontSize = '11px';
            consoleActions.appendChild(button);
        };
        addAction(t('editor.console.clear'), () => {
            if (this.terminalOutput) this.terminalOutput.textContent = '';
            if (this.replOutput) this.replOutput.textContent = '';
        });
        addAction(t('editor.console.switchShell'), () => {
            const anchor = this.consolePane as HTMLElement | null;
            if (!anchor) return;
            const box = anchor.getBoundingClientRect();
            showMenuBelow(this._anchor(box.right - 120, box.bottom - 30), [
                { label: t('editor.shell.systemDefault'), run: () => this._reopenTerminal('') },
                { label: 'cmd.exe', run: () => this._reopenTerminal('cmd.exe /Q /K') },
                { label: 'PowerShell', run: () => this._reopenTerminal(
                    'powershell.exe -NoLogo -NoExit') },
                { label: 'bash（Git Bash / WSL）', run: () => this._reopenTerminal('bash -l') },
            ]);
        });
        addAction(t('editor.console.interrupt'), () => {
            this.options.onCommand('terminal_signal', { signal: 'ctrl-c' });
        });
        addAction(t('editor.console.restart'), () => {
            this.options.onCommand('terminal_restart', {});
        });
        addAction(t('editor.console.systemTerminal'), () => {
            this.options.onCommand('terminal_system', {});
        });
        // ★ 放大按钮紧挨着 × 左边 ✓
        consoleHead.append(consoleActions, expandBtn, consoleClose);
        // ★ 拖动上沿改高度（默认 220px；限制 120px ~ 视口 75% ✓）
        const resize = document.createElement('div');
        resize.className = 'desk-editor-console-resize';
        resize.title = t('editor.console.resizeTitle');
        resize.addEventListener('mousedown', (event) => {
            event.preventDefault();
            const pane = this.consolePane;
            if (!pane) return;
            // ★ 放大着拖上沿 → 先恢复（高度从当前值继续拖 ✓）
            if (this.consoleMax) {
                this.consoleMax = false;
                this._syncConsoleMax();
            }
            const startY = event.clientY;
            const startHeight = pane.getBoundingClientRect().height
                || this.consoleHeight;
            const move = (moveEvent: MouseEvent) => {
                const next = Math.max(120, Math.min(
                    window.innerHeight * 0.75,
                    startHeight + (startY - moveEvent.clientY)));
                this.consoleHeight = next;
                pane.style.height = `${next}px`;
            };
            const up = () => {
                document.removeEventListener('mousemove', move);
                document.removeEventListener('mouseup', up);
                document.body.classList.remove('desk-resizing-v');
                this.touchPiLayout();
            };
            document.addEventListener('mousemove', move);
            document.addEventListener('mouseup', up);
            document.body.classList.add('desk-resizing-v');
        });
        this.consolePane.style.height = `${this.consoleHeight}px`;
        this.consolePane.append(resize, consoleHead, this.xtermHost,
                                this.terminalOutput, this.replOutput,
                                terminalRow, replRow);
        this.consoleRows = { terminal: terminalRow, repl: replRow };
        this.consoleTabs = { terminal: terminalTab, repl: replTab };
        main.append(toolbar, body, this.consolePane, this.status);
        // ★ 左侧资源管理器 / PI 会话栏 ↔ 右侧编辑 / 对话窗口：可拖动调宽，
        //   最大 400px；宽度记忆在 localStorage ✓
        const resizer = document.createElement('div');
        resizer.className = 'desk-editor-resizer';
        resizer.title = t('editor.side.resizeTitle');
        const clampSide = (value: number): number => {
            const width = Math.max(160, Math.min(400, Math.round(value)));
            side.style.flex = `0 0 ${width}px`;
            side.style.width = `${width}px`;
            return width;
        };
        let sideWidth = 220;
        // ★ PI 独立界面：左栏宽度**单独存**（不影响图表里的编辑器 ✓）
        const widthKey = this.options.piRoot ? 'desk.pi.sideWidth'
            : 'desk.editor.sideWidth';
        try {
            const saved = Number(window.localStorage.getItem(widthKey) || 0);
            if (Number.isFinite(saved) && saved >= 160) {
                sideWidth = Math.min(400, saved);
            }
        } catch { /* ignore */ }
        if (this.options.piRoot && this.piSideWidth >= 160) {
            sideWidth = Math.min(400, this.piSideWidth);
        }
        this.sideBox = side;
        sideWidth = clampSide(sideWidth);
        resizer.addEventListener('pointerdown', (event: PointerEvent) => {
            if (event.button !== 0) return;
            event.preventDefault();
            const startX = event.clientX;
            const startWidth = side.getBoundingClientRect().width || sideWidth;
            const move = (ev: PointerEvent) => {
                sideWidth = clampSide(startWidth + ev.clientX - startX);
            };
            const up = () => {
                document.removeEventListener('pointermove', move);
                document.removeEventListener('pointerup', up);
                document.removeEventListener('pointercancel', up);
                document.body.classList.remove('desk-resizing-h');
                try {
                    window.localStorage.setItem(widthKey, String(sideWidth));
                } catch { /* ignore */ }
                // ★ 写回后端设置（程序关掉再开也记得 ✓）
                if (this.options.piRoot) {
                    this.piSideWidth = sideWidth;
                    this.options.onCommand('set_setting',
                                           { key: 'pi_side_width',
                                             value: sideWidth });
                }
            };
            document.addEventListener('pointermove', move);
            document.addEventListener('pointerup', up);
            document.addEventListener('pointercancel', up);
            document.body.classList.add('desk-resizing-h');
        });
        this.element.append(side, resizer, main);

        // 点哪个 pane 就激活哪个（输入焦点也跟着 ✓）
        // ★ 2026-12-19（用户要求 2）：激活态一变，「当前标签」也要跟着换到这一栏
        //   —— 以前只换下划线，`activePath` 还是另一栏的文件 →
        //   在右栏里 Ctrl+S / 右键菜单 / 格式化 全作用到左栏那个文件上 ✗
        const focusPane = (index: number) => {
            if (!this.splitOn && index === 1) return;
            const switched = this.activePane !== index;
            this.activePane = index;
            const moved = this._syncPaneActiveTab(index);
            if (!switched && !moved) return;
            this._syncActivePane();
            this._renderTabs();
        };
        this.paneBoxA?.addEventListener('mousedown', () => focusPane(0));
        this.paneBoxB?.addEventListener('mousedown', () => focusPane(1));
        // 编辑器区域的右键菜单（添加到图表 / 格式化 / 语法检测 / 剪切 / 复制…）
        // ★ 2026-12-19（用户要求 2）：**两个分屏都接**。以前只给 pane 0 接了 →
        //   在另一个分屏里右键，弹出来的是 QtWebEngine 的原始菜单 ✗
        for (const pane of [0, 1]) {
            const host = this._paneHost(pane);
            if (!host) continue;
            host.addEventListener('contextmenu', (event) => {
                if (pane === 1 && !this.splitOn) return;
                // 这一栏是 PI 会话 / 空栏 → 不拦（会话里右键 = 粘贴 ✓）
                const path = String(this.panePath[pane] || '');
                if (!path || !this.open.has(path)) return;
                const node = event.target as HTMLElement | null;
                if (node && typeof node.closest === 'function'
                        && node.closest('.desk-pi-chat, .desk-pi-composer')) {
                    return;
                }
                event.preventDefault();
                focusPane(pane);        // 先把「当前标签」切到这一栏 ✓
                this._editorMenu(event.clientX, event.clientY);
            });
        }
        // Ctrl+\ 分屏开关（和 VS Code 的习惯一致 ✓）
        // ★ 2026-12-19（用户要求 3）：菜单 / 按钮上**写着却没绑**的键位补上 ✓
        //   F2 重命名 · Shift+F12 查找引用 · Ctrl+Shift+V Markdown 预览 ·
        //   Ctrl+T 工作区符号（和 VS Code 一样 ✓）
        this.element.addEventListener('keydown', (event) => {
            if (event.defaultPrevented) return;   // 编辑器（CodeMirror）已接手 ✓
            // ★ CJK 输入法组合期间不触发面板快捷键（IME 安全 ✓）
            if (event.isComposing || event.keyCode === 229) return;
            const ctrl = event.ctrlKey || event.metaKey;
            if (ctrl && event.key === BACKSLASH && !event.shiftKey) {
                event.preventDefault();
                this._toggleSplit();
                return;
            }
            const key = String(event.key || '');
            const lower = key.toLowerCase();
            const rename = key === 'F2';
            const refs = key === 'F12' && event.shiftKey;
            const preview = ctrl && event.shiftKey && lower === 'v';
            const symbols = ctrl && !event.shiftKey && !event.altKey
                && lower === 't';
            const problems = ctrl && event.shiftKey && !event.altKey
                && lower === 'm';
            const external = ctrl && event.altKey && !event.shiftKey
                && lower === 'o';
            const quickFix = ctrl && !event.altKey
                && (key === '.' || event.code === 'Period');
            if (!rename && !refs && !preview && !symbols && !problems
                    && !external && !quickFix) return;
            // 终端 / REPL / 搜索框里不抢（那里这些键另有用途 ✓）
            const node = event.target as HTMLElement | null;
            const tag = String((node && node.tagName) || '').toUpperCase();
            const inEditor = !!(node && typeof node.closest === 'function'
                && node.closest('.cm-editor'));
            if (!inEditor && (tag === 'INPUT' || tag === 'TEXTAREA'
                    || (node && node.isContentEditable))) {
                return;
            }
            event.preventDefault();
            if (rename) this._renameSymbol();
            else if (refs) this._findReferences();
            else if (preview) this._togglePreview();
            else if (problems) this._showProblems();
            else if (external) this._openExternal();
            else if (quickFix) this.quickFix();
            else this._toggleSymbols();
        });
        this._bindUnloadGuard();
        this._renderEmpty(t('editor.loadingDir'));
        // ★ 资源管理器**空白处**右键：新建文件 / 新建文件夹（用户要求 ✓）
        this.tree.addEventListener('contextmenu', (event) => {
            if ((event.target as HTMLElement).closest('.desk-editor-node')) {
                return;                    // 点在文件 / 文件夹上 → 用那一行的菜单
            }
            event.preventDefault();
            const base = this.activeDir || this.root;
            showMenuBelow(this._anchor(event.clientX, event.clientY), [
                { label: t('editor.menu.newFile'), run: () => this._newEntryAt('new_file', base) },
                { label: t('editor.menu.newFolder'),
                  run: () => this._newEntryAt('new_folder', base) },
                { label: '', separator: true },
                { label: t('editor.menu.refresh'), run: () => this._refreshAll() },
            ]);
        });
        void ICON_ERASER;
    }

    // ------------------------------------------------------------ 生命周期
    show(): void {
        this.element.style.display = 'flex';
        window.setTimeout(() => {
            this.applyOutlineRatio();
            this._refreshOutline();
        }, 0);
        // ★ 用户 2026-11-08：PI 页打开时如果**一个页签都没有**，
        //   必须显示初始化页（以前什么都不调 → 一片空白 ✗）
        this._syncWelcome();
        if (!this.mounted) {
            this.mounted = true;
            const hint = this.options.piRoot
                ? String(this.options.rootHint || '') : '';
            this.options.onCommand('explorer_list',
                                   hint ? { path: hint } : {});
            if (this.piEnabled !== false && this.options.piRoot && !this.piModelsPatch) {
                this.options.onCommand('pi_models', {});
            }
            // ★ PI 装了没（没装 → PI 按钮禁用 + tooltip 提示 ✓）
            if (this.piEnabled !== false) this.options.onCommand('pi_status', {});
            // ★ 恢复**上次打开的文件**（资源管理器根目录后端已按
            //   `settings.explorer_root` 恢复 ✓）——只在第一次显示时做，
            //   文件不在了后端会静默忽略 ✓
            // ★ PI 页例外：它按自己的 `pi_last_session` / `pi_last_file`
            //   恢复（`_restorePiLast` ✓），不要开成图表页那个编辑器上次的文件 ✗
            if (!this.options.piRoot) {
                this.options.onCommand('editor_restore', {});
            }
        }
        if (this.piOnly) {
            // ★ PI 独立界面：左侧固定「PI 会话」，没有会话时右侧是初始化页 ✓
            if (!this.piPanel) {
                this.piOpen = false;
                this.togglePiPanel();
            }
            // ★ 布局 + 上次会话 / 文件恢复（设置还没到就等 `applyPiLayout` ✓）
            this._restorePiLast();
            this._syncWelcome();
            this.welcome?.focus();
            return;
        }
        this._activeEditor()?.focus();
    }

    hide(): void {
        // ★ 用户 2026-11 要求：PI 页关掉（或程序退出）前**保存布局** ✓
        this.savePiLayout();
        this.element.style.display = 'none';
    }

    /** 窗口尺寸变化 → 编辑器 / 当前 PI 对话重新铺满 ✓ */
    resize(): void {
        this.element.style.width = '100%';
        this.element.style.height = '100%';
        this.applyOutlineRatio();
        // 触发一次布局读取，让 CodeMirror / chat 的 flex 容器立即重排
        void this.element.getBoundingClientRect();
        const chat = this.piTabs.get(this.activePi)?.chat as unknown as {
            resize?: () => void;
        } | undefined;
        chat?.resize?.();
    }

    setTheme(theme: 'light' | 'dark'): void {
        this.options.theme = theme;
        for (const tab of this.open.values()) tab.editor.setTheme(theme);
        // ★ 真终端 xterm 也要跟随应用主题（之前只改了编辑器 → 终端一直浅色 ✗）
        this.xtermView?.setTheme(theme);
    }

    // ------------------------------------------------------------ 后端补丁
    /** `{type:'explorer'}` → 目录内容 ✓ */
    setExplorer(data: ExplorerData): void {
        if (!data || !data.ok) {
            this._renderEmpty(data?.error || t('editor.dirReadFailed'));
            return;
        }
        const previousRoot = this.root;
        this.root = data.root || this.root;
        // ★ PI 独立界面：记住自己的目录（`pi_root`），不碰全局 ✓
        if (this.options.piRoot && this.root && this.root !== previousRoot) {
            this.options.onCommand('set_setting',
                                   { key: 'pi_root', value: this.root });
        }
        // ★ 资源管理器切了目录 → PI 会话列表跟着切（双向同步 ✓）
        if (this.piEnabled !== false && this.piPanel) {
            this.piPanel.setProject(this.root);
            if (previousRoot && previousRoot !== this.root) {
                this.options.onCommand('pi_sessions', {});
            }
        }
        const path = data.path || this.root;
        this.children.set(path, data.items || []);
        if (path !== this.root) this.expanded.add(path);
        if (!this.activeDir) this.activeDir = path;
        // 后端有时只推**子目录**（比如新建文件后推父目录）→ 根目录列表还没拿到
        // 就补一次请求，否则树是空的 ✗
        if (!this.children.has(this.root)) {
            this.options.onCommand('explorer_list', { path: this.root });
        }
        this._renderTree();
        // ★ 有"待定位"的文件 → 目录加载完继续展开 / 滚动 ✓
        if (this.pendingReveal) {
            const pending = this.pendingReveal;
            this.pendingReveal = '';
            this.revealInExplorer(pending);
        }
        // 根目录一变就查一次：是不是「我的脚本 / 我的策略」目录 ✓
        if (path === this.root) this._syncPersonal(this.root);
        this.sideHead.title = this.personalKind
            ? t('editor.explorer.currentPersonal') : '';
    }

    /** `{type:'editor_file'}` → 打开 / 切换标签 ✓ */
    setFile(file: { path?: string; name?: string; kind?: string;
                    text?: string; new?: boolean; temp?: boolean;
                    suggested?: string; data?: string; mime?: string;
                    size?: number; mtime?: number;
                    draft?: { text?: string; updated?: number;
                              base_mtime?: number } | null }): void {
        const path = String(file.path || '');
        if (!path) return;
        // ★ 用户 2026-11：「至少可以支持图表的打开」→ 图片 / 图表走**只读预览** ✓
        if (file.kind === 'image' && file.data) {
            this._takePendingFollow(path);
            this.pendingPane = -1;      // 图片是浮层预览 → 别把 pane 留给下一个文件 ✓
            // 后端一并给了 `siblings`（同目录所有图片）→ 左右箭头翻页 ✓
            this.showImagePreview({
                path,
                name: String(file.name || ''),
                data: String(file.data),
                siblings: (file as {
                    siblings?: Array<{ name: string; path: string }>;
                }).siblings,
                index: Number((file as { index?: number }).index ?? -1),
            });
            return;
        }
        // ★ 打开的是文本文件 → 先把图片预览收起来（不然浮层盖住编辑器 ✗）
        this.hideImagePreview();
        const follow = this._takePendingFollow(path);
        if (this.open.has(path)) {
            const tab = this.open.get(path)!;
            const incoming = typeof file.text === 'string' ? file.text : '';
            // 智能体写盘后跟随：已打开且没有未保存修改 → 刷新成磁盘新内容 ✓
            if (follow && incoming !== tab.text && tab.text === tab.saved) {
                tab.text = incoming;
                tab.saved = incoming;
                tab.editor.setValue(incoming);
                tab.mtime = Number(file.mtime || 0);
                tab.baseMtime = tab.mtime;
                this._renderTabs();
            }
            const draftText = file.draft && typeof file.draft.text === 'string'
                ? file.draft.text : '';
            if (draftText && draftText !== tab.text
                    && tab.text === tab.saved) {
                tab.text = draftText;
                tab.editor.setValue(draftText);
                this._renderTabs();
                this._showDraftBanner(path, file.draft);
            }
            // ★ 恢复布局时：这个文件上次在哪个 pane（`undefined` = 老规矩）✓
            const openForced = this.pendingFilePane.get(path);
            if (openForced !== undefined) this.pendingFilePane.delete(path);
            this._activate(path, openForced, !follow);
            if (follow) this._revealFollowLocation(path, follow);
            this._maybePendingCheckpointDiff(path);
            this._maybePendingProposal(path);
            const read = this.pendingAiRead;
            if (read && read.path === path) {
                this.pendingAiRead = null;
                this._pushToAi(read.target, 'file', path,
                               this._fileText(path));
            }
            return;
        }
        const name = String(file.name || path.split(/[\\/]/).pop() || '');
        const diskText = String(file.text || '');
        const draftText = file.draft && typeof file.draft.text === 'string'
            ? file.draft.text : '';
        const text = draftText && draftText !== diskText
            ? draftText : diskText;
        const kind = file.kind === 'strategy'
            || /class\s+\w+\s*\([^)]*Strategy[^)]*\)/.test(diskText)
            ? 'strategy'
            : (file.kind === 'indicator' ? 'indicator' : 'file');
        const editor = new CodeEditor({
            parent: document.createElement('div'),
            value: text,
            theme: this.options.theme,
            // ★ 绝对路径 + LSP 地址：补全 / 悬停 / 跳转 / 语法浪线都靠它 ✓
            path,
            lsp: this.options.lsp?.(),
            onLspStatus: (statusText, level) => this._setLspStatus(
                statusText, level),
            // 跨文件 F12 / Ctrl+点击：打开目标文件再跳行 ✓
            onOpenLocation: (targetPath, line) => this._openAt(targetPath,
                                                               line),
            onCursor: (line, column) => this._setCursor(line, column),
            // ★ 行号左侧点一下 → 打 / 取消断点（v1.3.7 断点调试 ✓）
            onGutterClick: (line) => this._toggleBreakpoint(path, line),
            onChange: (value) => this._onChange(path, value),
            onSave: () => this._save(),
            onNotify: (text) => this._writeStatus(text),
            ...this.editorOptions,
            keymap: this.keymapPreset,
            onDiagnostics: (count) => {
                const current = this.open.get(path);
                if (current) current.diagCount = count;
                if (this.activePath === path) this._setProblemCount(count);
            },
        });
        const button = document.createElement('button');
        button.className = 'desk-editor-tab';
        const label = document.createElement('span');
        label.textContent = name;
        const close = document.createElement('span');
        close.className = 'x';
        close.textContent = '×';
        close.addEventListener('click', (event) => {
            event.stopPropagation();
            this._closeTab(path);
        });
        button.append(label, close);
        button.addEventListener('click', () => this._activate(path));
        // ★ 放进**目标 pane** 的标签条（要求 1/2：每个 pane 自己的标签 ✓）
        let targetPane = this.pendingPane === 1 && this.splitOn ? 1 : 0;
        // ★ 恢复布局：这个文件上次在哪个 pane 就放回哪个 ✓
        const forcedPane = this.pendingFilePane.get(path);
        if (forcedPane !== undefined) {
            this.pendingFilePane.delete(path);
            targetPane = this.splitOn && forcedPane === 1 ? 1 : 0;
        }
        this.pendingPane = -1;
        this._setTabPane(this._tabKeyOfFile(path), targetPane);
        this._bindTabDrag(button, this._tabKeyOfFile(path));
        this._tabStrip(targetPane)?.appendChild(button);
        this._syncTabBar();
        this._revealTab(button);
        const mtime = Number(file.mtime || 0);
        this.open.set(path, { path, name, kind, text, saved: diskText, editor,
            button, temp: !!file.temp, suggested: String(file.suggested || ''),
            mtime, baseMtime: mtime });
        // ★ 后端 LSP 可能晚一两拍才就绪 → 建好编辑器后补连（用户实测 ✗）
        if (!editor.hasLsp) this._scheduleLspRetry();
        this.activeDir = path.replace(/[\\/][^\\/]*$/, '');
        this._activate(path, undefined, !follow);
        if (draftText && draftText !== diskText) {
            this._showDraftBanner(path, file.draft);
        }
        if (follow) this._revealFollowLocation(path, follow);
        this._maybePendingCheckpointDiff(path);
        this._maybePendingProposal(path);
    }

    /** 图片 / 图表预览的浮层（只读；不动页签 / 不动编辑器 ✓） */
    private imageBox: HTMLDivElement | null = null;
    /** 同一个目录里的**全部图片**（← → 翻页用）✓ 用户 2026-11 要求 */
    private imageList: Array<{ name: string; path: string }> = [];
    /** 当前显示的是名单里第几张（-1 = 名单没对不上） */
    private imageAt = -1;
    /**
     * 预览里按 ← / → 翻页、Esc 关闭 ✓
     *
     * 用**捕获**阶段 + `stopPropagation`：不然 CodeMirror 会先把方向键吃掉 ✗
     */
    private readonly imageKeys = (event: KeyboardEvent): void => {
        const box = this.imageBox;
        if (!box || box.style.display === 'none') return;
        const target = event.target as HTMLElement | null;
        const tag = String(target?.tagName || '').toUpperCase();
        if (tag === 'INPUT' || tag === 'TEXTAREA'
            || target?.isContentEditable) return;
        if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
            event.preventDefault();
            event.stopPropagation();
            this.stepImage(event.key === 'ArrowLeft' ? -1 : 1);
            return;
        }
        if (event.key === 'Escape') {
            event.preventDefault();
            event.stopPropagation();
            this.hideImagePreview();
        }
    };

    /** 造一次预览浮层（结构：标题栏 + 舞台[正文 + 左右箭头 + 底部提示] ✓） */
    private buildImageBox(): HTMLDivElement {
        const box = document.createElement('div');
        box.className = 'desk-editor-image';
        box.style.display = 'none';
        const head = document.createElement('div');
        head.className = 'desk-editor-image-head';
        const title = document.createElement('span');
        title.className = 'desk-editor-image-name';
        // 「3 / 12」——目录里第几张 ✓
        const count = document.createElement('span');
        count.className = 'desk-editor-image-count';
        const open = document.createElement('button');
        open.className = 'desk-editor-image-btn';
        open.textContent = t('editor.image.openWindow');
        open.addEventListener('click', () => {
            window.open(String(box.dataset.data || ''), '_blank');
        });
        const close = document.createElement('button');
        close.className = 'desk-editor-image-btn';
        close.textContent = t('editor.image.close');
        close.addEventListener('click', () => this.hideImagePreview());
        head.append(title, count, open, close);

        const stage = document.createElement('div');
        stage.className = 'desk-editor-image-stage';
        const body = document.createElement('div');
        body.className = 'desk-editor-image-body';
        const img = document.createElement('img');
        img.className = 'desk-editor-image-img';
        body.appendChild(img);
        // ★ 左右箭头 → 翻**这个目录里所有图片** ✓
        const prev = document.createElement('button');
        prev.className = 'desk-editor-image-nav prev';
        prev.textContent = '‹';
        prev.title = t('editor.image.prev');
        prev.addEventListener('click', () => this.stepImage(-1));
        const next = document.createElement('button');
        next.className = 'desk-editor-image-nav next';
        next.textContent = '›';
        next.title = t('editor.image.next');
        next.addEventListener('click', () => this.stepImage(1));
        const hint = document.createElement('div');
        hint.className = 'desk-editor-image-hint';
        hint.textContent = t('editor.image.hint');
        stage.append(body, prev, next, hint);
        box.append(head, stage);
        this.element.appendChild(box);
        return box;
    }

    /** 打开图片预览（PNG / JPG / GIF / WEBP / SVG…）✓ */
    showImagePreview(file: {
        path: string; name?: string; data: string;
        siblings?: Array<{ name: string; path: string }>;
        index?: number;
    }): void {
        const path = String(file.path || '');
        const name = String(file.name || path.split(/[\\/]/).pop() || '');
        const data = String(file.data || '');
        const box = this.imageBox || this.buildImageBox();
        this.imageBox = box;
        box.dataset.data = data;
        const title = box.querySelector('.desk-editor-image-name') as
            HTMLElement | null;
        if (title) {
            title.textContent = name;
            title.title = path;
        }
        const img = box.querySelector('.desk-editor-image-img') as
            HTMLImageElement | null;
        if (img) {
            img.src = data;
            img.alt = name;
        }
        // ---- 翻页名单（后端 `personal.read_image` 给的「同目录所有图片」）----
        const list = Array.isArray(file.siblings)
            ? file.siblings
                .map((item) => ({
                    name: String(item?.name || ''),
                    path: String(item?.path || ''),
                }))
                .filter((item) => !!item.path)
            : [];
        this.imageList = list;
        let at = list.findIndex(
            (item) => item.path.toLowerCase() === path.toLowerCase());
        if (at < 0 && typeof file.index === 'number') at = file.index;
        this.imageAt = at;
        const many = list.length > 1;
        const count = box.querySelector('.desk-editor-image-count');
        if (count) {
            count.textContent = many && at >= 0
                ? `${at + 1} / ${list.length}` : '';
        }
        box.querySelectorAll('.desk-editor-image-nav').forEach((node) => {
            (node as HTMLElement).hidden = !many;
        });
        const hint = box.querySelector('.desk-editor-image-hint');
        if (hint) (hint as HTMLElement).hidden = !many;
        box.style.display = 'flex';
        this._writeStatus(many && at >= 0
            ? t('editor.image.status', {
                name, at: at + 1, total: list.length,
            })
            : t('editor.image.statusSingle', { name }));
    }

    /** 翻到上一张 / 下一张（`delta` = -1 / +1；到头会绕回去 ✓） */
    private stepImage(delta: number): void {
        const list = this.imageList;
        if (list.length < 2 || this.imageAt < 0) return;
        const next = (this.imageAt + delta + list.length) % list.length;
        const target = list[next];
        if (!target || target.path === list[this.imageAt]?.path) return;
        // 让后端重新读那张图（走同一条 `editor_open` → `editor_file` 链路 ✓）
        this.options.onCommand('editor_open', { path: target.path });
    }

    /** 关掉图片预览 ✓ */
    hideImagePreview(): void {
        if (this.imageBox) this.imageBox.style.display = 'none';
    }

    markSaved(path: string, text?: string, mtime?: number): void {
        const tab = this.open.get(String(path || ''));
        if (!tab) return;
        if (text !== undefined) tab.text = text;
        tab.saved = tab.text;
        if (mtime !== undefined && Number.isFinite(Number(mtime))
                && Number(mtime) > 0) {
            tab.mtime = Number(mtime);
            tab.baseMtime = tab.mtime;
        }
        this._clearDraftTimer(tab.path);
        tab.draftBanner?.remove();
        tab.draftBanner = null;
        tab.conflictBanner?.remove();
        tab.conflictBanner = null;
        this._renderTabs();
    }

    setCheck(path: string, result: EditorCheckResult): void {
        const tab = this.open.get(String(path || ''));
        if (!tab) return;
        this._writeStatus('');
        if (result?.ok) {
            const ok = document.createElement('span');
            ok.className = 'ok';
            ok.textContent = t('editor.syntax.ok');
            this.status.append(ok);
            const names = (result.defines || [])
                .map((item) => `${item.name}（${item.kind}）`).join('、');
            if (names) {
                const about = document.createElement('span');
                about.textContent = t('editor.syntax.defines', {
                names,
            });
                this.status.appendChild(about);
            }
        } else {
            const bad = document.createElement('span');
            bad.className = 'err';
            bad.textContent = t('editor.syntax.errorLine', {
                line: result?.line || 0,
                error: result?.error || t('editor.syntax.errorDefault'),
            });
            this.status.appendChild(bad);
        }
    }

    /** `{type:'editor_formatted'}` → 换掉编辑器内容 ✓ */
    setFormatted(path: string, text: string, tool: string): void {
        const tab = this.open.get(String(path || ''));
        if (!tab) return;
        // Ctrl+S / 保存按钮：后端会把同一份 text 回推一次。
        // 内容没变就不要 setValue —— 整篇 replace 会让编辑器跳回顶部 ✗。
        if (tab.text !== text) {
            tab.editor.setValue(text);
            tab.text = text;
        }
        if (tool === 'save') tab.saved = text;
        this._renderTabs();
        this._writeStatus(tool === 'save' ? t('editor.status.saved')
            : t('editor.status.formatted', { tool }));
    }

    remove(path: string): void {
        this._closeTab(String(path || ''), true);
    }

    /** 目录是不是「我的脚本 / 我的策略」（只在状态栏提示，不再有按钮 ✓） */
    setPersonalKind(kind: 'indicator' | 'strategy' | ''): void {
        this.personalKind = kind;
        if (kind) {
            this._writeStatus(t('editor.personal.currentDir', {
                kind: t(kind === 'indicator'
                    ? 'editor.personal.indicator' : 'editor.personal.strategy'),
            }));
        }
    }

    // ------------------------------------------------------------ 文件树
    private _renderEmpty(text: string): void {
        this.tree.textContent = '';
        const empty = document.createElement('div');
        empty.className = 'desk-editor-empty';
        empty.textContent = text;
        this.tree.appendChild(empty);
    }

    private _renderTree(): void {
        this.sideHead.textContent = '';
        const title = document.createElement('span');
        title.className = 'grow';
        title.textContent = this.root ? this.root.split(/[\\/]/).pop() || 'ROOT'
            : t('editor.explorer.title');
        title.title = this.root;
        const openBtn = document.createElement('button');
        openBtn.className = 'desk-editor-btn';
        openBtn.textContent = t('editor.explorer.open');
        openBtn.title = t('editor.explorer.openTitle');
        openBtn.addEventListener('click', () => {
            // ★ 一律弹**系统**文件夹框（后端 `choose_directory`：
            //   Qt 原生 / tkinter 兜底），用户不用手输路径 ✓
            this.options.onCommand('explorer_pick', {});
        });
        const newBtn = document.createElement('button');
        newBtn.className = 'desk-editor-btn';
        newBtn.textContent = '＋';
        newBtn.title = t('editor.explorer.newTitle');
        newBtn.addEventListener('click', () => showMenuBelow(newBtn, [
            { label: t('editor.new.file'), run: () => this._newEntry('new_file') },
            { label: t('editor.new.folder'), run: () => this._newEntry('new_folder') },
        ]));
        const refreshBtn = document.createElement('button');
        refreshBtn.className = 'desk-editor-btn';
        refreshBtn.textContent = '⟳';
        refreshBtn.title = t('editor.explorer.refresh');
        refreshBtn.addEventListener('click', () => this._refreshAll());
        // 「个人指标策略管理」：查看 / 删除已导入的目录（默认目录不显示 ✓）
        const manageBtn = document.createElement('button');
        manageBtn.className = 'desk-editor-btn';
        manageBtn.textContent = '⚙';
        manageBtn.title = t('editor.explorer.manageTitle');
        manageBtn.addEventListener('click', () => this._refreshPersonal());
        // ★ PI 按钮放在「打开」**左边**（用户 2026-11-08 要求 ✓）
        //   ★ 图表底部编辑器（piEnabled=false）不显示 PI 会话入口 ✓
        if (this.piEnabled !== false) {
            if (!this.piButton) {
                this.piButton = document.createElement('button');
                this.piButton.className = 'desk-editor-btn desk-pi-toggle';
                this.piButton.textContent = 'PI';
                this.piButton.title = t('editor.explorer.piTitle');
                this.piButton.addEventListener('click', () => this.togglePiPanel());
            }
            this.piButton.classList.toggle('on', this.piOpen);
            this._syncPiButton();
            this.sideHead.append(title, this.piButton, openBtn, newBtn,
                                 refreshBtn, manageBtn);
        } else {
            this.sideHead.append(title, openBtn, newBtn, refreshBtn, manageBtn);
        }
        this.sideHead.title = this.personalKind
            ? t('editor.explorer.currentPersonal') : '';

        this.tree.textContent = '';
        if (!this.root) {
            this._renderEmpty(t('editor.explorer.emptyPick'));
            return;
        }
        const items = this.children.get(this.root) || [];
        if (!items.length) {
            this._renderEmpty(t('editor.explorer.emptyDir'));
        }
        for (const item of items) this._renderNode(item, 0);
    }

    private _renderNode(item: ExplorerItem, depth: number): void {
        const row = document.createElement('div');
        row.className = 'desk-editor-node'
            + (item.path === this.activePath ? ' on' : '');
        row.dataset.path = item.path;          // 定位用 ✓
        row.style.paddingLeft = `${6 + depth * 12}px`;
        const twist = document.createElement('span');
        twist.className = 'twist';
        if (item.dir) {
            twist.textContent = this.expanded.has(item.path) ? '▾' : '▸';
        }
        const ico = document.createElement('span');
        ico.className = 'ico';
        ico.textContent = item.dir ? '📁' : (item.py ? '🐍'
            : (item.text ? '📝' : (item.image ? '🖼' : '📄')));
        const name = document.createElement('span');
        name.className = 'name';
        name.textContent = item.name;
        name.title = item.path;
        row.append(twist, ico, name);
        // ★ 文件节点可拖到 PI 输入框（添加附件；文件夹不可拖 ✓）
        if (!item.dir) {
            row.draggable = true;
            row.title = t('editor.node.dragTitle', { path: item.path });
            row.addEventListener('dragstart', (event) => {
                const dt = (event as DragEvent).dataTransfer;
                if (!dt) return;
                dt.effectAllowed = 'copy';
                dt.setData('application/x-minibt-path', item.path);
                dt.setData('text/plain', item.path);
                row.classList.add('dragging');
            });
            row.addEventListener('dragend', () => {
                row.classList.remove('dragging');
            });
        }
        const tab = this.open.get(item.path);
        if (tab && tab.text !== tab.saved) {
            const dirty = document.createElement('span');
            dirty.className = 'dirty';
            dirty.textContent = '●';
            row.appendChild(dirty);
        }
        row.addEventListener('click', () => {
            this.activeDir = item.dir ? item.path : item.path.replace(
                /[\\/][^\\/]*$/, '');
            if (item.dir) {
                this._toggleDir(item.path);
                this._syncPersonal(item.path);
            } else if (item.py || item.text || item.image) {
                // ★ 图片 / 图表也走 `editor_open`（后端回 `kind: 'image'` → 预览 ✓）
                this.options.onCommand('editor_open', { path: item.path });
                this._syncPersonal(this.activeDir);
            } else {
                this._writeStatus(t('editor.status.unsupported'));
            }
            this._renderTree();
        });
        row.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            event.stopPropagation();
            this._nodeMenu(item, event.clientX, event.clientY);
        });
        this.tree.appendChild(row);
        if (item.dir && this.expanded.has(item.path)) {
            for (const child of this.children.get(item.path) || []) {
                this._renderNode(child, depth + 1);
            }
        }
    }

    /**
     * 在**资源管理器**里定位并滚动到某个文件 ✓
     *
     * 用户要求（2026-11-03）：切换编辑器标签时，资源管理器要展开它所在的
     * 所有上层目录（折叠的也展开）、高亮并把这一行滚进可见区 ——
     * 以前只有「高亮」没有展开 / 滚动，折叠的文件夹里根本看不到 ✗
     */
    revealInExplorer(path: string): void {
        if (!path) return;
        if (!this.root) {
            // 资源管理器根目录还没拿到（刚建面板 / 刚「打开目录」）→
            // 记下来，`setExplorer()` 拿到根之后继续 ✓
            this.pendingReveal = path;
            return;
        }
        const root = this.root.replace(/[\\/]+$/, '');
        const sep = path.includes('\\') ? '\\' : '/';
        if (!path.toLowerCase().startsWith(root.toLowerCase())) {
            // 不在当前根目录（比如从别处打开的文件）→ 只切 activeDir ✓
            this.activeDir = path.replace(/[\\/][^\\/]*$/, '');
            return;
        }
        const rel = path.slice(root.length).replace(/^[\\/]+/, '');
        const parts = rel.split(/[\\/]+/).filter(Boolean);
        let current = root;
        for (let index = 0; index < parts.length - 1; index += 1) {
            current = current + sep + parts[index];
            const loaded = this.children.has(current);
            if (!this.expanded.has(current)) this.expanded.add(current);
            if (!loaded) {
                // 目录内容还没拉过 → 先请求，回来后再继续（`setExplorer` ✓）
                this.pendingReveal = path;
                this.options.onCommand('explorer_list', { path: current });
                this._renderTree();
                return;
            }
        }
        this._renderTree();
        this._scrollTreeTo(path);
    }

    /** 把树里某一行滚进可见区 + 短暂高亮 ✓ */
    private _scrollTreeTo(path: string): void {
        const rows = Array.from(
            this.tree.querySelectorAll<HTMLElement>('.desk-editor-node'));
        const row = rows.find((item) => item.dataset.path === path);
        if (!row) return;
        try {
            const treeRect = this.tree.getBoundingClientRect();
            const rowRect = row.getBoundingClientRect();
            if (rowRect.top < treeRect.top
                    || rowRect.bottom > treeRect.bottom) {
                row.scrollIntoView({ block: 'nearest' });
            }
        } catch {
            try {
                row.scrollIntoView();
            } catch { /* ignore */ }
        }
        row.classList.add('reveal');
        window.setTimeout(() => row.classList.remove('reveal'), 900);
    }

    private _toggleDir(path: string): void {
        if (this.expanded.has(path)) {
            this.expanded.delete(path);
            return;
        }
        this.expanded.add(path);
        this.options.onCommand('explorer_list', { path });
    }

    /** 目录对上「我的脚本 / 我的策略」→ 「刷新指标策略」可用 ✓ */
    private _syncPersonal(path: string): void {
        this.options.onCommand('explorer_check_personal', { path });
    }

    private _refreshAll(): void {
        this.children.clear();
        this.expanded.clear();
        this.options.onCommand('explorer_list', {});
    }

    /** 打开「个人指标策略管理」（后端推 `personal_menu` → 弹管理对话框 ✓） */
    private _refreshPersonal(): void {
        this.options.onCommand('personal_menu', {});
    }

    // ------------------------------------------------------------ 右键菜单
    private _nodeMenu(item: ExplorerItem, x: number, y: number): void {
        const items: MenuItem[] = [];
        // ★ 2026-12-19（用户要求 1）：**在分屏中打开** ✓
        //   以前只有 .py 才有「打开」菜单项，其它文本 / 图片右键连打开都没有 ✗
        if (!item.dir && (item.py || item.text || item.image)) {
            items.push({
                label: t('editor.menu.open'), run: () => this.options.onCommand(
                    'editor_open', { path: item.path }),
            });
            items.push({
                label: t('editor.menu.openSplit'), run: () => this._openInSplit(item.path),
            });
            if (!item.dir && !item.image) items.push({
                label: t('在 VS Code 中打开'),
                run: () => this.options.onCommand(
                    'editor_open_external',
                    { path: item.path, line: 1, column: 1 }),
            });
            if (item.py && !this.piOnly) items.push({
                label: t('editor.menu.addChart'), run: () => {
                    // ★ 先打开文件（UX），但加图表必须用**右键这一项**的
                    //   path；`_addToChart()` 读 activePath 时 editor_open
                    //   还是异步的，会加成上一个文件 ✗
                    this.options.onCommand('editor_open',
                                           { path: item.path });
                    this._addToChart(item.path);
                },
            });
            items.push({ label: '', separator: true });
        }
        items.push({ label: t('editor.menu.newFile'),
                     run: () => this._newEntry('new_file', item) });
        items.push({ label: t('editor.menu.newFolder'),
                     run: () => this._newEntry('new_folder', item) });
        items.push({ label: '', separator: true });
        // ★ 用户 2026-11 要求：**「复制地址」上面加一项「复制相对地址」** ✓
        items.push({
            label: t('editor.menu.copyRelPath'),
            run: () => this._copyRelativePath(item.path),
        });
        items.push({
            label: t('editor.menu.copyPath'), run: () => this._copyPath(item.path),
        });
        if (!item.dir && this.piEnabled !== false) {
            // ★ 发给 AI：文件地址 / 全部代码 → 选会话 ✓
            items.push({
                label: t('editor.menu.sendAiPath'),
                submenu: this._aiSendMenu('path', item.path),
            });
            items.push({
                label: t('editor.menu.sendAiFile'),
                submenu: this._aiSendMenu('file', item.path,
                                          this._fileText(item.path)),
            });
        }
        items.push({ label: '', separator: true });
        items.push({
            label: t('editor.menu.cut'), run: () => this.options.onCommand(
                'explorer_op', { action: 'cut', path: item.path }),
        });
        items.push({
            label: t('editor.menu.copy'), run: () => this.options.onCommand(
                'explorer_op', { action: 'copy', path: item.path }),
        });
        items.push({
            label: t('editor.menu.paste'), run: () => this.options.onCommand(
                'explorer_op',
                { action: 'paste', path: item.dir ? item.path : this.activeDir }),
        });
        items.push({ label: '', separator: true });
        items.push({
            label: t('editor.menu.renameFile'), run: () => {
                const name = window.prompt(t('新名字'), item.name);
                if (!name) return;
                this.options.onCommand('explorer_op', {
                    action: 'rename', path: item.path, name,
                });
            },
        });
        items.push({
            label: t('editor.menu.delete'), run: () => {
                if (!window.confirm(`${t('editor.menu.delete')} ${item.name}?`)) return;
                this.options.onCommand('explorer_op', {
                    action: 'delete', path: item.path,
                });
            },
        });
        showMenuBelow(this._anchor(x, y), items);
    }

    private _editorMenu(x: number, y: number): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        const items: MenuItem[] = [
            // ★ PI 独立界面没有图表 → 隐藏（功能代码保留 ✓）
            ...(this.piOnly ? [] : [
                { label: t('添加到图表'), run: () => this._addToChart() },
            ]),
            { label: t('editor.menu.format', {
                  key: formatShortcutKeys('Shift+Alt+F') }),
              run: () => this._format() },
            { label: t('editor.menu.formatSelection'),
              run: () => this._formatSelection() },
            { label: '', separator: true },
            { label: t('editor.menu.rename'), run: () => this._renameSymbol() },
            { label: t('editor.menu.references'),
              run: () => this._findReferences() },
            { label: '', separator: true },
            { label: t('editor.menu.quickFix', {
                  key: formatShortcutKeys('Ctrl+.') }),
              run: () => this.quickFix() },
            { label: t('editor.menu.breakpoint'),
              run: () => this._toggleBreakpointAtCursor() },
            { label: t('editor.menu.check'), run: () => this._check() },
            { label: t('editor.menu.problems'),
              run: () => this._showProblems() },
            { label: t('editor.menu.vscode'),
              run: () => this._openExternal() },
            { label: '', separator: true },
            { label: t('editor.menu.cut'), run: () => this._clipboard('cut') },
            { label: t('editor.menu.copy'), run: () => this._clipboard('copy') },
            { label: t('editor.menu.paste'), run: () => this._clipboard('paste') },
            { label: t('editor.menu.selectAll'), run: () => tab.editor.selectAll() },
            { label: '', separator: true },
            {
                label: this.open.get(this.activePath)?.temp
                    ? t('editor.menu.saveAs', {
                          key: formatShortcutKeys('Ctrl+S') })
                    : t('editor.menu.save', {
                          key: formatShortcutKeys('Ctrl+S') }),
                run: () => this._save(),
            },
            { label: t('editor.menu.copyAll'), run: () => this._copyAll() },
        ];
        if (this.piEnabled !== false) {
            items.push({ label: '', separator: true });
            items.push({
                label: t('editor.menu.sendAi'),
                submenu: [
                    {
                        label: t('editor.menu.selectionCode'),
                        disabled: !this._currentSelection().code,
                        submenu: this._aiSendMenu(
                            'selection', tab.path,
                            this._currentSelection().code),
                    },
                    {
                        label: t('editor.menu.wholeFile'),
                        submenu: this._aiSendMenu('file', tab.path, tab.text),
                    },
                    {
                        label: t('editor.menu.filePath'),
                        submenu: this._aiSendMenu('path', tab.path),
                    },
                ],
            });
        }
        showMenuBelow(this._anchor(x, y), items);
    }

    /** 文件全文：打开的用内存；没打开先让后端读（`editor_file` 回来再发 ✓） */
    private _fileText(path: string): string {
        const tab = this.open.get(path);
        return tab ? tab.text : '';
    }

    /** 菜单需要一个锚点元素（`showMenuBelow` 是按元素定位的 ✓） */
    private _anchor(x: number, y: number): HTMLElement {
        const anchor = document.createElement('span');
        anchor.style.cssText = `position:fixed;left:${x}px;top:${y}px;`
            + 'width:0;height:0;';
        document.body.appendChild(anchor);
        window.setTimeout(() => anchor.remove(), 0);
        return anchor;
    }

    // ------------------------------------------------------------ 动作
    private _activeEditor(): CodeEditor | null {
        return this.open.get(this.activePath)?.editor || null;
    }

    /**
     * 把某个标签滚进可视区（标签很多、横向滚动时 ✓）
     *
     * 用 `getBoundingClientRect` 的差值算，不依赖 offsetParent ✓
     */
    private _revealTab(button: HTMLElement | null | undefined): void {
        // ★ 用按钮**自己的**滚动容器（分屏后每个 pane 一条标签条 ✓）
        const host = (button?.parentElement as HTMLElement | null) || this.tabs;
        if (!button || !host) return;
        try {
            const box = host.getBoundingClientRect();
            const rect = button.getBoundingClientRect();
            if (!box.width || !rect.width) return;
            if (rect.left < box.left) {
                host.scrollLeft -= (box.left - rect.left) + 12;
            } else if (rect.right > box.right) {
                host.scrollLeft += (rect.right - box.right) + 12;
            }
        } catch { /* ignore */ }
    }

    /**
     * 这个标签的 key：`file:<path>` / `pi:<id>` ✓
     */
    private _tabKeyOfFile(path: string): string { return `file:${path}`; }
    private _tabKeyOfPi(id: string): string { return `pi:${id}`; }

    /** 这个标签属于哪个 pane（没记过 → pane 0）✓ */
    private _paneOfTab(key: string): number {
        const pane = this.tabPane.get(String(key || ''));
        return pane === 1 ? 1 : 0;
    }

    /** 把标签的归属写到某个 pane（分屏的时候才用得上 ✓） */
    private _setTabPane(key: string, pane: number): void {
        const value = Number(pane) === 1 ? 1 : 0;
        if (value === 0) this.tabPane.delete(key);
        else this.tabPane.set(key, 1);
    }

    /** 某个 pane 的标签容器（`this.tabs` = pane 0 / `this.tabsB` = pane 1）✓ */
    private _tabStrip(pane: number): HTMLDivElement | null {
        return pane === 1 ? this.tabsB : this.tabs;
    }

    /** 某个 pane 的标签条（`this.tabBar` / `this.tabBarB`）✓ */
    private _tabBarOf(pane: number): HTMLDivElement | null {
        return pane === 1 ? this.tabBarB : this.tabBar;
    }

    /** 一个 pane 的标签条：空就收起来（不留空行 ✓） */
    private _syncTabBar(): void {
        for (const pane of [0, 1]) {
            const bar = this._tabBarOf(pane);
            const strip = this._tabStrip(pane);
            if (!bar) continue;
            const count = strip ? strip.childElementCount : 0;
            if (pane === 1 && !this.splitOn) {
                bar.hidden = true;
                continue;
            }
            bar.hidden = count === 0;
        }
    }

    /**
     * 预览标签页按钮：显示 / 文案 / 高亮 / 位置（紧跟在它的 md 标签后面）✓
     *
     * ★ 用户 2026-12-25：**每条 md 一个预览标签**（可同时开多个 ✓）
     */
    private _syncPreviewTabs(): void {
        const activeKeys = this._paneActiveKeys();
        for (const [path, preview] of [...this.previewTabs]) {
            const tab = this.open.get(path);
            if (!tab) {                       // md 已关掉 → 预览标签跟着走 ✓
                this._dropPreviewTab(path);
                continue;
            }
            const label = preview.button.firstElementChild as HTMLElement | null;
            if (label) {
                label.textContent = `${t('editor.preview.tab')} · ${tab.name}`;
            }
            preview.button.title = `${path} · ${t('editor.preview.tabTitle')}`;
            preview.button.classList.toggle('on',
                activeKeys.has(this._previewKey(path)));
            tab.button.classList.toggle('on', activeKeys.has(`file:${path}`));
            // 预览标签**跟着它自己的分屏**（可拖到另一个分屏 ✓）
            const pane = this._paneOfTab(this._previewKey(path));
            const strip = this._tabStrip(pane);
            if (strip && preview.button.parentNode !== strip) {
                const after = tab.button.parentNode === strip
                    ? tab.button.nextSibling : null;
                strip.insertBefore(preview.button, after || null);
            }
        }
        this._syncTabBar();
    }

    /**
     * 把每个标签的按钮**放到它所属 pane 的标签条里**（拖拽 / 移动后调用 ✓）
     */
    private _syncTabStrips(): void {
        for (const [path, tab] of this.open) {
            const strip = this._tabStrip(this._paneOfTab(this._tabKeyOfFile(path)));
            if (strip && tab.button.parentElement !== strip) {
                strip.appendChild(tab.button);
            }
        }
        for (const [id, tab] of this.piTabs) {
            const strip = this._tabStrip(this._paneOfTab(this._tabKeyOfPi(id)));
            if (strip && tab.button.parentElement !== strip) {
                strip.appendChild(tab.button);
            }
        }
        this._syncTabBar();
    }

    /**
     * 把一个标签**移到另一个 pane**（拖拽到那边 / 要求 4 ✓）
     *
     * @param key   `file:<path>` / `pi:<id>`
     * @param pane  目标 pane（0 / 1）
     */
    private _moveTabToPane(key: string, pane: number): void {
        const target = Number(pane) === 1 ? 1 : 0;
        const text = String(key || '');
        if (!text) return;
        if (target === 1 && !this.splitOn) return;      // 没分屏 → 不能挪到 pane 1
        const from = this._paneOfTab(text);
        if (from === target) return;
        this._setTabPane(text, target);
        this._syncTabStrips();
        if (text.startsWith('file:')) {
            this._activate(text.slice(5), target, true);
        } else if (text.startsWith('pi:')) {
            this._activatePi(text.slice(3), target);
        } else if (text.startsWith('preview:')) {
            // ★ 用户 2026-12-25：预览标签**可以拖到另一个分屏** → 预览内容跟着搬 ✓
            const file = text.slice(8);
            if (this.panePreview[from] === file) {
                this.panePreview[from] = '';
                this.panePreview[target] = file;
                this.panePath[target] = '';
                this.paneSession[target] = '';
                this.activePane = target;
                this.activePath = file;
                this.activePi = '';
                this._noteTab(text);
                this._syncActivePane();
            }
            this._syncPreview();
        }
        // ★ 用户 2026-12-19：拖走的标签如果**正是原 pane 正在显示的那个** →
        //   原 pane 会变成一个空壳（标签条有标签、内容是空白页 ✗）
        //   这里给它换成「原 pane 里最近用过的那个标签」✓
        this._restorePaneView(from);
        this._renderTabs();
        this._writeStatus(t('标签已移到{v1}边分屏', {
            v1: target === 1 ? t('右') : t('左'),
        }));
    }

    /** 这个 pane 里还有哪些标签（按「归属」算 ✓） */
    private _tabsOfPane(pane: number): string[] {
        const keys: string[] = [];
        for (const path of this.open.keys()) {
            const key = this._tabKeyOfFile(path);
            if (this._paneOfTab(key) === pane) keys.push(key);
        }
        for (const id of this.piTabs.keys()) {
            const key = this._tabKeyOfPi(id);
            if (this._paneOfTab(key) === pane) keys.push(key);
        }
        // ★ 预览标签也算它所在分屏的标签（拖走 / 换回来都靠它 ✓）
        for (const path of this.previewTabs.keys()) {
            const key = this._previewKey(path);
            if (this._paneOfTab(key) === pane) keys.push(key);
        }
        return keys;
    }

    /**
     * 把某个标签**静默**挂到 pane 里（不改「当前激活标签」/ 不抢焦点 ✓）
     *
     * 用在「原 pane 换个标签显示」——不能走 `_activate()`，那会把激活态从
     * 用户刚拖过去的那个标签上抢走 ✗
     */
    private _showTabInPaneQuiet(key: string, pane: number): boolean {
        const host = this._paneHost(pane);
        if (!host) return false;
        if (key.startsWith('file:')) {
            const path = key.slice(5);
            const tab = this.open.get(path);
            if (!tab) return false;
            this.panePath[pane] = path;
            this.paneSession[pane] = '';
            this.panePreview[pane] = '';
            host.textContent = '';
            host.appendChild(tab.editor.options.parent);
            void tab.editor.mount().then(() => {
                (tab.editor.handle as unknown as {
                    setBreakpoints?: (lines: number[]) => void;
                    setFontSize?: (px: number) => void;
                } | null)?.setBreakpoints?.(this.breakpoints.get(path) || []);
                (tab.editor.handle as unknown as {
                    setFontSize?: (px: number) => void;
                } | null)?.setFontSize?.(this.fontPx);
            });
            // ★ 换了显示内容 → 预览层显隐要重算（否则预览还盖着 ✗）
            this._syncPreview();
            return true;
        }
        if (key.startsWith('pi:')) {
            const id = key.slice(3);
            const tab = this.piTabs.get(id);
            if (!tab) return false;
            this.paneSession[pane] = id;
            this.panePath[pane] = '';
            this.panePreview[pane] = '';
            host.textContent = '';
            host.appendChild(tab.chat.element);
            // ★ 同上：不清预览层 → 会话页被预览盖住（用户 2026-12-25 截图 ✗）
            this._syncPreview();
            return true;
        }
        if (key.startsWith('preview:')) {
            const file = key.slice(8);
            if (!this.previewTabs.has(file)) return false;
            const other = pane === 0 ? 1 : 0;
            if (this.panePreview[other] === file) this.panePreview[other] = '';
            this.panePath[pane] = '';
            this.paneSession[pane] = '';
            this.panePreview[pane] = file;
            host.style.display = 'none';
            this._syncPreview();
            return true;
        }
        return false;
    }

    /**
     * 这个 pane 现在什么都不显示了 → 换成它里面「最近用过的」那个标签 ✓
     *
     * 一个标签都没有了 → 空分屏直接收掉（不留半块白页 ✓）
     *
     * @param skipKey 不要选它（收起预览时别又把那个预览页选回来 ✗）
     */
    private _restorePaneView(pane: number, skipKey = ''): void {
        const target = Number(pane) === 1 ? 1 : 0;
        if (target === 1 && !this.splitOn) return;
        if (this.panePath[target] || this.paneSession[target]
                || this.panePreview[target]) return;
        const skip = String(skipKey || '');
        const keys = this._tabsOfPane(target)
            .filter((key) => !skip || key !== skip);
        if (!keys.length) {
            // ★ 这一格**一个标签都没有了** → 空分屏直接收掉（不留半块白页 ✓）
            //   用户 2026-12-25：md 全删掉后右边分屏还杵在那儿、内容还是预览 ✗
            if (target === 1 && this.splitOn) {
                this._setSplitMode('none');
                return;
            }
            const host = this._paneHost(target);
            if (host) {
                host.textContent = '';
                if (target === 1) {
                    host.innerHTML = '<div class="desk-editor-empty">'
                        + t('把另一个标签拖到这里（或再打开一个文件）✓') + '</div>';
                }
            }
            return;
        }
        // ★ 「前一个标签」优先（tabHistory = 最近用过的顺序 ✓）
        let pick = keys[keys.length - 1];
        for (const key of this.tabHistory) {
            if (keys.includes(key)) {
                pick = key;
                break;
            }
        }
        this._showTabInPaneQuiet(pick, target);
    }

    /**
     * 在**指定的 pane** 里打开 / 显示一个文件 ✓（资源管理器拖进编辑器）
     *
     * * 已经开着 → 直接把标签归属挪过去并激活（原 pane 换一个标签 ✓）
     * * 没开着 → `pendingPane` + `editor_open`（后端回 `editor_file` 补丁 ✓）
     */
    private _openPathInPane(path: string, pane: number): void {
        const target = Number(pane) === 1 ? 1 : 0;
        const file = String(path || '');
        if (!file) return;
        if (target === 1 && !this.splitOn) return;
        const name = file.split(/[\\/]/).pop() || file;
        const where = target === 1 ? t('右') : t('左');
        const key = this._tabKeyOfFile(file);
        const from = this._paneOfTab(key);
        if (this.open.has(file)) {
            this._activate(file, target, true);
            if (this._paneOfTab(key) !== from) this._restorePaneView(from);
            this._writeStatus(t('已在{v1}边分屏显示：{v2}', {
                v1: where, v2: name,
            }));
            return;
        }
        this.pendingPane = target;
        this.options.onCommand('editor_open', { path: file });
        this._writeStatus(t('正在{v1}边分屏打开：{v2}', {
            v1: where, v2: name,
        }));
    }

    /**
     * 拖到某个 pane → 就以这个 pane 为准 ✓（用户 2026-12-19 要求 1/2/3）
     *
     * **捕获阶段**监听：抢在 CodeMirror 自己的 drop 之前（不然标签被拖到别的
     * pane 的编辑器里 → `file:<路径>` 被当成文字插进文件 ✗）。
     *
     * * 拖**标签** → 把标签搬到这个 pane 显示（内容 / 标签条任意位置都算 ✓）
     * * 从**资源管理器**拖文件（`application/x-minibt-path`）→ 在这个 pane
     *   打开 / 跳到已打开的那个文件 ✓
     * * 例外：落在 **PI 会话输入框**（`.desk-pi-composer`）→ 不拦，
     *   那是「加附件」（要求里明确保留 ✓）
     */
    private _bindPaneDrop(box: HTMLDivElement | null, pane: number): void {
        if (!box) return;
        const inComposer = (event: DragEvent): boolean => {
            const node = event.target as HTMLElement | null;
            return !!node && typeof node.closest === 'function'
                && !!node.closest('.desk-pi-composer');
        };
        const hasPath = (event: DragEvent): boolean => {
            const types = event.dataTransfer?.types || [];
            for (let index = 0; index < types.length; index += 1) {
                if (String(types[index] || '').toLowerCase() === PATH_MIME) {
                    return true;
                }
            }
            return false;
        };
        /** 这次拖拽我们能接吗 → '' 不接 / 'tab' 搬标签 / 'file' 打开文件 */
        const accept = (event: DragEvent): '' | 'tab' | 'file' => {
            if (inComposer(event)) return '';
            if (pane === 1 && !this.splitOn) return '';
            if (this.draggingTab) return 'tab';
            if (hasPath(event)) return 'file';
            return '';
        };
        box.addEventListener('dragover', (event) => {
            const ev = event as DragEvent;
            const kind = accept(ev);
            if (!kind) return;
            ev.preventDefault();
            ev.stopPropagation();
            if (kind === 'tab' && this._paneOfTab(this.draggingTab) === pane) {
                // 拖回自己那个 pane → 不搬，也别让编辑器吃文字 ✓
                if (ev.dataTransfer) ev.dataTransfer.dropEffect = 'none';
                box.classList.remove('drop-target');
                return;
            }
            if (ev.dataTransfer) {
                ev.dataTransfer.dropEffect = kind === 'tab' ? 'move' : 'copy';
            }
            box.classList.add('drop-target');
        }, true);
        box.addEventListener('dragleave', (event) => {
            const ev = event as DragEvent;
            const next = ev.relatedTarget as Node | null;
            if (next && typeof box.contains === 'function'
                    && box.contains(next)) return;
            box.classList.remove('drop-target');
        }, true);
        box.addEventListener('drop', (event) => {
            const ev = event as DragEvent;
            box.classList.remove('drop-target');
            const kind = accept(ev);
            if (!kind) return;            // 输入框 / 别的内容 → 让它自己处理 ✓
            ev.preventDefault();
            ev.stopPropagation();
            if (kind === 'tab') {
                const key = this.draggingTab;
                this.draggingTab = '';
                if (!key || this._paneOfTab(key) === pane) return;
                this._moveTabToPane(key, pane);
                return;
            }
            const path = String(ev.dataTransfer?.getData(PATH_MIME) || '')
                .trim();
            if (!path) return;
            this._openPathInPane(path, pane);
        }, true);
    }

    /** 让一个标签可拖（跨 pane 移动 ✓） */
    private _bindTabDrag(button: HTMLButtonElement, key: string): void {
        button.draggable = true;
        button.addEventListener('dragstart', (event) => {
            if (!this.splitOn) {
                event.preventDefault();       // 单屏时不用拖 ✓
                return;
            }
            this.draggingTab = key;
            button.classList.add('dragging');
            try {
                event.dataTransfer?.setData('text/plain', key);
                if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
            } catch { /* ignore */ }
        });
        button.addEventListener('dragend', () => {
            this.draggingTab = '';
            button.classList.remove('dragging');
            this.paneBoxA?.classList.remove('drop-target');
            this.paneBoxB?.classList.remove('drop-target');
        });
    }

    /**
     * 每个分屏「当前显示」的标签 key（`file:` / `pi:` / `preview:`）✓
     *
     * 用户 2026-12-25：**每个分屏各有一个**主题色底的当前标签 →
     * 用这个集合去给标签打 `on`（不再只看全局 `activePath`）✓
     */
    private _paneActiveKeys(): Set<string> {
        const keys = new Set<string>();
        const panes = this.splitOn ? [0, 1] : [0];
        for (const pane of panes) {
            const session = String(this.paneSession?.[pane] || '');
            const path = String(this.panePath?.[pane] || '');
            const preview = String(this.panePreview?.[pane] || '');
            // ★ 预览在哪个分屏显示 → 就高亮那个分屏里的预览标签 ✓
            if (preview) {
                keys.add(`preview:${preview}`);
                continue;
            }
            if (session) {
                keys.add(`pi:${session}`);
                continue;
            }
            if (!path) continue;
            keys.add(`file:${path}`);
        }
        return keys;
    }

    private _renderTabs(): void {
        // ★ 先把标签挪到它所属 pane 的标签条（拖拽 / 分屏后同步 ✓）
        this._syncTabStrips();
        this._syncTabBar();
        const activeKeys = this._paneActiveKeys();
        for (const [path, tab] of this.open) {
            const on = activeKeys.has(`file:${path}`);
            tab.button.classList.toggle('on', on);
            tab.button.classList.toggle('desk-editor-tab-split', false);
            const label = tab.button.firstElementChild as HTMLElement | null;
            if (label) {
                label.textContent = tab.text === tab.saved
                    ? tab.name : `${tab.name} ●`;
            }
        }
        // ★ PI 会话标签：也是「当前」就主题色底 ✓（以前从没打过 `on` ✗）
        for (const [id, tab] of this.piTabs) {
            tab.button.classList.toggle('on', activeKeys.has(`pi:${id}`));
            tab.button.classList.toggle('desk-editor-tab-split', false);
        }
        // ★ 预览标签页（同代码 / 会话标签 ✓）位置 / 高亮跟着刷新
        this._syncPreviewTabs();
        // ★ 当前标签滚进可视区（标签多、横向滚动时一眼看到自己在哪 ✓）
        const showingPath = String(this.panePreview[this.activePane] || '')
            || String(this.panePreview[0] || '')
            || String(this.panePreview[1] || '');
        const active = (showingPath
                ? this.previewTabs.get(showingPath)?.button : null)
            || this.open.get(this.activePath)?.button
            || (this.activePi ? this.piTabs.get(this.activePi)?.button : null);
        this._revealTab(active as HTMLElement | null | undefined);
        if (this.root) this._renderTree();
        this._syncButtons();
        this._reportDirty();
    }


    /** 「符号」按钮：只在 Python 文件里出现（LSP 才有这个能力 ✓） */
    private _syncSymbolsButton(): void {
        const tab = this.open.get(this.activePath);
        const isPy = !!tab && /\.(py|pyi)$/i.test(tab.path || '');
        if (this.symbolButton) {
            this.symbolButton.style.display = isPy ? '' : 'none';
        }
        if (!isPy && this.symbolBox) this.symbolBox.style.display = 'none';
    }

    /** 打开 / 关闭符号搜索框 ✓ */
    private _toggleSymbols(): void {
        const box = this.symbolBox;
        if (!box) return;
        const show = box.style.display === 'none';
        box.style.display = show ? 'block' : 'none';
        if (!show) return;
        box.innerHTML = '<input class="desk-editor-symbol-input" '
            + `placeholder="${t('editor.symbols.placeholder')}" />`
            + '<div class="desk-editor-symbol-list"></div>';
        const input = box.querySelector('input') as HTMLInputElement;
        input.addEventListener('input', () => {
            if (this.symbolTimer !== undefined) {
                window.clearTimeout(this.symbolTimer);
            }
            this.symbolTimer = window.setTimeout(
                () => this._searchSymbols(input.value), 250);
        });
        input.addEventListener('keydown', (event) => {
            if (event.key === 'Escape') box.style.display = 'none';
        });
        input.focus();
        this._searchSymbols('');
    }

    /** 跑一次工作区符号搜索并渲染结果 ✓ */
    private _searchSymbols(query: string): void {
        const box = this.symbolBox;
        const tab = this.open.get(this.activePath);
        const handle = tab?.editor.handle as unknown as {
            searchSymbols?: (q: string) => Promise<Array<{
                name: string; kind: number; path: string; line: number }>>;
        } | null;
        const list = box?.querySelector('.desk-editor-symbol-list') as
            HTMLElement | null;
        if (!list || !handle?.searchSymbols) return;
        handle.searchSymbols(query).then((items) => {
            if (!items || !items.length) {
                list.innerHTML = '<div class="desk-editor-symbol-empty">'
                    + `${t('editor.symbols.empty')}</div>`;
                return;
            }
            list.innerHTML = items.slice(0, 60).map((item) => {
                const fileName = item.path.split(/[\/]/).pop() || '';
                return `<button class="desk-editor-symbol-item"
                    data-symbol-path="${esc(item.path)}"
                    data-symbol-line="${item.line}"
                    title="${esc(item.path)}:${item.line + 1}"
                ><b>${item.kind === 5 ? 'C' : 'ƒ'}</b>
                <span>${esc(item.name)}</span>
                <em>${esc(fileName)}:${item.line + 1}</em></button>`;
            }).join('');
        }).catch(() => {
            list.innerHTML = `<div class="desk-editor-symbol-empty">${t('editor.symbols.failed')}</div>`;
        });
    }

    /** 格式化**选区**（没选中 → 整篇；后端 `editor_format_range` ✓） */
    private _formatSelection(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        const handle = tab.editor.handle as unknown as {
            getSelectionRange?: () => { from: number; to: number; text: string };
        } | null;
        const range = handle?.getSelectionRange?.();
        if (!range || !range.text.trim()) {
            this._writeStatus(t('editor.status.formatSelectionHint'));
            this._format();
            return;
        }
        const text = tab.text;
        const lineStart = text.lastIndexOf(String.fromCharCode(10),
            Math.max(0, range.from - 1)) + 1;
        const indent = (/^[ 	]*/.exec(text.slice(lineStart)) || [''])[0];
        this.options.onCommand('editor_format_range', {
            path: tab.path, text: range.text, indent,
        });
    }

    /** 选区格式化回来了 → 替换（后端已经把缩进补齐 ✓） */
    setFormattedRange(path: string, text: string): void {
        const tab = this.open.get(String(path || ''));
        if (!tab) return;
        (tab.editor.handle as unknown as {
            replaceSelection?: (value: string) => void;
        } | null)?.replaceSelection?.(String(text || ''));
        this._writeStatus(t('editor.status.formatSelectionDone'));
    }

    /**
     * 工具栏「预览」按钮（用户 2026-12-25）：**一直可用** ✓
     *
     * 打开预览 = 为**当前这个 md** 建一个预览标签页（**不替换别的预览** ✓）：
     * * 这个 md 的预览已经开着 → 直接切过去（在哪一格就在哪一格）✓
     * * 还没分屏 → 先切「左右分屏」，预览放**右边**（pane 1）✓
     * * md 的代码页在左边 → 预览放右边；代码页在右边 → 预览放左边 ✓
     * * 都没在显示代码 → 默认右边（pane 1）✓
     */
    private _onPreviewButton(): void {
        const path = String(this.activePath || '');
        if (!path || !this._isMarkdown(path)) {
            this._writeStatus(t('editor.status.previewOnlyMd', {
                key: formatShortcutKeys('Ctrl+Shift+V'),
            }));
            return;
        }
        const preview = this._ensurePreviewTab(path);
        if (!preview) return;
        if (!this.splitOn) this._setSplitMode('h');
        const key = this._previewKey(path);
        const codePanes = [0, 1].filter((item) => this.panePath[item] === path);
        let pane = codePanes.includes(0) ? 1
            : (codePanes.includes(1) ? 0 : 1);
        if (pane === 1 && !this.splitOn) pane = 0;
        const other = pane === 0 ? 1 : 0;
        const wasOther = this.panePreview[other] === path;
        if (wasOther) this.panePreview[other] = '';
        this._setTabPane(key, pane);
        this.panePreview[pane] = path;
        this.panePath[pane] = '';
        this.paneSession[pane] = '';
        this.activePane = pane;
        this.activePath = path;
        this.activePi = '';
        this._noteTab(key);
        this._syncActivePane();
        if (wasOther) this._restorePaneView(other);
        this._syncPreview();
        this._renderTabs();
        this._syncWelcome();
        this.touchPiLayout();
    }

    /**
     * Markdown 预览**标签页**（`Ctrl+Shift+V` ✓ 2026-12-25）
     *
     * * 当前 md 的预览没在显示 → 打开它（和其它预览并存 ✓）
     * * 正在显示 → 收起（那个分屏换回 md 的代码页）✓
     */
    private _togglePreview(): void {
        const path = String(this.activePath || '');
        if (!path || !this._isMarkdown(path)) {
            this._writeStatus(t('editor.status.previewOnlyMd', {
                key: formatShortcutKeys('Ctrl+Shift+V'),
            }));
            return;
        }
        const showing = this.panePreview[0] === path
            || this.panePreview[1] === path;
        if (!showing) {
            this._onPreviewButton();
            return;
        }
        this._hidePreview(path);
    }

    /** 收起某条 md 的预览（那个分屏换回 md 的代码页）✓ */
    private _hidePreview(path?: string): void {
        let file = String(path || '');
        if (!file) {
            file = String(this.panePreview[this.activePane] || '')
                || String(this.panePreview[0] || '')
                || String(this.panePreview[1] || '');
        }
        if (!file) return;
        const pane = this.panePreview[1] === file ? 1 : 0;
        const other = pane === 0 ? 1 : 0;
        this.panePreview[0] = this.panePreview[0] === file
            ? '' : this.panePreview[0];
        this.panePreview[1] = this.panePreview[1] === file
            ? '' : this.panePreview[1];
        const back = `file:${file}`;
        if (this.panePath[other] !== file && this.open.has(file)
                && this._paneOfTab(back) === pane) {
            this._showTabInPaneQuiet(back, pane);
        } else {
            // ★ 跳过这个预览标签：不然 `_restorePaneView` 又把它选回来 →
            //   「收起预览」根本收不掉 ✗
            this._restorePaneView(pane, this._previewKey(file));
        }
        this._syncPreview();
        this._renderTabs();
    }

    /** 预览标签页的 tab key（拖拽 / 分屏归属 → `preview:<path>` ✓） */
    private _previewKey(path: string): string {
        return `preview:${String(path || '')}`;
    }

    /** 某条 md 的预览标签页（没有就建一个 ✓ **每条 md 各一份**） */
    private _ensurePreviewTab(path: string): PreviewTab | null {
        const file = String(path || '');
        const tab = this.open.get(file);
        if (!tab || !this._isMarkdown(file)) return null;
        const existing = this.previewTabs.get(file);
        if (existing) {
            const label = existing.button.firstElementChild as HTMLElement | null;
            if (label) {
                label.textContent = `${t('editor.preview.tab')} · ${tab.name}`;
            }
            return existing;
        }
        const button = document.createElement('button');
        button.className = 'desk-editor-tab desk-preview-tab';
        const label = document.createElement('span');
        label.textContent = `${t('editor.preview.tab')} · ${tab.name}`;
        const close = document.createElement('span');
        close.className = 'x';
        close.textContent = '×';
        close.title = t('editor.preview.close');
        close.addEventListener('click', (event) => {
            event.stopPropagation();
            this._closePreviewTab(file);
        });
        button.append(label, close);
        button.addEventListener('click', () => this._activatePreviewTab(file));
        // 预览标签也能拖到另一个分屏 ✓
        this._bindTabDrag(button, this._previewKey(file));
        const view = document.createElement('div');
        view.className = 'desk-editor-preview solo';
        view.style.display = 'none';
        const entry: PreviewTab = { path: file, button, view, html: '' };
        this.previewTabs.set(file, entry);
        return entry;
    }

    /** 切到某条 md 的预览标签页（在它自己那个分屏里显示预览）✓ */
    private _activatePreviewTab(path: string): void {
        const file = String(path || '');
        const preview = this.previewTabs.get(file);
        const tab = this.open.get(file);
        if (!preview || !tab) return;
        const key = this._previewKey(file);
        let pane = this._paneOfTab(key);
        if (pane === 1 && !this.splitOn) pane = 0;
        const other = pane === 0 ? 1 : 0;
        const hadOther = this.panePreview[other] === file;
        if (hadOther) this.panePreview[other] = '';
        this.panePreview[pane] = file;
        this.panePath[pane] = '';
        this.paneSession[pane] = '';
        this.activePane = pane;
        this.activePath = file;
        this.activePi = '';
        this._noteTab(key);
        this._syncActivePane();
        this._syncPreview();
        if (hadOther) this._restorePaneView(other);
        this._renderTabs();
        this._syncWelcome();
    }

    /** 关掉某条 md 的预览标签页（它那个 md 文件关掉时也会走这里 ✓） */
    private _closePreviewTab(path: string): void {
        const file = String(path || '');
        if (!this.previewTabs.has(file)) return;
        const pane = this.panePreview[1] === file ? 1
            : (this.panePreview[0] === file ? 0
                : this._paneOfTab(this._previewKey(file)));
        const wasShowing = this.panePreview[pane] === file;
        this.panePreview[0] = this.panePreview[0] === file
            ? '' : this.panePreview[0];
        this.panePreview[1] = this.panePreview[1] === file
            ? '' : this.panePreview[1];
        this._dropPreviewTab(file);
        if (wasShowing) {
            const other = pane === 0 ? 1 : 0;
            const code = `file:${file}`;
            // 代码标签还开着、且没挂在另一个分屏 → 换回代码页 ✓
            if (this.open.has(file) && this.panePath[other] !== file
                    && this._paneOfTab(code) === pane) {
                this._showTabInPaneQuiet(code, pane);
            } else {
                this._restorePaneView(pane);
            }
        }
        this._syncPreview();
        this._renderTabs();
    }

    /** 把预览标签页从界面上拿掉（不碰分屏状态 ✓） */
    private _dropPreviewTab(path: string): void {
        const file = String(path || '');
        const preview = this.previewTabs.get(file);
        if (!preview) return;
        preview.button.remove();
        preview.view.remove();
        this.previewTabs.delete(file);
        this.tabPane.delete(this._previewKey(file));
        this._forgetTab(this._previewKey(file));
    }

    /** 重命名符号：先向 LSP 预览受影响文件，确认后应用到当前/打开/磁盘文件 ✓ */
    private _renameSymbol(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        const handle = tab.editor.handle as unknown as {
            renameSymbolPreview?: (name: string) => Promise<{
                ok: boolean; total: number; currentPath: string;
                files: Array<{
                    path: string; uri: string; isCurrent: boolean;
                    count: number; lines: number[];
                    snippets?: Array<{ line: number; text: string }>;
                    fingerprint?: Record<string, unknown> | null;
                    edits: Array<Record<string, unknown>>;
                }>;
                error?: string;
            }>;
        } | null;
        if (!handle?.renameSymbolPreview) {
            this._writeStatus(t('editor.status.renameNotReady'));
            return;
        }
        const name = window.prompt(t('editor.prompt.rename'), '');
        if (!name || !name.trim()) return;
        void handle.renameSymbolPreview(name.trim()).then((preview) => {
            if (!preview?.ok || !preview.files?.length) {
                this._writeStatus(t('editor.status.renameFailed', {
                    error: preview?.error || t('editor.rename.errorNoSymbol'),
                }));
                this._toastTop('warning', t('editor.status.renameFailed', {
                    error: preview?.error || t('editor.rename.errorNoSymbol'),
                }));
                return;
            }
            this._showRenamePreview(name.trim(), preview);
        });
    }

    /** 重命名预览弹窗：列出受影响文件 / 行号，确认后才应用 ✓ */
    private _showRenamePreview(name: string, preview: {
        total: number; files: Array<{
            path: string; uri: string; isCurrent: boolean;
            count: number; lines: number[];
            snippets?: Array<{ line: number; text: string }>;
            fingerprint?: Record<string, unknown> | null;
            edits: Array<Record<string, unknown>>;
        }>;
    }): void {
        const old = this.element.querySelector('.desk-rename-preview');
        if (old) old.remove();
        const overlay = document.createElement('div');
        overlay.className = 'desk-rename-preview';
        overlay.setAttribute('role', 'dialog');
        overlay.setAttribute('aria-modal', 'true');
        overlay.setAttribute('aria-label', t('editor.rename.title'));
        const card = document.createElement('div');
        card.className = 'desk-rename-preview-card';
        const title = document.createElement('div');
        title.className = 'desk-rename-preview-title';
        title.textContent = t('editor.rename.title');
        const desc = document.createElement('div');
        desc.className = 'desk-rename-preview-desc';
        desc.textContent = t('editor.rename.desc', {
            name, files: preview.files.length, count: preview.total,
        });
        const list = document.createElement('div');
        list.className = 'desk-rename-preview-list';
        for (const file of preview.files) {
            const row = document.createElement('div');
            row.className = 'desk-rename-preview-row';
            const path = document.createElement('span');
            path.className = 'desk-rename-preview-path';
            path.textContent = file.path
                + (file.isCurrent ? `（${t('editor.rename.current')}）` : '');
            path.title = file.path;
            const meta = document.createElement('span');
            meta.className = 'desk-rename-preview-meta';
            meta.textContent = t('editor.rename.count', {
                n: file.count,
                lines: (file.lines || []).slice(0, 12).join(', '),
            }) + ((file.lines || []).length > 12 ? '…' : '');
            row.append(path, meta);
            for (const snippet of (file.snippets || []).slice(0, 4)) {
                const code = document.createElement('code');
                code.className = 'desk-rename-preview-snippet';
                code.textContent = `${snippet.line}: ${snippet.text}`;
                row.appendChild(code);
            }
            list.appendChild(row);
        }
        const actions = document.createElement('div');
        actions.className = 'desk-rename-preview-actions';
        const cancel = document.createElement('button');
        cancel.type = 'button';
        cancel.className = 'desk-editor-btn desk-rename-cancel';
        cancel.textContent = t('editor.rename.cancel');
        const apply = document.createElement('button');
        apply.type = 'button';
        apply.className = 'desk-editor-btn desk-rename-apply';
        apply.textContent = t('editor.rename.apply');
        const close = () => {
            document.removeEventListener('keydown', onKey, true);
            overlay.remove();
        };
        const onKey = (event: KeyboardEvent) => {
            if (event.key === 'Escape') {
                event.preventDefault();
                event.stopPropagation();
                close();
            }
        };
        cancel.addEventListener('click', close);
        apply.addEventListener('click', () => {
            close();
            this._applyRenamePreview(name, preview);
        });
        overlay.addEventListener('mousedown', (event) => {
            if (event.target === overlay) close();
        });
        document.addEventListener('keydown', onKey, true);
        actions.append(cancel, apply);
        card.append(title, desc, list, actions);
        overlay.appendChild(card);
        this.element.appendChild(overlay);
        apply.focus();
    }

    /** 确认后应用：打开的标签走编辑器缓冲区（保留未保存修改），其余写盘 ✓ */
    private _applyRenamePreview(name: string, preview: {
        total: number; files: Array<{
            path: string; uri: string; isCurrent: boolean;
            count: number; lines: number[];
            snippets?: Array<{ line: number; text: string }>;
            fingerprint?: Record<string, unknown> | null;
            edits: Array<Record<string, unknown>>;
        }>;
    }): void {
        let clientApplied = 0;
        const diskFiles: Array<{
            path: string; edits: Array<Record<string, unknown>>;
            fingerprint?: Record<string, unknown> | null;
        }> = [];
        for (const file of preview.files) {
            const tab = this.open.get(file.path);
            const handle = tab?.editor.handle as unknown as {
                applyEdits?: (edits: Array<Record<string, unknown>>) => number;
            } | null;
            if (tab && handle?.applyEdits) {
                const changed = handle.applyEdits(file.edits || []);
                clientApplied += changed;
                // 立即同步 tab.text（编辑器的 onChange 也会同步，这里兜底 ✓）
                if (changed) {
                    tab.text = tab.editor.value;
                    this._renderTabs();
                }
            } else {
                diskFiles.push({
                    path: file.path, edits: file.edits || [],
                    fingerprint: file.fingerprint || null,
                });
            }
        }
        if (diskFiles.length) {
            this.options.onCommand('editor_apply_edits', { files: diskFiles });
        }
        if (!diskFiles.length) {
            this._writeStatus(t('editor.status.renamedOthers', {
                count: clientApplied, name, others: 0,
            }));
        }
        this._toastTop('success', t('editor.rename.done', {
            current: clientApplied, disk: diskFiles.length,
        }));
    }

    /** 后端 `editor_edits_applied` 补丁：更新状态 / 关闭文件的结果 ✓ */
    setEditsApplied(patch: Record<string, unknown>): void {
        const results = Array.isArray(patch?.results)
            ? patch.results as Array<Record<string, unknown>> : [];
        if (!results.length) return;
        let ok = 0;
        let failed = 0;
        const failedPaths: string[] = [];
        for (const item of results) {
            if (item.ok) {
                ok += 1;
                // 打开但还没挂载的标签：直接用后端返回文本更新 ✓
                const tab = this.open.get(String(item.path || ''));
                if (tab && typeof item.text === 'string') {
                    tab.text = String(item.text);
                    tab.saved = String(item.text);
                    tab.editor.setValue(String(item.text));
                }
            } else {
                failed += 1;
                failedPaths.push(String(item.path || ''));
                this.options.onToast?.('warning',
                    t('editor.status.batchFailed', {
                        path: String(item.path || ''),
                        error: String(item.error || ''),
                    }));
            }
        }
        if (failedPaths.length) {
            this._toastTop('warning', t('editor.status.batchFailedMany', {
                n: failedPaths.length,
                paths: failedPaths.slice(0, 5).join(', '),
            }));
        }
        this._writeStatus(t('editor.status.batchResult', {
            ok, failed: failed
                ? t('editor.status.batchFailedPart', { n: failed }) : '',
        }));
    }

    /** 查找引用（LSP references → 列表里点一下跳过去 ✓） */
    private _findReferences(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        const handle = tab.editor.handle as unknown as {
            findReferences?: () => Promise<Array<{
                path: string; line: number; name: string }>>;
        } | null;
        if (!handle?.findReferences) return;
        void handle.findReferences().then((rows) => {
            if (!rows?.length) {
                this._writeStatus(t('editor.status.noReferences'));
                return;
            }
            const items: MenuItem[] = rows.slice(0, 60).map((row) => ({
                label: `${String(row.path || '').split(/[\/]/).pop()}`
                    + ` : ${row.line + 1}`,
                run: () => this._openAt(row.path, row.line),
            }));
            const box = this.element.getBoundingClientRect();
            showMenuBelow(this._anchor(box.left + 80, box.top + 60), items);
            this._writeStatus(t('editor.status.referencesFound', {
                n: rows.length,
            }));
        });
    }

    // ================================================ v1.3.7 编辑器增强
    /** 关窗口前提示（**切页面 / 切标签不提示**，用户 2026-11-08 明确要求 ✓） */
    private _bindUnloadGuard(): void {
        if (this.unloadBound) return;
        this.unloadBound = true;
        this.unloadHandler = (event: BeforeUnloadEvent) => {
            const files = this.unsavedFiles;
            if (!files.length) return;
            const text = t('editor.unload.unsaved', {
                n: files.length,
                names: files.slice(0, 5).join(', ')
                    + (files.length > 5 ? '…' : ''),
            });
            event.preventDefault();
            event.returnValue = text;
            return text;
        };
        window.addEventListener('beforeunload', this.unloadHandler);
    }

    /** 销毁编辑器：释放所有 PI 会话的监听 / 定时器 / DOM ✓ */
    destroy(): void {
        // ★ 真终端（xterm.js）要释放：否则页面关掉后 canvas / 定时器还在 ✓
        try {
            this.xtermView?.dispose();
        } catch { /* ignore */ }
        this.xtermView = null;
        for (const tab of this.piTabs.values()) {
            try {
                (tab.chat as unknown as { destroy?: () => void }).destroy?.();
            } catch { /* ignore */ }
        }
        this.piTabs.clear();
        if (this.unloadHandler) {
            window.removeEventListener('beforeunload', this.unloadHandler);
            this.unloadHandler = null;
        }
        if (this.previewTimer !== undefined) {
            window.clearTimeout(this.previewTimer);
            this.previewTimer = undefined;
        }
        this.element.remove();
    }

    /** 上报未保存文件（关 desk 时桌面端会用它弹确认 ✓） */
    private _reportDirty(): void {
        const files = this.unsavedFiles;
        const key = files.join('|');
        if (key === this.reportedDirty) return;
        this.reportedDirty = key;
        this.options.onCommand('editor_dirty', { files });
    }

    /** 有没有未保存的文件（关 desk 前提示用 ✓） */
    get unsavedFiles(): string[] {
        const out: string[] = [];
        for (const tab of this.open.values()) {
            if (tab.text !== tab.saved) out.push(tab.name);
        }
        return out;
    }

    /** `Ctrl+\`：左右分屏 ↔ 取消（菜单里有三种 ✓） */
    private _toggleSplit(): void {
        this._setSplitMode(this.splitOn ? 'none' : 'h');
    }

    /**
     * 设置分屏方式：`none` 单屏 / `h` 左右 / `v` 上下 ✓
     *
     * 分屏 = **两个 pane，每个 pane 自带标签条 + 编辑器**（用户 2026-12-18）；
     * 进来的新 pane 优先放「另一个已打开的会话」，其次别的文件 ✓
     */
    private _setSplitMode(mode: 'none' | 'h' | 'v'): void {
        if (!this.panesWrap || !this.paneBoxB) return;
        const next = mode === 'h' || mode === 'v' ? mode : 'none';
        if (next !== 'none') {
            this.splitMode = next;
            this.splitOn = true;
            this.panesWrap.dataset.split = next;
            this.paneBoxB.style.display = '';
            if (this.paneDivider) this.paneDivider.style.display = '';
            this.splitButton?.classList.toggle('on', true);
            this._applySplitRatio();
            // ② pane 1 还是空的 → 放一个「另一个已打开的会话 / 文件」✓
            if (!this.panePath[1] && !this.paneSession[1]
                    && !this.panePreview[1]) {
                const sessionOthers = [...this.piTabs.keys()].filter(
                    (id) => id !== this.activePi && this._paneOfTab(
                        this._tabKeyOfPi(id)) === 0);
                const sessionTarget = sessionOthers[sessionOthers.length - 1]
                    || '';
                if (sessionTarget) {
                    this._moveTabToPane(this._tabKeyOfPi(sessionTarget), 1);
                } else {
                    const others = [...this.open.keys()].filter(
                        (path) => path !== this.activePath && this._paneOfTab(
                            this._tabKeyOfFile(path)) === 0);
                    const target = others[others.length - 1] || '';
                    if (target) {
                        this._moveTabToPane(this._tabKeyOfFile(target), 1);
                    } else {
                        this.paneB!.innerHTML = '<div class="desk-editor-empty">'
                            + t('把另一个标签拖到这里（或再打开一个文件）✓') + '</div>';
                    }
                }
            }
            this._syncTabStrips();
            this._writeStatus(next === 'h'
                ? t('左右分屏：两个 pane 各有自己的标签条（可拖动分隔条 / 拖标签）')
                : t('上下分屏：两个 pane 各有自己的标签条（可拖动分隔条 / 拖标签）'));
            this.touchPiLayout();
            this.resize();
            return;
        }
        // ---- 退出分屏：pane 1 里的标签全部搬回 pane 0 ✓ ----
        const back: string[] = [];
        for (const [key, pane] of [...this.tabPane]) {
            if (pane === 1) back.push(key);
        }
        for (const key of back) this.tabPane.delete(key);
        const movedSession = this.paneSession[1];
        const movedPath = this.panePath[1];
        const movedPreview = this.panePreview[1];
        this.paneSession[1] = '';
        this.panePath[1] = '';
        this.panePreview[1] = '';
        this.activePane = 0;
        this.splitOn = false;
        this.splitMode = 'none';
        this.panesWrap.dataset.split = 'none';
        this.paneBoxB.style.display = 'none';
        // ★ 分屏比例是 pane 0 的 inline flex → 取消分屏要复位（不然只剩一半宽 ✗）
        if (this.paneBoxA) this.paneBoxA.style.flex = '';
        this.paneBoxB.style.flex = '';
        if (this.paneDivider) this.paneDivider.style.display = 'none';
        this.splitButton?.classList.toggle('on', false);
        if (this.paneB) this.paneB.textContent = '';
        this.paneBoxB.dataset.active = '0';
        if (this.paneBoxA) this.paneBoxA.dataset.active = '0';
        this._syncTabStrips();
        if (movedPreview && this.previewTabs.has(movedPreview)) {
            // ★ 退出分屏：正在显示预览的那一格（pane 1）搬到 pane 0 ✓
            this.panePreview[0] = movedPreview;
            this.panePath[0] = '';
            this.paneSession[0] = '';
        } else if (movedSession && this.piTabs.has(movedSession)) {
            this._activatePi(movedSession, 0);
        } else if (movedPath && this.open.has(movedPath)) {
            this._activate(movedPath, 0);
        }
        this._syncPreview();
        this._renderTabs();
        this._writeStatus(t('已退出分屏'));
        this.touchPiLayout();
        this.resize();
    }

    /** 分屏比例 → pane 0 的 flex-basis（左 / 上多大 ✓） */
    private _applySplitRatio(): void {
        if (!this.splitOn || !this.paneBoxA || !this.paneBoxB) return;
        const ratio = Math.min(0.85, Math.max(0.15, this.splitRatio));
        this.splitRatio = ratio;
        this.paneBoxA.style.flex = `0 0 ${(ratio * 100).toFixed(2)}%`;
        this.paneBoxB.style.flex = '1 1 auto';
    }

    /** 拖动两个 pane 之间的分隔条（要求 3）✓ */
    private _bindPaneDivider(divider: HTMLDivElement | null): void {
        if (!divider) return;
        divider.addEventListener('pointerdown', (event: PointerEvent) => {
            if (event.button !== 0 || !this.splitOn) return;
            event.preventDefault();
            const wrap = this.panesWrap;
            if (!wrap) return;
            const box = wrap.getBoundingClientRect();
            const vertical = this.splitMode === 'v';   // 上下 → 拖高度 ✓
            const base = vertical ? box.height : box.width;
            if (base <= 0) return;
            const move = (ev: PointerEvent) => {
                const offset = vertical
                    ? (ev.clientY - box.top) : (ev.clientX - box.left);
                this.splitRatio = Math.min(0.85,
                    Math.max(0.15, offset / base));
                this._applySplitRatio();
            };
            const up = () => {
                document.removeEventListener('pointermove', move);
                document.removeEventListener('pointerup', up);
                document.removeEventListener('pointercancel', up);
                document.body.classList.remove('desk-resizing-split-h',
                    'desk-resizing-split-v');
                this.touchPiLayout();
                this.resize();
            };
            document.addEventListener('pointermove', move);
            document.addEventListener('pointerup', up);
            document.addEventListener('pointercancel', up);
            document.body.classList.add(vertical
                ? 'desk-resizing-split-v' : 'desk-resizing-split-h');
        });
    }

    /** 「片段 ▾」：把代码片段插到光标处（按当前行缩进对齐 ✓） */
    private _insertSnippet(key: string): void {
        const snippet = SNIPPETS.find((item) => item.key === key);
        const tab = this.open.get(this.activePath);
        if (!snippet || !tab) return;
        const handle = tab.editor.handle as unknown as {
            getSelectionRange?: () => { from: number; to: number; text: string };
            insert?: (text: string) => void;
        } | null;
        if (!handle?.insert) {
            this._writeStatus(t('片段：编辑器还没准备好，稍后再试 ✓'));
            return;
        }
        const text = tab.text;
        const range = handle.getSelectionRange?.();
        const at = range ? range.from : text.length;
        const lineStart = text.lastIndexOf(String.fromCharCode(10),
            Math.max(0, at - 1)) + 1;
        const indent = (/^[ \t]*/.exec(text.slice(lineStart)) || [''])[0];
        handle.insert(indentSnippet(snippet.text, indent));
        this._writeStatus(t('已插入片段：{v1}', { v1: t(snippet.label) }));
    }

    // ------------------------------------------------------ 右侧 dock（调试）
    private _openDock(): void {
        // dock 目前只有「调试」一个页签（AI 已改成独立页签 ✓）
        if (!this.dock) return;
        this.dock.style.display = '';
        this._renderDock();
    }

    private _renderDock(): void {
        const body = this.dockBody;
        if (!body) return;
        body.textContent = '';
        try {
            this._renderDebug(body);
        } catch (error) {
            body.textContent = t('调试面板渲染失败：{v1}', {
                v1: String(error),
            });
        }
    }

    private _renderDebug(body: HTMLDivElement): void {
        const state = this.debugState || {};
        const status = String(state.status || '');
        const running = status === 'paused' || status === 'running';
        const head = document.createElement('div');
        head.className = 'desk-editor-dock-title';
        head.textContent = t('断点调试');
        body.appendChild(head);
        const info = document.createElement('div');
        info.className = 'desk-editor-debug-info';
        const rows = this.breakpoints.get(this._breakpointKey(this.activePath))
            || [];
        info.textContent = rows.length
            ? t('断点 {v1} 个：{v2}', {
                v1: rows.length,
                v2: rows.map((line) => line + 1).join(', '),
            })
            : t('还没有断点 —— 点行号左侧打红点，再按工具栏「调试」');
        body.appendChild(info);
        // 输出区：启动 / 用户脚本 print / 报错 都在这看得见 ✓
        const output = document.createElement('div');
        output.className = 'desk-editor-debug-out';
        const text = (this.debugOutput || []).slice(-200)
            .join(String.fromCharCode(10));
        output.textContent = text || t('（点工具栏「调试」后这里会打印过程）');
        body.appendChild(output);
        if (!status) return;
        const where = document.createElement('div');
        where.className = 'desk-editor-debug-where';
        where.textContent = t('状态：{v1}', { v1: status })
            + (state.path
                ? ` · ${String(state.path).split(/[\\/]/).pop()}` : '')
            + (typeof state.line === 'number' && Number(state.line) >= 0
                ? t(' : 第 {v1} 行', { v1: Number(state.line) + 1 }) : '');
        body.appendChild(where);
        const actions = document.createElement('div');
        actions.className = 'desk-editor-dock-actions';
        const add = (label: string, cmd: string) => {
            actions.appendChild(this._button(label, () => {
                this.options.onCommand('debug_cmd', { action: cmd });
            }));
        };
        if (running) {
            add(t('继续'), 'continue');
            add(t('单步'), 'next');
            add(t('步入'), 'step');
            add(t('步出'), 'out');
        }
        add(t('停止'), 'stop');
        body.appendChild(actions);
        const frames = (state.stack || []) as Array<Record<string, unknown>>;
        if (frames.length) {
            const stack = document.createElement('div');
            stack.className = 'desk-editor-debug-stack';
            stack.textContent = frames.map((frame, index) =>
                `#${index} ${String(frame.name || '?')}`
                + ` (${String(frame.path || '').split(/[\\/]/).pop()}`
                + `:${Number(frame.line || 0) + 1})`).join(String.fromCharCode(10));
            body.appendChild(stack);
        }
        const locals = (state.locals || {}) as Record<string, unknown>;
        const keys = Object.keys(locals);
        if (keys.length) {
            const vars = document.createElement('div');
            vars.className = 'desk-editor-debug-vars';
            vars.textContent = keys.slice(0, 60)
                .map((name) => `${name} = ${String(locals[name])}`)
                .join(String.fromCharCode(10));
            body.appendChild(vars);
        }
        const evalRow = document.createElement('div');
        evalRow.className = 'desk-editor-debug-eval';
        const input = document.createElement('input');
        input.placeholder = t('表达式求值（如 len(self.kline.close)）');
        input.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            this.options.onCommand('debug_cmd', {
                action: 'eval', arg: input.value,
            });
            input.value = '';
        });
        evalRow.appendChild(input);
        body.appendChild(evalRow);
    }

    // ------------------------------------------------------ 真终端（xterm）
    /**
     * 后端说「这是真 PTY」（`terminal_mode{pty:true}`）→ 起 xterm ✓
     *
     * 加载 `desk-xterm.js` 是**异步**的（约 500KB，懒加载）；失败就继续用
     * 老的「行输入」UI（`terminalPty` 仍为 true 但因为 `xtermView` 是 null，
     * `setTerminalData` 会把 base64 解成文字喂给老输出框 → 一样能用 ✓）
     */
    private ensureXterm(): void {
        if (this.xtermView || this.xtermCreating || !this.xtermHost) return;
        this.xtermCreating = true;
        void createTerminalView({
            theme: (this.options.theme || 'dark') as 'light' | 'dark',
            fontSize: this.fontPx,
            onData: (data: string) => {
                this.options.onCommand('terminal_input', { text: data });
            },
            onResize: (cols: number, rows: number) => {
                this.options.onCommand('terminal_resize', { cols, rows });
            },
            onCopy: (value: string) => this.options.onCommand?.(
                'clipboard_set', { text: value }),
            onPasteRequest: () => {
                this.options.onCommand('terminal_paste', {});
            },
            onRestart: () => {
                this.options.onCommand('terminal_restart', {});
            },
            onShellMenu: (anchor) => this._shellMenu(anchor),
            onSystem: () => {
                this.options.onCommand('terminal_system', {});
            },
            onClear: () => { /* xterm 自己已清 ✓ */ },
        }).then((view) => {
            this.xtermCreating = false;
            if (!view || !this.xtermHost) {
                view?.dispose?.();
                return;
            }
            this.xtermView = view;
            // 塞进面板（注意 host 里可能已经有别的东西 → 清掉）
            this.xtermHost.textContent = '';
            this.xtermHost.appendChild(view.element);
            this._applyTerminalLayout();
            view.fit();
            if (this.consoleOn && this.consoleTab === 'terminal') view.focus();
        }).catch(() => {
            this.xtermCreating = false;
        });
    }

    /** 真终端 / 老 UI 谁显示（PTY + xterm 就绪 → 只显示 xterm ✓） */
    private _applyTerminalLayout(): void {
        const pty = this.terminalPty && !!this.xtermView;
        if (this.xtermHost) {
            const showXterm = pty && this.consoleTab === 'terminal';
            this.xtermHost.style.display = showXterm ? '' : 'none';
        }
        if (this.terminalOutput) {
            this.terminalOutput.style.display = pty ? 'none' : '';
        }
        if (this.consoleRows?.terminal) {
            this.consoleRows.terminal.style.display = pty ? 'none' : '';
        }
    }

    /** 「切换 Shell」菜单（xterm 右键 / 工具条按钮共用 ✓） */
    private _shellMenu(anchor: { x: number; y: number }): void {
        const spot = this._anchor(anchor.x, anchor.y);
        showMenuBelow(spot, [
            { label: t('PowerShell（默认）'),
              run: () => this._reopenTerminal('') },
            { label: 'cmd.exe', run: () => this._reopenTerminal('cmd.exe /Q /K') },
            { label: 'bash（Git Bash / WSL）',
              run: () => this._reopenTerminal('bash -l') },
        ]);
    }

    // ------------------------------------------------------ 底部控制台
    /** 打开底部控制台（`terminal` / `repl` 两个页签 ✓） */
    openConsole(tab: 'terminal' | 'repl' = 'terminal'): void {
        if (!this.consolePane) return;
        this.consoleTab = tab;
        this.consoleOn = true;
        this.consolePane.style.display = '';
        // ★ 放大状态：高度交给 flex（不写死 consoleHeight ✓）
        this.consolePane.style.height = this.consoleMax
            ? '' : `${this.consoleHeight}px`;
        this._syncConsoleMax();
        if (this.consoleRows) {
            for (const [key, row] of Object.entries(this.consoleRows)) {
                row.style.display = key === tab ? '' : 'none';
            }
        }
        if (this.consoleTabs) {
            for (const [key, button] of Object.entries(this.consoleTabs)) {
                button.classList.toggle('on', key === tab);
            }
        }
        if (this.terminalOutput) {
            this.terminalOutput.style.display = tab === 'terminal' ? '' : 'none';
        }
        // 真终端：xterm 容器跟着页签显隐 ✓
        this._applyTerminalLayout();
        if (tab === 'terminal' && this.xtermView) {
            window.setTimeout(() => this.xtermView?.fit(), 20);
        }
        if (this.replOutput) {
            this.replOutput.style.display = tab === 'repl' ? '' : 'none';
        }
        if (tab === 'terminal') {
            // ★ 终端已经在跑 → **别**把 cwd 重置回资源管理器目录
            //   （用户 `cd ..` 之后点一下「终端」，目录就跳回去 → 看着像没变 ✗）
            if (!this.terminalLive || !this.terminalCwd) {
                this.terminalCwd = String(this.activeDir || this.root || '');
            }
            this.terminalLive = true;
            this._syncTerminalPrompt();
            // ★ v1.3.10：xterm 的 cols/rows 一起给后端（真 PTY 初始尺寸 ✓）
            const cols = this.xtermView?.cols || 0;
            const rows = this.xtermView?.rows || 0;
            this.options.onCommand('terminal_open', {
                cwd: this.activeDir || this.root,
                ...(cols && rows ? { cols, rows } : {}),
            });
            if (this.terminalPty) this.ensureXterm();
            if (this.xtermView && this.terminalPty) this.xtermView.focus();
            else this.terminalInput?.focus();
        } else {
            this.replInput?.focus();
        }
        this._syncConsoleStatus();
        this.touchPiLayout();
    }

    /** 控制台是否展开（测试用 ✓） */
    get consoleVisible(): boolean {
        return this.consoleOn;
    }

    /** 终端是否「放大」中（测试用 ✓） */
    get consoleMaxed(): boolean {
        return this.consoleMax;
    }

    /** 点「放大 / 恢复」（× 左边那个按钮 ✓） */
    private _toggleConsoleMax(): void {
        this.consoleMax = !this.consoleMax;
        this._syncConsoleMax();
        this.touchPiLayout();
    }

    /**
     * 把「放大 / 恢复」同步到 DOM ✓
     *
     * 放大 = 编辑区（`.desk-editor-body`，就是终端到上方工具栏之间那块）隐藏，
     * 终端 `flex: 1 1 auto` 占满；恢复 = 编辑区回来 + 高度回到 consoleHeight ✓
     */
    private _syncConsoleMax(): void {
        const on = this.consoleMax && this.consoleOn;
        const pane = this.consolePane;
        if (pane) {
            pane.classList.toggle('desk-editor-console-maxed', on);
            if (on) pane.style.height = '';                 // 交给 flex 撑满 ✓
            else if (this.consoleOn) {
                pane.style.height = `${this.consoleHeight}px`;
            }
        }
        if (this.editorBody) {
            this.editorBody.style.display = on ? 'none' : '';
        }
        if (this.consoleMaxButton) {
            this.consoleMaxButton.textContent = on ? '⤡' : '⤢';
            this.consoleMaxButton.title = on
                ? t('恢复终端（编辑区回来）')
                : t('放大终端（隐藏编辑区，占满到工具栏）');
            this.consoleMaxButton.classList.toggle('on', on);
        }
        // xterm 的 cols/rows 跟着变（放大 / 恢复都要重新 fit ✓）
        window.setTimeout(() => this.xtermView?.fit(), 20);
    }

    /** 换 shell 重开终端（VS Code 也这么做 ✓） */
    private _reopenTerminal(shell: string): void {
        this.options.onCommand('terminal_close', {});
        // 换 shell = 重开 → 目录回到资源管理器当前目录 ✓
        this.terminalCwd = String(this.activeDir || this.root || '');
        this.terminalLive = true;
        this._syncTerminalPrompt();
        this.options.onCommand('terminal_open', { shell,
            cwd: this.activeDir || this.root });
        if (this.terminalOutput) this.terminalOutput.textContent = '';
        this.xtermView?.clear();
        this._appendTerminal(t('$ （切换 shell：{v1}）', {
            v1: shell || t('系统默认'),
        }));
    }

    /** ↑↓ 翻历史（到顶 / 到底就清空 ✓） */
    private _historyStep(input: HTMLInputElement | null,
                         rows: string[], up: boolean,
                         kind: 'terminal' | 'repl'): void {
        if (!input || !rows.length) return;
        const key = kind === 'terminal' ? 'terminalHistoryAt' : 'replHistoryAt';
        let at = this[key];
        at = up ? Math.min(rows.length - 1, at + 1) : Math.max(-1, at - 1);
        this[key] = at;
        input.value = at < 0 ? '' : (rows[rows.length - 1 - at] || '');
        input.selectionStart = input.value.length;
    }

    private _sendTerminal(text: string): void {
        const line = String(text || '');
        if (!line.trim()) return;
        this.terminalHistory.push(line);
        if (this.terminalHistory.length > 200) this.terminalHistory.shift();
        this.terminalHistoryAt = -1;
        if (this.terminalInput) this.terminalInput.value = '';
        this._trackCd(line);
        this.options.onCommand('terminal_input', { text: line });
    }

    /**
     * `cd xxx` → 提示符跟着变（用户 2026-11-08：搞不清在哪个目录 ✓）
     *
     * 这里只是**本地估算**（敲下回车立刻变，不用等 shell 回话）；
     * Windows 上后端还会从 shell 的提示符读出**真实** cwd 推回来
     * （`terminal_cwd`）→ 以它为准 ✓（用户 2026-11：`cd ..` 后目录要跟着变）
     */
    private _trackCd(line: string): void {
        const text = String(line || '').trim();
        // 只处理**单独的** cd 命令；`cd x && y` / 管道这种就别猜了 ✗
        const matched = /^cd(?:\s+(.*))?$/i.exec(text);
        if (!matched) return;
        if (/[&|;<>]/.test(text)) return;
        let target = String(matched[1] || '').trim()
            .replace(/^\/d\s+/i, '');              // `cd /d D:\x` ✓
        target = target.replace(/^"(.*)"$/, '$1').replace(/^'(.*)'$/, '$1');
        if (!this.terminalCwd) return;
        const win = /^[A-Za-z]:/.test(this.terminalCwd)
            || this.terminalCwd.indexOf('\\') >= 0;
        const sep = win ? '\\' : '/';
        if (!target || target === '~') {
            // `cd` 不带参数 / `~` = 家目录（Windows 后端会用提示符纠正 ✓）
            this.terminalCwd = win ? 'C:\\Users' : '~';
            this._syncTerminalPrompt();
            return;
        }
        // 绝对路径（`C:\x` / `/x` / `\x`）→ 从头开始；相对路径 → 从现在这里走 ✓
        const absolute = /^[A-Za-z]:[\\/]/.test(target) || /^[\\/]/.test(target);
        let parts: string[];
        if (absolute) {
            parts = [];
            if (win && /^[\\/]/.test(target)) {
                // `\x` = 当前盘的根 ✓
                const drive = /^[A-Za-z]:/.exec(this.terminalCwd);
                target = (drive ? drive[0] : 'C:') + target;
            }
        } else {
            parts = this.terminalCwd.split(/[\\/]/).filter(Boolean);
        }
        for (const segment of target.split(/[\\/]/)) {
            if (!segment || segment === '.') continue;
            if (segment === '..') {
                if (parts.length > 1) parts.pop();   // 不越过盘符 / 根 ✓
                continue;
            }
            parts.push(segment);
        }
        let next = parts.join(sep);
        if (!win && /^\//.test(String(matched[1] || '').trim())) {
            next = '/' + next.replace(/^\/+/, '');
        }
        this.terminalCwd = next;
        this._syncTerminalPrompt();
    }

    /** 提示符显示目录最后一段（`indicators>`，完整路径在 title 里 ✓） */
    private _syncTerminalPrompt(): void {
        const node = this.terminalPromptEl;
        if (!node) return;
        const path = String(this.terminalCwd || '');
        if (!path) {
            node.textContent = '>';
            node.title = '';
            return;
        }
        const parts = path.split(/[\\/]/).filter(Boolean);
        node.textContent = (parts[parts.length - 1] || path) + '>';
        node.title = path;
    }

    private _appendTerminal(text: string): void {
        const node = this.terminalOutput;
        if (!node) return;
        const line = document.createElement('div');
        line.className = 'desk-editor-repl-line';
        // 终端输出带 ANSI 颜色 → 转成 span（VS Code 同款观感 ✓）
        this._renderAnsi(line, String(text ?? ''));
        node.appendChild(line);
        while (node.childElementCount > 500) node.removeChild(node.firstChild!);
        // 「跟随输出」：用户往上翻时不要抢滚动条（VS Code 行为 ✓）
        if (!this.terminalPinned) node.scrollTop = node.scrollHeight;
    }

    /** 极简 ANSI SGR → span（16 色 + 粗体 + 下划线 ✓） */
    private _renderAnsi(target: HTMLElement, text: string): void {
        const code = /\u001b\[([0-9;]*)m/g;
        let index = 0;
        let match: RegExpExecArray | null;
        const palette = ['#2e3440', '#ef5350', '#26a69a', '#e5c07b',
            '#61afef', '#c678dd', '#56b6c2', '#d8d9db', '#7f8c98',
            '#ff6b6b', '#4dd0a5', '#ffd166', '#82b1ff', '#e39ff6',
            '#7fdde8', '#ffffff'];
        while ((match = code.exec(text)) !== null) {
            const chunk = text.slice(index, match.index);
            if (chunk) target.appendChild(document.createTextNode(chunk));
            index = match.index + match[0].length;
            const codes = (match[1] || '0').split(';').map(Number);
            if (codes.includes(0)) continue;
            const span = document.createElement('span');
            let style = '';
            for (const value of codes) {
                if (value >= 30 && value <= 37) {
                    style += `color:${palette[value - 30 + 1]};`;
                } else if (value >= 90 && value <= 97) {
                    style += `color:${palette[value - 90 + 9]};`;
                } else if (value === 1) {
                    style += 'font-weight:600;';
                } else if (value === 2) {
                    style += 'opacity:.75;';
                } else if (value === 4) {
                    style += 'text-decoration:underline;';
                } else if (value === 7) {
                    style += 'background:var(--desk-hover);';
                }
            }
            span.setAttribute('style', style);
            code.lastIndex = index;
            const next = /\u001b\[[0-9;]*m/.exec(text.slice(index));
            const stop = next ? index + next.index : text.length;
            span.textContent = text.slice(index, stop);
            target.appendChild(span);
            index = stop;
            code.lastIndex = index;
        }
        if (index < text.length) {
            const rest = text.slice(index);
            // 去掉残留的控制字符（进度条里的 `\r` 之类 ✓）
            target.appendChild(document.createTextNode(rest.replace(/\u001b\[[0-9;]*[A-Za-z]/g, '')));
        }
    }

    private _syncConsoleStatus(): void {
        const node = this.element.querySelector('[data-console]') as
            HTMLElement | null;
        if (!node) return;
        node.textContent = this.consoleOn
            ? (this.consoleTab === 'terminal' ? t('终端') : 'REPL')
            : '';
    }

    private _sendRepl(code: string): void {
        const text = String(code || '').trim();
        if (!text) return;
        this.replHistory.push(text);
        if (this.replHistory.length > 100) this.replHistory.shift();
        if (this.replInput) this.replInput.value = '';
        this._appendRepl(`>>> ${text}`, 'in');
        this.options.onCommand('repl_eval', { code: text });
    }

    private _appendRepl(text: string, kind: 'in' | 'out' | 'err' = 'out'): void {
        const node = this.replOutput;
        if (!node) return;
        const line = document.createElement('div');
        line.className = `desk-editor-repl-line ${kind}`;
        this._renderAnsi(line, String(text ?? ''));
        node.appendChild(line);
        while (node.childElementCount > 500) node.removeChild(node.firstChild!);
        node.scrollTop = node.scrollHeight;
    }

    // ------------------------------------------------------- 断点 / 调试
    /** 断点表的 key（Windows 统一小写 ✓） */
    private _breakpointKey(path: string): string {
        const value = String(path || '');
        return /^[A-Za-z]:/.test(value) ? value.toLowerCase() : value;
    }

    /** 断点：点行号左侧 → 打 / 取消（后端也存一份，启动调试时用 ✓） */
    private _toggleBreakpoint(path: string, line: number): void {
        if (!path) return;
        // ⚠ map 的 key 用小写，但 `open` 的 key 是**原始路径** ——
        //   以前直接把 path 改小写会导致 `this.open.get()` 查不到 tab，
        //   红点就画不出来 ✗（用户 2026-11-08 反馈）
        const key = this._breakpointKey(path);
        const rows = new Set(this.breakpoints.get(key) || []);
        if (rows.has(line)) rows.delete(line);
        else rows.add(line);
        const list = [...rows].sort((a, b) => a - b);
        this.breakpoints.set(key, list);
        const tab = this.open.get(path);
        (tab?.editor.handle as unknown as {
            setBreakpoints?: (lines: number[]) => void;
        } | null)?.setBreakpoints?.(list);
        this.options.onCommand('debug_breakpoints', { path, lines: list });
        if (this.dock && this.dock.style.display !== 'none') this._renderDock();
        this._writeStatus(list.length
            ? t('断点 {v1} 个（第 {v2} 行）', {
                v1: list.length,
                v2: list.map((l) => l + 1).join(', '),
            })
            : t('已取消全部断点'));
    }

    /** 当前行断点开关（右键 / F9 ✓） */
    private _toggleBreakpointAtCursor(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        const cursor = this.element.querySelector('[data-cursor]')
            ?.textContent || '';
        const match = /(?:行|Line)\s*(\d+)/i.exec(cursor);
        const line = match ? Number(match[1]) - 1 : 0;
        this._toggleBreakpoint(tab.path, line);
    }

    /** AI 回答里的代码块 → 插到当前文件光标处（用户点了才插 ✓） */
    insertAtCursor(code: string): void {
        const tab = this.open.get(this.activePath);
        const text = String(code || '');
        if (!tab || !text) return;
        // `handle.insert` 是必有的（CodeEditor 接口），只是类型上可选 ✓
        (tab.editor.handle as unknown as {
            insert: (value: string) => void;
        }).insert(text);
        this._writeStatus(t('已插入 {v1} 行代码（Ctrl+Z 可撤销）', {
            v1: text.split(String.fromCharCode(10)).length,
        }));
    }

    // =========================================================== PI 助手
    /** 「PI」按钮：会话列表 ↔ 资源管理器（用户要求：再点一下切回来 ✓） */
    private togglePiPanel(): void {
        if (this.piEnabled === false) return;
        if (this.piInstalled === false) {
            this.options.onToast?.('warning', PI_INSTALL_HINT);
            this._writeStatus(PI_INSTALL_HINT);
            return;
        }
        this.piOpen = !this.piOpen;
        this._ensurePiPanel();
        const tree = this.tree;
        const outlineHead = this.outlineHead;
        const outline = this.outline;
        if (this.piPanel) {
            this.piPanel.element.style.display = this.piOpen ? '' : 'none';
            this.piPanel.setProject(this.root);
        }
        tree.style.display = this.piOpen ? 'none' : '';
        this.outlineResizer.style.display = this.piOpen ? 'none' : '';
        outlineHead.style.display = this.piOpen ? 'none' : '';
        outline.style.display = this.piOpen ? 'none' : '';
        this.piButton?.classList.toggle('on', this.piOpen);
        if (this.piOpen) {
            this.options.onCommand('pi_sessions', { ...this._piFlag() });
            this.options.onCommand('pi_models', {});
        } else {
            this.options.onCommand('explorer_list', { path: this.root });
            window.setTimeout(() => {
                this.applyOutlineRatio();
                this._refreshOutline();
            }, 0);
        }
    }

    /** PI 按钮状态：没装 pi → **禁用** + tooltip 提示（用户 2026-11-08 ✓） */
    private _syncPiButton(): void {
        const button = this.piButton;
        if (!button) return;
        const missing = this.piInstalled === false;
        button.disabled = missing;
        button.classList.toggle('off', missing);
        button.title = missing
            ? PI_INSTALL_HINT
            : t('PI 会话（再点一下回到资源管理器）');
    }

    private _ensurePiPanel(): void {
        if (this.piEnabled === false || this.piPanel) return;
        this.piPanel = new PiPanel({
            onCommand: (cmd, payload) => {
                // ★ `pi_sessions` 必须带上**本面板的根**：后端以前按
                //   `_pi_root()`（PI 独立界面记的目录）回 dir → 资源管理器
                //   切目录后会话列表还按旧目录过滤（用户 2026-12-25 ✗）
                if (cmd === 'pi_sessions') {
                    const base = (payload && typeof payload === 'object')
                        ? payload as Record<string, unknown> : {};
                    this.options.onCommand(cmd, { ...base, dir: this.root });
                    return;
                }
                this.options.onCommand(cmd, payload);
            },
            onToast: (level, text) => this.options.onToast?.(level, text),
            onOpen: (id) => this.openPiSession(id),
            onNew: () => {
                const before = this.piTabs.size;
                this.options.onCommand('pi_new_session', { cwd: this.root });
                window.setTimeout(() => {
                    if (this.piTabs.size === before && !this.piRows.length) {
                        this.options.onToast?.('warning',
                            t('后端没有响应 pi_new_session：确认用 ')
                            + t('python -m minibt desk 启动（仓库版 ≥ 1.3.7）'));
                    }
                }, 1500);
            },
            onModels: () => this._openPiModels(),
            onSkills: () => this._openPiSkills(),
            // ★ 切目录：走后端统一入口 → 资源管理器 + 会话列表一起切 ✓
            onDir: (path) => this.options.onCommand('explorer_set_root',
                                                    { path,
                                                      ...this._piFlag() }),
            onPickDir: () => this.options.onCommand('explorer_pick',
                                                    this._piFlag()),
            onPin: (id, on) => this.options.onCommand('pi_pin', { id, on }),
        });
        this.piPanel.element.style.display = 'none';
        // 插在文件树后面（同一个左栏容器 ✓）
        this.side?.appendChild(this.piPanel.element);
    }

    private _openPiModels(): void {
        if (this.piEnabled === false) return;
        if (!this.piModels) {
            this.piModels = new PiModelsDialog({
                theme: themeMode(this.options.theme),
                onCommand: (cmd, payload) =>
                    this.options.onCommand(cmd, payload),
                onToast: (level, text) => this.options.onToast?.(level, text),
            });
        }
        // ★ 先把缓存喂进去（后端慢 / 没回包也不留白 ✓）
        if (this.piModelsPatch) this.piModels.setData(this.piModelsPatch);
        this.piModels.open();
        this.options.onCommand('pi_models', {});
        this.options.onCommand('pi_status', {});
        window.setTimeout(() => {
            if (!this.piModelsPatch && this.piModels) {
                this.piOffline = true;
                this.piModels.setOffline();
            }
        }, 1500);
    }

    private _openPiSkills(): void {
        if (this.piEnabled === false) return;
        if (!this.piSkills) {
            this.piSkills = new PiSkillsDialog({
                theme: themeMode(this.options.theme),
                onCommand: (cmd, payload) =>
                    this.options.onCommand(cmd, payload),
                onToast: (level, text) => this.options.onToast?.(level, text),
            });
        }
        if (this.piSkillsPatch) this.piSkills.setSkills(this.piSkillsPatch);
        this.piSkills.open();
        this.options.onCommand('pi_skills', {});
        window.setTimeout(() => {
            if (!this.piSkillsPatch && this.piSkills) {
                this.options.onToast?.('warning',
                    t('后端没有响应 pi_skills：确认用 python -m minibt desk 启动')
                    + t('（仓库版 ≥ 1.3.7）'));
            }
        }, 1500);
    }

    /** pane 的宿主元素（右栏没建就用左栏 ✓） */
    private _paneHost(pane: number): HTMLDivElement {
        return pane === 1 && this.paneB ? this.paneB : this.host;
    }

    /**
     * 这次打开应该挂到哪一栏：**标签归属**优先（要求 2：自己的标签只在
     * 自己的 pane 里打开 ✓）
     */
    private _targetPane(id: string): number {
        const owner = this._paneOfTab(this._tabKeyOfPi(id));
        if (!this.splitOn) return 0;
        return owner === 1 ? 1 : 0;
    }

    /** pane 0 / 1 哪个是「当前激活」（标签条下划线 + 状态用 ✓） */
    private _syncActivePane(): void {
        if (this.paneBoxA) {
            this.paneBoxA.dataset.active = this.activePane === 0 ? '1' : '0';
        }
        if (this.paneBoxB) {
            this.paneBoxB.dataset.active = this.activePane === 1 ? '1' : '0';
        }
    }

    /**
     * 这个标签应该放在哪个 pane ✓
     *
     * * 调用方没指定 pane（`undefined`）→ 用它**自己的归属**（要求 2 ✓）
     * * 显式指定了别的 pane → 把归属改过去（拖拽 / 点文件 / 跟随 ✓）
     */
    private _resolvePane(key: string, pane?: number): number {
        if (pane === undefined || pane === null || Number.isNaN(Number(pane))) {
            return this._paneOfTab(key);
        }
        const target = Number(pane) === 1 ? 1 : 0;
        if (target === 1 && !this.splitOn) return 0;    // 没分屏 → 只能 pane 0
        this._setTabPane(key, target);
        return target;
    }

    /**
     * **要分屏时**：没分屏 → 先开左右分屏；返回「另一个 pane」✓
     *
     * 要求 5（点「文件已更改」）/ 要求 6（跟随 PI 助手）共用 ✓
     */
    private _ensureSplitForOpen(): number {
        if (!this.splitOn) this._setSplitMode('h');
        return this.activePane === 0 ? 1 : 0;
    }

    /**
     * 资源管理器右键「在分屏中打开」✓ 2026-12-19（用户要求 1）
     *
     * - 还没分屏 → 默认**左右分屏**，文件落到新开的右栏 ✓
     * - 已经分屏 → 放到「另一个」分屏（不是当前激活那一栏）✓
     *
     * 复用 `_ensureSplitForOpen()`（点「文件已更改」/ 跟随用的同一套 ✓）
     */
    private _openInSplit(path: string): void {
        const file = String(path || '');
        if (!file) return;
        const target = this._ensureSplitForOpen();
        this._openPathInPane(file, target);
    }

    /** PI 工具：关闭编辑器页签 / PI 会话（全部或指定）✓ */
    closeTabs(kind: string, ids: string[] = [], all = false): number {
        let closed = 0;
        if (kind === 'pi') {
            const targets = all ? [...this.piTabs.keys()] : ids;
            for (const id of targets) {
                if (!this.piTabs.has(id)) continue;
                this.closePiSession(id);
                closed += 1;
            }
            this._syncWelcome();       // 全关掉 → 回到初始化页 ✓
            return closed;
        }
        const targets = all ? [...this.open.keys()] : ids;
        for (const path of targets) {
            if (!this.open.has(path)) continue;
            this._closeTab(path);
            closed += 1;
        }
        this._syncWelcome();
        return closed;
    }

    /** 设置 → PI 助手：应用到所有已打开的会话 + 之后新开的会话 ✓ */
    setPiSettings(values: Record<string, unknown>): void {
        this.piSettings = normalizePiAssistantSettings(values);
        const followRaw = values.pi_follow_sessions;
        if (followRaw && typeof followRaw === 'object') {
            if (!sharedPiFollowSessions) {
                const clean: Record<string, boolean> = {};
                for (const [key, enabled] of Object.entries(
                        followRaw as Record<string, unknown>)) {
                    if (enabled === true) clean[key] = true;
                }
                sharedPiFollowSessions = clean;
            }
            this.piFollowSessions = sharedPiFollowSessions;
        }
        for (const tab of this.piTabs.values()) {
            tab.chat.setFollowAgent?.(
                this.piFollowSessions[tab.id] === true);
        }
        // 输入历史上限变小 → 所有已保存会话一起裁剪并落盘 ✓
        const limit = this.piSettings.historyLimit;
        const nextHistories: Record<string, string[]> = {};
        let historyChanged = false;
        for (const [key, rows] of Object.entries(this.piHistories || {})) {
            const clipped = normalizeInputHistory(rows, limit);
            if (clipped.length !== (rows || []).length) historyChanged = true;
            if (clipped.length) nextHistories[key] = clipped;
            else if ((rows || []).length) historyChanged = true;
        }
        if (historyChanged) {
            sharedPiHistories = nextHistories;
            this.piHistories = nextHistories;
            this.options.onCommand('set_setting',
                { key: 'pi_input_history', value: nextHistories });
        }
        for (const tab of this.piTabs.values()) {
            try {
                (tab.chat as unknown as {
                    applyPiSettings?: (vals: Record<string, unknown>) => void;
                }).applyPiSettings?.(values);
            } catch { /* ignore */ }
        }
    }

    /** 目录类命令带上 `pi: true`（PI 页只改自己的根 ✓） */
    private _piFlag(): Record<string, unknown> {
        return this.options.piRoot ? { pi: true } : {};
    }

    /**
     * 「当前激活标签」跟着**所在 pane** 走 ✓ 2026-12-19（用户要求 2）
     *
     * 返回有没有换（换过 → 调用方要重画标签条 / 按钮 ✓）
     */
    private _syncPaneActiveTab(pane: number): boolean {
        const target = Number(pane) === 1 && this.splitOn ? 1 : 0;
        const path = String(this.panePath[target] || '');
        const session = String(this.paneSession[target] || '');
        if (path && this.open.has(path)) {
            this.activePi = '';
            if (this.activePath === path) return false;
            this.activePath = path;
            this._noteTab(this._tabKeyOfFile(path));
            return true;
        }
        if (session && this.piTabs.has(session)) {
            if (this.activePi === session && !this.activePath) return false;
            this.activePath = '';
            this.activePi = session;
            this._noteTab(this._tabKeyOfPi(session));
            return true;
        }
        return false;
    }

    /** 初始化页要不要显示：PI 独立界面 + 没有任何会话/文件页签 ✓ */
    private _syncWelcome(): void {
        if (!this.welcome) return;
        let hasSession = !!this.activePi && this.piTabs.has(this.activePi);
        let hasFile = !!this.activePath && this.open.has(this.activePath);
        // ★ 有页签但**一个都没激活** → 先把最后一个激活（否则宿主是空的，
        //   界面一片空白 —— 用户 2026-11-08 截图反馈 ✗）。先自愈再判断 ✓
        if (!hasSession && !hasFile) {
            // ★ 自愈也走「最近用过的」优先（和关标签的回退一致 ✓）
            if (this._activateMostRecent()) return;
        }
        // 真的一无所有 → 初始化页
        const show = !hasSession && !hasFile;
        this.welcome.element.style.display = show ? '' : 'none';
        // ★ 初始化页和「编辑器 / 对话宿主」**互斥**：以前只藏宿主，
        //   两个 flex 项并排 → 对话区被挤到 0 宽（漏看右侧按钮 ✗）
        const panes = this.panesWrap || this.host.parentElement;
        if (panes) panes.style.display = show ? 'none' : '';
        this.piTabs.forEach((tab) => tab.chat.element
            .style.setProperty('display', show ? 'none' : ''));
    }

    /**
     * 初始化页发送 = 「**先建会话（落盘），再问模型**」✓
     *
     * 用户 2026-11-08：以前初始化页的对话"能聊"，但会话没保存、左边列表也看不到
     * —— 根因是前端先 `pi_new_session`、再等会话补丁发文字，中间任何一环没回来
     * 就只剩前端在聊 ✗。
     *
     * 现在只走**一条**路：`pi_send{id:""}` → 后端 `_on_pi_send` 发现没有会话就先
     * `create_session(title = 首句话)` + `save_session` + 推 `pi_session` /
     * `pi_sessions`，然后才开始跑模型（顺序固化在后端，前端不再兜底）。
     */
    private _sendFromWelcome(text: string): void {
        const value = String(text || '').trim();
        if (!value) return;
        this.welcome && (this.welcome.setText(''));
        this.pendingPiSend = value;
        this.options.onCommand('pi_send', {
            id: '',
            text: value,
            cwd: this.root,
            title: value.slice(0, 40),
        });
        this._writeStatus(t('正在新建 PI 会话并发送…'));
    }

    /**
     * PI 页布局：从左栏宽度 / 输入框高度 / 上次的会话或文件（`setSettings` 带过来 ✓）
     *
     * 用户 2026-11 要求：PI 页关掉（或程序退出）再打开时要**还原**布局 +
     * 上次打开的对话 / 文件。
     */
    applyPiLayout(values: Record<string, unknown>): void {
        if (!this.options.piRoot) return;
        const width = Number(values.pi_side_width || 0);
        if (Number.isFinite(width) && width >= 160) {
            const nextWidth = Math.min(400, Math.round(width));
            // ★ 只在真的变了才改样式：设置补丁每次到达都重设 → 触发重排 ✗
            if (Math.abs(nextWidth - this.piSideWidth) > 0.5) {
                this.piSideWidth = nextWidth;
                this.setSideWidth(this.piSideWidth);
            }
        }
        // ★ 比例优先（`pi_input_ratio`）—— 换窗口大小也还是上次那个比例 ✓
        const ratio = Number(values.pi_input_ratio || 0);
        if (Number.isFinite(ratio) && ratio > 0.05 && ratio < 0.9) {
            const nextRatio = Math.round(ratio * 1000) / 1000;
            if (Math.abs(nextRatio - this.piInputRatio) > 0.0005) {
                this.piInputRatio = nextRatio;
                this.applyComposerRatio(this.piInputRatio);
            }
        }
        const height = Number(values.pi_input_height || 0);
        if (Number.isFinite(height) && height >= 44) {
            const nextHeight = Math.min(
                this.piSettings.inputMaxHeight || 600, Math.round(height));
            if (!this.piInputRatio
                    && Math.abs(nextHeight - this.piInputHeight) > 0.5) {
                this.piInputHeight = nextHeight;
                this.applyComposerHeight(this.piInputHeight);
            }
        }
        const drafts = values.pi_drafts;
        if (drafts && typeof drafts === 'object') {
            // ★ 只在首次从设置初始化；之后以进程内共享缓存为准（否则重开 PI
            //   页时 app.settingsValues 里的旧草稿会覆盖刚输入的内容 ✗）
            if (!sharedPiDrafts) {
                sharedPiDrafts = { ...(drafts as Record<string, unknown>) };
            }
            this.piDrafts = sharedPiDrafts;
        }
        const histories = values.pi_input_history;
        if (histories && typeof histories === 'object') {
            if (!sharedPiHistories) {
                const clean: Record<string, string[]> = {};
                for (const [key, rows] of Object.entries(
                        histories as Record<string, unknown>)) {
                    const valuesRows = normalizeInputHistory(rows, 1000);
                    if (valuesRows.length) clean[key] = valuesRows;
                }
                sharedPiHistories = clean;
            }
            this.piHistories = sharedPiHistories;
        }
        const session = String(values.pi_last_session || '');
        if (session) this.piLastSession = session;
        const file = String(values.pi_last_file || '');
        if (file) this.piLastFile = file;
        // ★ 分屏 + 每个 pane 的标签 + 底部终端（`pi_layout`，用户 2026-12-19）✓
        //   只在首次从设置初始化；之后以进程内共享缓存为准（否则重开 PI 页时
        //   旧设置会把刚改好的布局盖回去 ✗）
        if (values.pi_layout && typeof values.pi_layout === 'object'
                && !sharedPiLayout) {
            sharedPiLayout = normalizePiLayout(values.pi_layout);
        }
        if (!this.piLayoutSaved && sharedPiLayout) {
            this.piLayoutSaved = sharedPiLayout;
        }
        this.piLayoutSeen = true;
        this._restorePiLast();
    }

    /** 左栏宽度（PI 布局恢复用 ✓） */
    setSideWidth(width: number): void {
        const value = Math.max(160, Math.min(400, Math.round(width)));
        if (this.sideBox) {
            this.sideBox.style.flex = `0 0 ${value}px`;
            this.sideBox.style.width = `${value}px`;
        }
        this.piSideWidth = value;
    }

    /** 把记住的输入框高度套到所有已开的对话页 ✓ */
    private applyComposerHeight(height: number): void {
        this.piInputHeight = Math.max(0, Math.round(height));
        this.piTabs.forEach((tab) => {
            (tab.chat as unknown as {
                setComposerHeight?: (px: number) => void;
            }).setComposerHeight?.(this.piInputHeight);
        });
    }

    /** 把记住的**比例**套到所有已开的对话页 ✓ */
    private applyComposerRatio(ratio: number): void {
        this.piInputRatio = Math.max(0, ratio);
        this.piTabs.forEach((tab) => {
            (tab.chat as unknown as {
                setComposerRatio?: (value: number) => void;
            }).setComposerRatio?.(this.piInputRatio);
        });
    }

    /** 当前 PI 页布局快照（分屏 + 每个 pane 的标签 + 底部终端 ✓） */
    private piLayoutSnapshot(): PiLayoutSnapshot {
        const panes: [PiPaneSnapshot, PiPaneSnapshot] = [
            { tabs: [], active: '' }, { tabs: [], active: '' },
        ];
        const push = (key: string) => {
            panes[this._paneOfTab(key) === 1 ? 1 : 0].tabs.push(key);
        };
        for (const path of this.open.keys()) push(this._tabKeyOfFile(path));
        for (const id of this.piTabs.keys()) push(this._tabKeyOfPi(id));
        for (const index of [0, 1]) {
            const path = String(this.panePath[index] || '');
            const session = String(this.paneSession[index] || '');
            panes[index].active = path ? this._tabKeyOfFile(path)
                : (session ? this._tabKeyOfPi(session) : '');
        }
        return {
            v: 1,
            split: this.splitOn ? this.splitMode : 'none',
            ratio: Math.round(this.splitRatio * 1000) / 1000,
            activePane: this.activePane === 1 ? 1 : 0,
            panes,
            console: {
                on: !!this.consoleOn,
                tab: this.consoleTab === 'repl' ? 'repl' : 'terminal',
                height: Math.round(this.consoleHeight || 220),
                max: !!this.consoleMax,
            },
        };
    }

    /** 布局 / 标签 / 终端变了 → 立刻存一次（不用等关程序 / 退出 ✓） */
    private touchPiLayout(): void {
        if (!this.options?.piRoot) return;
        if (this.piLayoutRestoring || !this.piLayoutSeen) return;
        this.savePiPageState();
    }

    /** 把 PI 页布局写进设置（内容没变就不重复发 ✓） */
    private savePiPageState(): void {
        if (!this.options?.piRoot) return;
        const snap = this.piLayoutSnapshot();
        sharedPiLayout = snap;
        const json = JSON.stringify(snap);
        if (json === this.piLayoutSent) return;
        this.piLayoutSent = json;
        this.options.onCommand('set_setting',
                               { key: 'pi_layout', value: snap });
    }

    /** 布局里的会话标签，得等会话列表（或 pi 状态）到了才好判断在不在 ✓ */
    private _piLayoutReady(layout: PiLayoutSnapshot): boolean {
        const needs = layout.panes.some((pane) => (pane.tabs || [])
            .some((key) => String(key).startsWith('pi:')));
        if (!needs) return true;
        if (this.piInstalled === false) return true;    // pi 都没装 → 只剩文件 ✓
        return this.piRows.length > 0;
    }

    /**
     * 按上次的布局还原 PI 页：分屏方式 + 每个 pane 的标签 + 底部终端 ✓
     *
     * 顺序有讲究：**当前显示的那边放最后** —— 文件是后端异步回来的，
     * 后发起的 `editor_restore` 后到，自然成为「当前标签」✓
     */
    private _restorePiLayout(layout: PiLayoutSnapshot): void {
        this.piLayoutRestoring = true;
        try {
            if (layout.split === 'h' || layout.split === 'v') {
                this.splitRatio = layout.ratio;
                this._setSplitMode(layout.split);
            }
            const order = layout.activePane === 1 ? [0, 1] : [1, 0];
            for (const index of order) {
                const snap = layout.panes[index] || { tabs: [], active: '' };
                const active = String(snap.active || '');
                const queue = (snap.tabs || []).filter(
                    (key) => key !== active);
                if (active) queue.push(active);
                for (const key of queue) this._restorePiTab(key, index);
            }
            const dock = layout.console;
            if (dock) {
                this.consoleHeight = Math.max(120,
                                              Math.round(dock.height || 220));
                this.consoleMax = dock.max === true;
                if (dock.on) {
                    this.openConsole(dock.tab === 'repl' ? 'repl' : 'terminal');
                }
            }
        } finally {
            this.piLayoutRestoring = false;
        }
        this.piLayoutSent = JSON.stringify(this.piLayoutSnapshot());
    }

    /** 还原布局里的一个标签（`pi:<id>` / `file:<path>`）到指定 pane ✓ */
    private _restorePiTab(key: string, pane: number): void {
        const text = String(key || '');
        const where = pane === 1 && this.splitOn ? 1 : 0;
        if (text.startsWith('pi:')) {
            const id = text.slice(3);
            if (!id || this.piInstalled === false) return;
            // 会话被删掉了 → 跳过（别开一个空标签 ✗）
            if (this.piRows.length
                    && !this.piRows.some((row) => String(row.id) === id)) {
                return;
            }
            this.pendingPane = where;
            this.openPiSession(id, where);
            return;
        }
        const path = text.slice('file:'.length);
        if (!path) return;
        this.pendingFilePane.set(path, where);
        // 后端没这个文件会静默忽略 → 兜底清掉，别让以后手动开的也跑偏 ✓
        window.setTimeout(() => this.pendingFilePane.delete(path), 6000);
        this.options.onCommand('editor_restore', { path });
    }

    /** 恢复「上一次打开的会话 / 文件」（只做一次 ✓） */
    private _restorePiLast(): void {
        if (this.piEnabled === false || this.piRestored
                || !this.piLayoutSeen || !this.options.piRoot) return;
        if (!this.mounted) return;
        if (this.piTabs.size || this.open.size) {
            this.piRestored = true;          // 已经有标签了 → 别抢用户 ✓
            return;
        }
        // ★ 新版：按上次的**完整布局**还原（分屏 + 每个 pane 的标签 + 终端）✓
        const layout = this.piLayoutSaved;
        if (layout) {
            if (!this._piLayoutReady(layout)) return;   // 等会话列表 / pi 状态 ✓
            this.piRestored = true;
            this._restorePiLayout(layout);
            return;
        }
        this.piRestored = true;
        const session = this.piLastSession;
        const file = this.piLastFile;
        // 会话还在不在？列表没到就等 `pi_sessions`（`_restorePiLastLater` ✓）
        if (session) {
            if (!this.piRows.length) {
                this.piRestored = false;     // 等会话列表到了再来一次
                return;
            }
            if (this.piRows.some((row) => String(row.id) === session)) {
                this.openPiSession(session);
                return;
            }
        }
        if (file) this.options.onCommand('editor_restore', { path: file });
        else this.options.onCommand('editor_restore', {});
    }

    /** 程序退出前 flush 一次 PI 布局（PiPage 的 `beforeunload` 会调 ✓） */
    flushPiLayout(): void {
        this.savePiLayout();
    }

    /** 布局记忆：拖完 / 关掉 PI 页时调一次（写后端设置 ✓） */
    private savePiLayout(): void {
        if (!this.options.piRoot) return;
        // ★ 分屏 / 标签 / 终端也一起存（`pi_layout`）✓
        this.savePiPageState();
        if (this.piSideWidth >= 160) {
            this.options.onCommand('set_setting',
                                   { key: 'pi_side_width',
                                     value: this.piSideWidth });
        }
        const chat = this.piTabs.get(this.activePi)?.chat as unknown as {
            composerHeight?: () => number;
            composerRatioValue?: () => number;
        } | undefined;
        // ★ 用户 2026-11：存的是**比例**（输入框 / 整个对话区），下次打开还原 ✓
        const ratio = Number(chat?.composerRatioValue?.() || 0)
            || this.piInputRatio;
        if (ratio > 0.05 && ratio < 0.9) {
            this.piInputRatio = Math.round(ratio * 1000) / 1000;
            this.options.onCommand('set_setting',
                                   { key: 'pi_input_ratio',
                                     value: this.piInputRatio });
        }
        const height = Number(chat?.composerHeight?.() || 0);
        if (height >= 44) {
            this.piInputHeight = Math.min(
                this.piSettings.inputMaxHeight || 600, Math.round(height));
            this.options.onCommand('set_setting',
                                   { key: 'pi_input_height',
                                     value: this.piInputHeight });
        }
        const chatDraft = this.piTabs.get(this.activePi)?.chat as unknown as {
            flushDraft?: () => void;
        } | undefined;
        chatDraft?.flushDraft?.();
        if (this.activePi) {
            this.options.onCommand('set_setting',
                                   { key: 'pi_last_session',
                                     value: this.activePi });
        } else if (this.activePath) {
            this.options.onCommand('set_setting',
                                   { key: 'pi_last_file',
                                     value: this.activePath });
        }
    }

    /**
     * 草稿存盘（输入框没发出去的内容 + 附件）
     *
     * 用户 2026-11：「如果输入框有内容，也恢复上一次关闭时输入的内容，
     * 包括图表文件等」—— 所以附件（图片 / 文本 / 图表文件）也一起存 ✓
     */
    private savePiDraft(sessionId: string, draft: unknown): void {
        if (!this.options.piRoot || !sessionId) return;
        const text = String((draft as { text?: string })?.text || '');
        const files = (draft as { attachments?: unknown[] })?.attachments;
        const rows = Array.isArray(files) ? files : [];
        const store = { ...this.piDrafts };
        if (!text.trim() && !rows.length) {
            delete store[sessionId];             // 发完了 / 清空了 → 删掉 ✓
        } else {
            store[sessionId] = { text, attachments: rows, at: Date.now() };
        }
        // 只留最近 12 个会话的草稿（别把设置文件撑大 ✗）
        const keys = Object.keys(store);
        if (keys.length > 12) {
            keys.sort((a, b) => Number(
                (store[b] as { at?: number })?.at || 0)
                - Number((store[a] as { at?: number })?.at || 0));
            for (const key of keys.slice(12)) delete store[key];
        }
        this.piDrafts = store;
        sharedPiDrafts = store;
        this.options.onCommand('set_setting',
                               { key: 'pi_drafts', value: store });
    }

    /** 保存某个会话的输入历史（只留最新 N 条；后端落盘不回推 ✓） */
    private savePiHistory(sessionId: string, items: string[]): void {
        if (!sessionId) return;
        const clean = normalizeInputHistory(
            items, this.piSettings.historyLimit || 10);
        const current = this.piHistories[sessionId] || [];
        if (JSON.stringify(current) === JSON.stringify(clean)) return;
        const store = { ...this.piHistories };
        if (clean.length) store[sessionId] = clean;
        else delete store[sessionId];
        this.piHistories = store;
        sharedPiHistories = store;
        this.options.onCommand('set_setting',
                               { key: 'pi_input_history', value: store });
    }

    /** `/` 命令里的界面动作（模型 / 技能 / 新建 / 压缩）✓ */
    private _piLocalAction(action: string, sessionId: string = ''): void {
        if (action === 'models') {
            this._openPiModels();
        } else if (action === 'skills') {
            this._openPiSkills();
        } else if (action === 'new') {
            this.options.onCommand('pi_new_session', { cwd: this.root });
        } else if (action === 'compress') {
            // ★ 以前用 this.activePi（**当前激活页**）→ 多会话页签时会压错会话 ✗
            this.options.onCommand('pi_compress',
                                   { id: sessionId || this.activePi });
            this._writeStatus(t('正在压缩上下文…'));
        }
    }

    /** 外部入口（「＋ → PI 助手」）：直接展开左栏 PI 会话 ✓ */
    openPiSidebar(): void {
        if (this.piEnabled === false) return;
        this.show();
        if (!this.piOpen) this.togglePiPanel();
        else this.options.onCommand('pi_sessions', {});
    }

    /** 默认会话 id（后端指定的；找不到则退回第一个 / 带 default 标记的）✓ */
    private _resolvedPiDefaultId(): string {
        const rows = this.piRows || [];
        const ids = rows.map((row) => String(row.id || '')).filter(Boolean);
        if (this.piDefaultSession && ids.includes(this.piDefaultSession)) {
            return this.piDefaultSession;
        }
        const flagged = rows.find((row) => row.default === true);
        if (flagged && flagged.id) return String(flagged.id);
        return ids[0] || '';
    }

    /**
     * 外部入口：展开 PI 会话并**打开默认会话** ✓
     * （图表右侧栏「PI 助手打开」/「编辑器打开」用）
     */
    openPiDefaultSession(): void {
        if (this.piEnabled === false) return;
        this.show();
        if (!this.piOpen) this.togglePiPanel();
        const id = this._resolvedPiDefaultId();
        if (id) {
            this.piOpenDefaultPending = false;
            this.openPiSession(id);
            return;
        }
        this.piOpenDefaultPending = true;
        this.options.onCommand('pi_sessions', { ...this._piFlag() });
    }

    /** 外部入口：把一段文字发给当前 PI 会话（没有会话就新建并发送 ✓） */
    sendPiPrompt(text: string): void {
        if (this.piEnabled === false) return;
        const value = String(text || '').trim();
        if (!value) return;
        this.show();
        if (!this.piOpen) this.togglePiPanel();
        const activeId = String(this.activePi || '');
        const chat = this.piTabs.get(activeId)?.chat || this._activePiChat();
        if (chat) {
            chat.sendText(value);
            return;
        }
        this._sendFromWelcome(value);
    }

    /** 打开（或切换）一个 PI 会话标签 ✓ */
    openPiSession(id: string, pane?: number): void {
        if (this.piEnabled === false) return;
        const key = String(id || '');
        if (!key) return;
        let tab = this.piTabs.get(key);
        if (!tab) {
            const chat = createLazyPiChat(key, {
                settings: this.piSettings,
                onCommand: (cmd, payload) => this.options.onCommand(cmd, payload),
                onToast: (level, text, actions, detail, placement) =>
                    this.options.onToast?.(level, text, actions, detail,
                                           placement),
                context: () => this.contextForAi(),
                // ★ `/` 命令的界面动作 + 输入框高度记忆 ✓
                onLocal: (action, id) => this._piLocalAction(action, id),
                onComposerHeight: (px) => {
                    this.piInputHeight = Math.min(
                    this.piSettings.inputMaxHeight || 600, Math.max(0, px));
                    if (this.options.piRoot) {
                        this.options.onCommand('set_setting',
                                               { key: 'pi_input_height',
                                                 value: this.piInputHeight });
                    }
                },
                // ★ 比例变了（拖完分隔线）→ 立刻存（关掉 PI 助手也记得 ✓）
                onComposerRatio: (ratio) => {
                    this.piInputRatio = ratio > 0 ? ratio : 0;
                    if (this.options.piRoot) {
                        this.options.onCommand('set_setting',
                                               { key: 'pi_input_ratio',
                                                 value: this.piInputRatio });
                    }
                },
                composerHeight: this.piInputHeight,
                composerRatio: this.piInputRatio,
                // ★ 草稿（上次没发出去的文字 / 附件）——关掉 PI / 关程序也能恢复 ✓
                draft: (this.piDrafts[key] || undefined) as never,
                onDraft: (value) => this.savePiDraft(key, value),
                // ★ 每个会话的输入历史（↑↓ 翻历史，默认最新 10 条）✓
                history: this.piHistories[key] || [],
                onHistoryChange: (items) =>
                    this.savePiHistory(key, items),
                // ★ 会话节点 / 选中变化 → 左侧大纲跟着刷新 ✓
                onOutlineChange: () => this._refreshOutline(),
                // ★ 资源管理器文件拖入输入框 → 后端读取成附件 ✓
                onAttachPath: (path) => this.options.onCommand(
                    'pi_attach_file', { id: key, path }),
                // ★ 点击回答后的「文件已更改」路径 → 在编辑器打开文件 / 行 ✓
                // ★ 要求 5：点回答里的「文件已更改」→ 分屏并在另一个 pane 打开 ✓
                onOpenFile: (path, line) =>
                    this._openAt(path, line || 0, true),
                // ★ PI 独立页面才显示「跟随 PI 助手」按钮；默认关闭 ✓
                followAvailable: this.piOnly,
                followEnabled: this.piFollowSessions[key] === true,
                onFollowChange: (enabled) =>
                    this._setSessionFollow(key, !!enabled),
            });
            const known = this.piRows.find((row) => row.id === key);
            const title = String(known?.title || known?.name || 'PI');
            const button = document.createElement('button');
            button.className = 'desk-editor-tab desk-pi-tab';
            const label = document.createElement('span');
            label.textContent = title;
            const close = document.createElement('span');
            close.className = 'x';
            close.textContent = '×';
            close.addEventListener('click', (event) => {
                event.stopPropagation();
                this.closePiSession(key);
            });
            button.append(label, close);
            button.addEventListener('click', () => this._activatePi(key));
            const targetPane = this.pendingPane === 1 && this.splitOn ? 1 : 0;
            this.pendingPane = -1;
            this._setTabPane(this._tabKeyOfPi(key), targetPane);
            this._bindTabDrag(button, this._tabKeyOfPi(key));
            this._tabStrip(targetPane)?.appendChild(button);
            this._syncTabBar();
            this._revealTab(button);
            tab = { id: key, name: title, button, chat };
            this.piTabs.set(key, tab);
            this.options.onCommand('pi_history', { id: key });
        }
        this._activatePi(key, pane);
    }

    private _activatePi(id: string, pane?: number): void {
        const tab = this.piTabs.get(String(id || ''));
        if (!tab) return;
        if (this.checkpointDiffState) {
            this._closeCheckpointDiff(
                true, this.checkpointDiffState.kind === 'proposal');
        }
        // ★ 归属优先（要求 2）：会话标签属于哪个 pane 就在哪个 pane 打开 ✓
        const target = this._resolvePane(
            this._tabKeyOfPi(tab.id), pane ?? this._targetPane(tab.id));
        const host = this._paneHost(target);
        // 另一个 pane 已经显示这个会话 → 不重复挂（一个 chat 只有一个宿主 ✓）
        const other = target === 0 ? 1 : 0;
        if (this.paneSession[other] === tab.id) this.paneSession[other] = '';
        host.textContent = '';
        host.appendChild(tab.chat.element);
        tab.chat.scrollToBottom();
        this.activePi = tab.id;
        this._noteTab(`pi:${tab.id}`);
        this.activePath = '';
        this.activePane = target;
        this.paneSession[target] = tab.id;
        this.panePath[target] = '';
        this.panePreview[target] = '';
        this._syncActivePane();
        // ★ 切到会话 → 预览层必须收起（以前没调 → 预览盖着会话页面，
        //   用户 2026-12-25 截图：标签是会话、内容是预览 ✗）
        this._syncPreview();
        tab.chat.focus();
        this.piPanel?.setActive(tab.id);
        // ★ 记住上次打开的会话（下次进 PI 页自动恢复 ✓）
        if (this.options.piRoot) {
            this.piLastSession = tab.id;
            this.options.onCommand('set_setting',
                                   { key: 'pi_last_session', value: tab.id });
        }
        this.touchPiLayout();
        // ★ 用户 2026-11 要求：切到「对话」标签时，左侧资源管理器要**跟过去**
        //   （能定位到就展开上层目录 + 选中那一行；PI 面板开着时不抢 ✓）
        this._revealPiSession(tab.id);
        this._renderTabs();
        this._syncButtons();
        this._refreshOutline();
        this._writeStatus(t('PI 会话：{v1}', { v1: tab.name })
            + (this.root ? ` · ${piShortPath(this.root)}` : ''));
        // ★ 初始化页要让位（否则 welcome + 宿主并排 → 对话区宽度被挤成 0 ✗）
        this._syncWelcome();
    }

    /** 切到某个 PI 会话 → 左侧资源管理器定位到它的工作目录 ✓ */
    private _revealPiSession(id: string): void {
        if (this.piOpen) return;            // 左侧正显示 PI 列表，别抢
        const key = String(id || '');
        if (!key) return;
        const row = this.piRows.find((item) => String(item.id) === key);
        const session = this.piTabs.get(key)?.chat as unknown as
            { sessionDir?: () => string } | undefined;
        const dir = String(row?.cwd || session?.sessionDir?.() || this.root);
        if (!dir) return;
        this.activeDir = dir;
        this.revealInExplorer(dir);
    }

    closePiSession(id: string): void {
        if (this.piEnabled === false) return;
        const tab = this.piTabs.get(String(id || ''));
        if (!tab) return;
        tab.button.remove();
        // ★ 释放 window resize / ResizeObserver / 定时器 / DOM ✓
        (tab.chat as unknown as { destroy?: () => void }).destroy?.();
        this.piTabs.delete(String(id));
        this._forgetTab(`pi:${String(id)}`);
        this.tabPane.delete(this._tabKeyOfPi(String(id)));
        for (const pane of [0, 1]) {
            if (this.paneSession[pane] !== String(id)) continue;
            this.paneSession[pane] = '';
            // ★ 那个 pane 的宿主也要清空（分屏时可能是另一个 pane ✓）
            const host = this._paneHost(pane);
            if (host) {
                host.textContent = '';
                if (pane === 1) {
                    host.innerHTML = '<div class="desk-editor-empty">'
                        + t('把另一个标签拖到这里（或再打开一个文件）✓') + '</div>';
                }
            }
        }
        if (this.activePi === String(id)) {
            this.activePi = '';
            // ★ 回到**上一次打开的**标签（文件 / 会话都算）✓
            if (!this._activateMostRecent()) {
                this._paneHost(0).textContent = '';
                this._writeStatus(t('editor.welcome', {
            save: formatShortcutKeys('Ctrl+S'),
        }));
            }
        }
        this._renderTabs();
        this._syncWelcome();
        this.touchPiLayout();
    }

    /** 当前标签是 PI 会话吗（`_renderTabs` / 按钮状态用 ✓） */
    get piActive(): boolean {
        return !!this.activePi && this.piTabs.has(this.activePi);
    }

    /** 「测试连接」结果 → 模型对话框（`ai_ping` 补丁 ✓） */
    piPingResult(patch: Record<string, unknown>): void {
        if (this.piEnabled === false) return;
        this.piModels?.setPing(patch);
    }

    /** 后端 `pi_*` 补丁统一入口（任何异常都要暴露出来 ✓） */
    piOnPatch(patch: Record<string, unknown>): void {
        if (this.piEnabled === false) return;
        try {
            this._piOnPatch(patch);
        } catch (error) {
            this.options.onToast?.('error',
                t('PI 面板出错：{v1}', {
                    v1: String((error as Error)?.message || error),
                }));
        }
    }

    private _piOnPatch(patch: Record<string, unknown>): void {
        const kind = String(patch.type || '');
        if (kind === 'pi_proposal') {
            this._onPiProposal(patch);
            return;
        }
        if (kind === 'pi_proposal_closed') {
            this._onPiProposalClosed(patch);
            return;
        }
        if (kind === 'pi_usage') {
            const sid = String(patch.id || patch.session_id || '');
            if (sid) {
                this.piTabs.get(sid)?.chat.applyUsageSummary(patch);
            } else {
                const tabs = [...this.piTabs.values()];
                const target = tabs.find((tab) =>
                    tab.chat.sessionId === this.activePi) || tabs[0];
                target?.chat.applyUsageSummary(patch);
            }
            return;
        }
        if (kind === 'pi_undo') {
            const sid = String(patch.session_id || '');
            if (sid) {
                this.piTabs.get(sid)?.chat.applyUndo(patch);
            } else {
                for (const tab of this.piTabs.values()) {
                    tab.chat.applyUndo(patch);
                }
            }
            const count = Number(patch.undone || 0) || 0;
            if (count > 0) {
                this.options.onToast?.('success',
                    String(patch.action || '') === 'redo'
                        ? t('已重做 {v1} 个文件修改', { v1: count })
                        : t('已撤销 {v1} 个文件修改', { v1: count }));
            }
            return;
        }
        if (kind === 'pi_event'
                && String(patch.event || '') === 'follow') {
            this._onPiFollowEvent(patch);
            return;
        }
        if (kind === 'pi_sessions') {
            this.piRows = (patch.items || []) as PiSessionRow[];
            this.piDefaultSession = String(patch.defaultSession || '');
            this.piOffline = false;
            this._ensurePiPanel();
            this.piPanel?.setPiDir(String(patch.piDir || ''));
            if (patch.default) {
                this.piPanel?.setDefaultDir(String(patch.default));
            }
            if (Array.isArray(patch.recent)) {
                this.piPanel?.setRecent(patch.recent as string[]);
            }
            // ★ 面板的「当前目录」= 编辑器自己的根（this.root，来自 explorer
            //   补丁）。以前用后端 payload 的 dir：只要 PI 独立界面切过一次
            //   目录，`pi_root` 就变旧 → 资源管理器这边永远按旧目录过滤 ✗
            this.piPanel?.setProject(this.root || String(patch.dir || ''));
            this.piPanel?.setSessions(this.piRows);
            for (const row of this.piRows) {
                const tab = this.piTabs.get(String(row.id));
                if (!tab) continue;
                const name = String(row.title || row.name || 'PI');
                tab.name = name;
                const label = tab.button.firstElementChild as HTMLElement | null;
                if (label) label.textContent = name;
            }
            this.piPanel?.setActive(this.activePi);
            // ★ 侧栏「PI 助手打开 / 编辑器打开」：等默认会话列表到了再开 ✓
            if (this.piOpenDefaultPending) {
                this.piOpenDefaultPending = false;
                const want = this._resolvedPiDefaultId();
                if (want) this.openPiSession(want);
            }
            // ★ 会话列表到了 → 继续做「恢复上一次会话」✓
            this._restorePiLast();
            // ★ 初始化页下方显示「最近会话」（点一下直接进 ✓）
            this.welcome?.setRecent(this.piRows as never[]);
            this._renderTabs();
            if (this.piOffline) {
                this._writeStatus(t('PI：后端没有响应（确认用 python -m minibt ')
                    + t('desk 启动 / 仓库版 ≥ 1.3.7）'));
            } else if (this.piStatusPatch) {
                this._writeStatus(`PI · minibt ${String(
                    this.piStatusPatch.version || '?')}`
                    + (this.root ? ` · ${piShortPath(this.root)}` : ''));
            }
            return;
        }
        if (kind === 'pi_paste') {
            // ★ 输入框右键粘贴：后端读剪贴板 → 插到光标处（用户 2026-11-08 ✓）
            this.piTabs.get(String(patch.id || ''))?.chat.applyPaste(
                String(patch.text || ''), patch.ok !== false);
            return;
        }
        if (kind === 'clipboard_state') {
            // ★ PI 右键菜单：剪贴板里有没有内容 → 决定「粘贴」能不能点 ✓
            //   对话页实例可能在多个分屏里，按 `session_id` 找不到就广播给所有
            const sid = String(patch.session_id || '');
            const target = sid ? [this.piTabs.get(sid)] : [...this.piTabs.values()];
            let hit = false;
            for (const tab of target) {
                if (!tab?.chat?.applyClipboardState) continue;
                tab.chat.applyClipboardState(patch);
                hit = true;
            }
            if (!hit) {
                for (const tab of this.piTabs.values()) {
                    tab.chat?.applyClipboardState?.(patch);
                }
            }
            return;
        }
        if (kind === 'pi_status') {
            this.piStatusPatch = patch;
            this.piInstalled = patch.installed !== false;
            // ★ 用户 2026-11-08：`pi v1.3.7` 用的是 minibt 版本号 ✗ →
            //   pi 版本单独用 `piVersion`（`pi --version`，现在是 1.5.1 ✓）
            this.welcome?.setVersions(String(patch.version || ''),
                                      String(patch.piVersion || ''));
            this._syncPiButton();
            if (patch.ok === false && this.piModels) {
                this.piModels.setOffline(String(patch.error || ''));
            }
            // ★ pi 状态到了 → 布局里只有文件的话现在就能恢复 ✓
            this._restorePiLast();
            return;
        }
        if (kind === 'pi_models') {
            this.piModelsPatch = patch;
            this.piOffline = false;
            this.piModels?.setData(patch);
            for (const tab of this.piTabs.values()) {
                tab.chat.setModels(patch as never);
            }
            // ★ 用户 2026-11-08：初始化页左下角一直显示「未选择模型」——
            //   配置其实早就选好了，只是这里没把 active.model 传给初始化页 ✗
            const active = (patch.active || {}) as { model?: string };
            this.welcome?.setModel(String(active.model || ''));
            return;
        }
        if (kind === 'pi_skills') {
            this.piSkillsPatch = patch;
            this.piSkills?.setSkills(patch);
            return;
        }
        if (kind === 'pi_skills_search') {
            this.piSkills?.setSearch(patch);
            return;
        }
        if (kind === 'ai_files') {
            for (const tab of this.piTabs.values()) {
                tab.chat.setFiles((patch.items || []) as never);
            }
            return;
        }
        if (kind === 'pi_session' || kind === 'pi_history') {
            const session = (patch.session || {}) as Record<string, unknown>;
            const id = String(session.id || '');
            if (!id) return;
            this.openPiSession(id);
            this.piTabs.get(id)?.chat.bind(session);
            this._syncWelcome();
            // ★ 初始化页发起的对话：后端 `pi_send{id:''}` **同一条命令里**就
            //   建好会话并开始跑模型了（`_on_pi_send`: create_session → start_run）
            //   → 这里**绝对不能再 sendText**！以前又发了一遍，第二遍落在
            //   「本轮还在跑」分支 → `append_user()` 把同一句话塞进当前任务，
            //   模型看到两遍同样的问题（用户 2026-12-19：新会话发一句，对话里
            //   3 条一样的用户消息 + 之后没输出、按钮卡在停止 ✗）
            if (this.pendingPiSend) {
                this.pendingPiSend = '';
                this._writeStatus(t('已发送（正在等模型回复）'));
            }
            // ★ 「发给 AI → 新建会话」：拿到新会话就把代码放进输入框 ✓
            if (this.pendingAi) {
                const text = this.pendingAi;
                this.pendingAi = '';
                this.piTabs.get(id)?.chat.appendToInput(text);
                this._writeStatus(t('已放进 PI 输入框（直接回车发送）'));
            }
            const tab = this.piTabs.get(id);
            if (tab) {
                tab.name = String(session.title || session.name || 'PI');
                const label = tab.button.firstElementChild as HTMLElement | null;
                if (label) label.textContent = tab.name;
            }
            this.options.onCommand('pi_models', {});
            this._renderTabs();
            return;
        }
        if (kind === 'pi_attach_uploaded') {
            // ★ 大图分片上传的回执（后端给 upload_id ✓）
            const id = String(patch.id || '');
            this.piTabs.get(id)?.chat.onAttachUploaded(patch);
            return;
        }
        if (kind === 'pi_attach_result') {
            const id = String(patch.id || '');
            if (patch.ok === false) {
                this.options.onToast?.('warning',
                    String(patch.error || t('添加附件失败')));
                return;
            }
            const item = patch.attachment as PiAttachment | undefined;
            if (item) this.piTabs.get(id)?.chat.addAttachment(item);
            return;
        }
        if (kind === 'pi_deleted') {
            this.closePiSession(String(patch.id || ''));
            return;
        }
        if (kind === 'pi_options') {
            // ★ 只更新 chip（不 rebind → 正在流式输出也不会被打断 ✓）
            const tab = this.piTabs.get(String(patch.id || ''));
            (tab?.chat as unknown as {
                applyOptions?: (options: Record<string, unknown>) => void;
            })?.applyOptions?.(
                (patch.options || {}) as Record<string, unknown>);
            return;
        }
        if (kind === 'pi_event') {
            const id = String(patch.id || '');
            const tab = this.piTabs.get(id);
            if (tab) tab.chat.event(patch);
            return;
        }
    }

    /** 给 PI 的 `@文件` 用：当前文件路径 + 选中代码 / 全文 ✓ */
    contextForAi(): { path?: string; code?: string } {
        const tab = this.open.get(this.activePath);
        if (!tab) return {};
        const selection = this._currentSelection();
        return {
            path: tab.path,
            code: (selection.code || tab.text || '').slice(0, 6000),
        };
    }

    // ------------------------------------------------- 发给 AI（v1.3.7-23）
    /**
     * 工具栏 / 右键 / 资源管理器 的「发给 AI」都走这里：
     * 把**选中代码 / 整个文件 / 文件地址**插进指定 PI 会话的输入框
     * （用户 2026-11-08：要能选发到哪个对话页面 ✓）
     */
    private _aiSendMenu(kind: 'selection' | 'file' | 'path', path: string,
                        code = ''): MenuItem[] {
        if (this.piEnabled === false) return [];
        const targets = this._aiTargets();
        const items: MenuItem[] = [];
        for (const item of targets) {
            items.push({
                label: item.title,
                run: () => this._pushToAi(item.id, kind, path, code),
            });
        }
        if (items.length) items.push({ label: '', separator: true });
        items.push({
            label: t('＋ 新建会话'),
            run: () => this._pushToAi('', kind, path, code),
        });
        return items;
    }

    /** 可选的会话：已打开的在前面，其余（最近）按列表补足 ✓ */
    private _aiTargets(): Array<{ id: string; title: string }> {
        const rows: Array<{ id: string; title: string }> = [];
        const seen = new Set<string>();
        for (const id of this.piTabs.keys()) {
            seen.add(id);
            const row = this.piRows.find((item) => item.id === id);
            const title = row && (row.title || row.name);
            rows.push({ id, title: String(title || t('对话')) });
        }
        for (const row of this.piRows) {
            if (rows.length >= 12) break;
            if (seen.has(row.id)) continue;
            seen.add(row.id);
            rows.push({ id: String(row.id),
                        title: String(row.title || row.name || row.id) });
        }
        return rows;
    }

    /** 拼插入文本：`@路径` / 代码块（带语言、超长截断 ✓） */
    private _aiInsertText(kind: 'selection' | 'file' | 'path', path: string,
                          code = ''): string {
        const file = String(path || '');
        if (kind === 'path') return `@${file}`;
        const name = file.split(/[\\/]/).pop() || 'file';
        const lang = /\.py$/i.test(name) ? 'python'
            : (/\.(ts|js)$/i.test(name) ? 'ts'
                : (/\.(md|markdown)$/i.test(name) ? 'markdown' : ''));
        let body = String(code || '').split('\r\n').join('\n');
        body = body.replace(new RegExp('\n+$'), '');   // 结尾别多空一行 ✓
        const limit = 20000;
        let note = '';
        if (body.length > limit) {
            body = body.slice(0, limit);
            note = '\n' + t('……（已截断，原文件更长）');
        }
        const head = kind === 'selection'
            ? t('选中的代码 · {v1}', { v1: file })
            : t('文件 · {v1}', { v1: file });
        return `${head}\n\`\`\`${lang}\n${body}${note}\n\`\`\``;
    }

    /** 真正插入（`target=''` → 先新建会话，等 `pi_session` 回来再插 ✓） */
    private _pushToAi(target: string, kind: 'selection' | 'file' | 'path',
                      path: string, code = ''): void {
        if (this.piEnabled === false) return;
        if (kind === 'file' && !String(code || '').trim()) {
            // 这个文件还没打开 → 让后端读回来，`setFile` 里接着发 ✓
            this.pendingAiRead = { target, path };
            this.options.onCommand('editor_open', { path });
            this._writeStatus(t('正在读取文件…读完就放进 PI 输入框'));
            return;
        }
        const text = this._aiInsertText(kind, path, code);
        if (!target) {
            this.pendingAi = text;
            this.options.onCommand('pi_new_session', { cwd: this.root });
            this._writeStatus(t('已新建 PI 会话：代码放进输入框（点标签查看）'));
            return;
        }
        this.openPiSession(target);
        const tab = this.piTabs.get(target);
        if (!tab) {
            this.pendingAi = text;
            this.options.onCommand('pi_new_session', { cwd: this.root });
            return;
        }
        tab.chat.appendToInput(text);
        this._writeStatus(t('已放进 PI 输入框（直接回车发送）'));
    }

    /** 当前编辑器里选中的代码（没选中就返回空 ✓） */
    private _currentSelection(): { path: string; code: string } {
        const tab = this.open.get(this.activePath);
        if (!tab) return { path: '', code: '' };
        const handle = tab.editor.handle as unknown as {
            getSelectionRange?: () => { from: number; to: number; text: string };
        } | null;
        return {
            path: tab.path,
            code: handle?.getSelectionRange?.().text || '',
        };
    }

    /** 「发给 AI」可用的源文件：前台不是文件（比如 PI 页签）时退回上一个 ✓ */
    private _aiSourceTab(): { path: string; text: string } | null {
        const active = this.open.get(this.activePath);
        if (active) return active;
        let fallback: { path: string; text: string } | null = null;
        for (const tab of this.open.values()) fallback = tab;
        return fallback;
    }

    /** 「发给 AI」按钮 → 先选发什么，再选发到哪个会话 ✓ */
    private _sendToAiMenu(x: number, y: number): void {
        if (this.piEnabled === false) return;
        const tab = this._aiSourceTab();
        if (!tab) {
            this._writeStatus(t('发给 AI：先打开一个文件'));
            this.options.onToast?.('info', t('先打开一个文件再发给 AI'));
            return;
        }
        const selection = this._currentSelection();
        const items: MenuItem[] = [
            {
                label: selection.code ? t('选中代码') : t('选中代码（当前没选中）'),
                disabled: !selection.code,
                submenu: this._aiSendMenu('selection', selection.path,
                                          selection.code),
            },
            {
                label: t('editor.menu.wholeFile'),
                submenu: this._aiSendMenu('file', tab.path, tab.text),
            },
            {
                label: t('editor.menu.filePath'),
                submenu: this._aiSendMenu('path', tab.path),
            },
        ];
        showMenuBelow(this._anchor(x, y), items);
    }

    /** 工具栏「调试」：把当前文件 + 断点交给后端起子进程 ✓ */
    private _startDebug(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) {
            this._writeStatus(t('editor.debug.needPy'));
            return;
        }
        if (!/\.py$/i.test(tab.path)) {
            this._writeStatus(t('editor.debug.pyOnly'));
            return;
        }
        this._openDock();
        this.debugState = null;
        this.debugOutput = [];
        const key = this._breakpointKey(tab.path);
        const lines = this.breakpoints.get(key) || [];
        const payload: Record<string, unknown> = {
            path: tab.path, text: tab.text,
        };
        if (lines.length) payload.lines = lines;
        this.options.onCommand('debug_start', payload);
        this._writeStatus(lines.length
            ? t('editor.debug.startedWithBp', { n: lines.length })
            : t('editor.debug.startedNoBp'));
    }

    /** 字号（跟 desk 缩放 / 设置联动 ✓） */
    setFontSize(px: number): void {
        this.fontPx = Math.max(9, Math.min(28, Number(px) || 12.5));
        for (const tab of this.open.values()) {
            (tab.editor.handle as unknown as {
                setFontSize?: (value: number) => void;
            } | null)?.setFontSize?.(this.fontPx);
        }
    }

    // ---- 后端补丁（调试 / 终端 / REPL）----
    setDebugState(state: Record<string, unknown>): void {
        const incoming = String((state || {}).output || '');
        if (incoming) {
            this.debugOutput.push(incoming);
            if (this.debugOutput.length > 500) {
                this.debugOutput = this.debugOutput.slice(-500);
            }
        }
        this.debugState = state || null;
        if (this.dock && this.dock.style.display !== 'none') this._renderDock();
        const line = Number((state || {}).line);
        const path = String((state || {}).path || '');
        if (path && Number.isFinite(line) && line >= 0) {
            if (!this.open.has(path)) {
                this.options.onCommand('editor_open', { path });
            }
            const target = path;
            window.setTimeout(() => {
                if (this.open.has(target)) {
                    this._activate(target);
                }
                (this.open.get(target)?.editor.handle as unknown as {
                    jumpToLine?: (value: number) => void;
                } | null)?.jumpToLine?.(line);
            }, 150);
        }
    }

    /**
     * 后端推来的**真实 cwd**（`terminal_cwd` 补丁）→ 输入框前面的目录跟着变 ✓
     *
     * 用户 2026-11：`cd ..` 之后还显示 `tradingview>` —— 本地猜 `cd` 不靠谱，
     * 所以让后端直接读 shell 打的提示符，这里只负责显示 ✓
     */
    setTerminalCwd(cwd: string): void {
        const path = String(cwd || '').trim();
        if (!path) return;
        this.terminalLive = true;
        if (path === this.terminalCwd) return;
        this.terminalCwd = path;
        this._syncTerminalPrompt();
    }

    /** 终端流式输出（后端 `terminal_output` 补丁 —— 管道模式 / 提示 ✓） */
    setTerminalOutput(text: string): void {
        const value = String(text ?? '');
        if (!value) return;
        if (this.xtermView && this.terminalPty) {
            this.xtermView.write(value.replace(/\r?\n/g, '\r\n'));
            return;
        }
        this._appendTerminal(value);
    }

    /**
     * 后端 `terminal_mode`：这个终端是**真 PTY** 还是兼容（管道）模式 ✓
     *
     * 真 PTY → 起 xterm.js、把老的「输出框 + 行输入」收起来（用户 2026-12-17
     * 要求：PTY 模式下老的行输入 UI 直接隐藏 ✓）
     */
    setTerminalMode(patch: Record<string, unknown>): void {
        const pty = patch?.pty === true;
        this.terminalPty = pty;
        if (pty) {
            this.ensureXterm();
            this._applyTerminalLayout();
            return;
        }
        // 退回老 UI
        this.xtermView?.dispose();
        this.xtermView = null;
        this._applyTerminalLayout();
    }

    /** 后端 `terminal_data`：**base64 的原始字节**（真终端输出 ✓） */
    setTerminalData(b64: string): void {
        const raw = String(b64 || '');
        if (!raw) return;
        if (this.xtermView && this.terminalPty) {
            this.xtermView.writeBase64(raw);
            return;
        }
        // xterm 还没就绪 / 加载失败 → 解成文字喂给老输出框 ✓
        try {
            const binary = atob(raw);
            const bytes = new Uint8Array(binary.length);
            for (let index = 0; index < binary.length; index += 1) {
                bytes[index] = binary.charCodeAt(index);
            }
            const text = new TextDecoder('utf-8').decode(bytes);
            for (const line of text.split(/\r?\n/)) {
                if (line.trim()) this._appendTerminal(line);
            }
        } catch { /* ignore */ }
    }

    /** 后端 `terminal_paste`：系统剪贴板内容 → 写进终端 ✓ */
    setTerminalPaste(text: string): void {
        const value = String(text ?? '');
        if (!value) return;
        if (this.xtermView && this.terminalPty) {
            this.xtermView.paste(value);
            return;
        }
        if (this.terminalInput) {
            this.terminalInput.value += value;
            this.terminalInput.focus();
        }
    }

    /** REPL 输出 ✓ */
    setReplResult(output: string, error = ''): void {
        if (output) this._appendRepl(output, error ? 'err' : 'out');
    }

    /** 外部入口：打开文件并跳到行（图表右侧栏只读预览 → 编辑器 / PI 助手）✓ */
    openFileAt(path: string, line = 0, split = false): void {
        const target = String(path || '');
        if (!target) return;
        this.show();
        this._openAt(target, Math.max(0, Number(line) || 0), split);
    }

    /** 打开另一个文件并跳到某一行（F12 / 符号搜索 / Ctrl+点击 ✓） */
    /**
     * 打开一个文件并跳行 ✓
     *
     * @param split `true` → **分屏**打开（用户 2026-12-18 要求 5）：
     *   没分屏就先开左右分屏，没分屏时开在右边；已经分屏了 → 开在**另一个**
     *   pane（相对于当前激活的那个）✓
     */
    private _openAt(path: string, line: number, split = false): void {
        const target = String(path || '');
        if (!target) return;
        const targetPane = split ? this._ensureSplitForOpen() : undefined;
        if (targetPane !== undefined) this.pendingPane = targetPane;
        if (!this.open.has(target)) {
            this.options.onCommand('editor_open', { path: target });
        }
        window.setTimeout(() => {
            this._activate(target, targetPane);
            this.pendingPane = -1;
            window.setTimeout(() => {
                (this.open.get(target)?.editor.handle as unknown as {
                    jumpToLine?: (value: number) => void;
                } | null)?.jumpToLine?.(line);
            }, 250);
        }, this.open.has(target) ? 0 : 900);
    }

    /** 状态栏：行 / 列 ✓ */
    private _setCursor(line: number, column: number): void {
        this.cursorLine = Math.max(1, Number(line) || 1);
        this.cursorColumn = Math.max(1, Number(column) || 1);
        const node = this.element.querySelector('[data-cursor]') as HTMLElement
            | null;
        if (!node) return;
        node.textContent = t('行 {v1}，列 {v2}', { v1: line, v2: column });
    }

    /** 设置 → 编辑器：切换键位方案（所有已打开编辑器立刻生效 ✓） */
    setKeymapPreset(preset: string): void {
        this.keymapPreset = normalizeKeymapPreset(preset);
        for (const tab of this.open.values()) {
            (tab.editor.options as { keymap?: KeymapPreset }).keymap
                = this.keymapPreset;
            (tab.editor.handle as unknown as {
                setKeymapPreset?: (value: KeymapPreset) => void;
            } | null)?.setKeymapPreset?.(this.keymapPreset);
        }
    }

    /** 设置 → 编辑器：外观 / 行为选项（所有已打开编辑器立刻生效 ✓） */
    setEditorOptions(options: {
        wordWrap?: boolean; lineNumbers?: boolean; highlightLine?: boolean;
        autoCloseBrackets?: boolean; tabSize?: number; minimap?: boolean;
    }): void {
        this.editorOptions = { ...this.editorOptions, ...(options || {}) };
        for (const tab of this.open.values()) {
            Object.assign(tab.editor.options as unknown as Record<string, unknown>,
                this.editorOptions);
            (tab.editor.handle as unknown as {
                setEditorOptions?: (value: Record<string, unknown>) => void;
            } | null)?.setEditorOptions?.(this.editorOptions);
        }
    }

    /** 状态栏「问题 N」徽标 ✓ */
    private _setProblemCount(count: number): void {
        this.problemCount = Math.max(0, Number(count) || 0);
        if (!this.problemsButton) return;
        this.problemsButton.textContent = this.problemCount
            ? t('editor.toolbar.problems.n', { n: this.problemCount })
            : t('editor.toolbar.problems');
        this.problemsButton.classList.toggle('on', this.problemCount > 0);
        const problemsShortcut = formatShortcutKeys('Ctrl+Shift+M');
        this.problemsButton.title = this.problemCount
            ? t('发现 {v1} 个问题（{v2}）：点击查看并跳转', {
                v1: this.problemCount, v2: problemsShortcut,
            })
            : t('问题列表（{v1}）：当前文件没有诊断问题', {
                v1: problemsShortcut,
            });
    }

    /** 公开入口（命令面板 Ctrl+Shift+M ✓） */
    showProblems(): void {
        this._showProblems();
    }

    /** 快速修复（Ctrl+. / 菜单 / 命令面板 ✓） */
    quickFix(): void {
        const tab = this.open.get(this.activePath);
        const handle = tab?.editor.handle as unknown as {
            quickFix?: () => Promise<boolean>;
        } | null;
        if (!handle?.quickFix) {
            this._writeStatus(t('快速修复：编辑器还没准备好'));
            return;
        }
        void handle.quickFix().then((ok) => {
            if (ok) this._writeStatus(t('快速修复菜单已打开'));
        });
    }

    /** 问题列表：列出当前文件诊断，点击跳到对应行 ✓ */
    private _showProblems(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) {
            this._writeStatus(t('editor.status.problemsNoFile'));
            return;
        }
        const handle = tab.editor.handle as unknown as {
            getDiagnostics?: () => Array<{
                line: number; column: number; severity: string;
                message: string;
            }>;
        } | null;
        const allRows = handle?.getDiagnostics?.() || [];
        if (!allRows.length) {
            this._writeStatus(t('editor.status.noProblems'));
            this._toastTop('info', t('editor.status.noProblems'));
            return;
        }
        const rows = this.problemFilter === 'all' ? allRows
            : allRows.filter((row) => this.problemFilter === 'warning'
                ? row.severity === 'warning' : row.severity !== 'warning');
        const filterItem = (
            key: 'all' | 'error' | 'warning', label: string): MenuItem => ({
            label: (this.problemFilter === key ? '✓ ' : '   ') + label,
            run: () => {
                this.problemFilter = key;
                window.setTimeout(() => this._showProblems(), 0);
            },
        });
        const items: MenuItem[] = [{
            label: t('editor.menu.quickFix', {
                key: formatShortcutKeys('Ctrl+.'),
            }),
            run: () => this.quickFix(),
        }, { label: '', separator: true },
        filterItem('all', t('editor.problems.filterAll')),
        filterItem('error', t('editor.problems.filterError')),
        filterItem('warning', t('editor.problems.filterWarning')),
        { label: '', separator: true },
        ...rows.slice(0, 80).map((row) => ({
            label: t('第 {v1} 行:{v2} · ', {
                v1: row.line + 1, v2: row.column + 1,
            }) + t(row.severity === 'warning' ? '警告' : '错误')
                + ` · ${String(row.message || '')
                    .split(String.fromCharCode(10))[0]}`,
            run: () => {
                (tab.editor.handle as unknown as {
                    jumpToLine?: (line: number) => void;
                } | null)?.jumpToLine?.(row.line);
            },
        }))];
        const anchor = this.problemsButton
            || this.element;
        if (anchor instanceof HTMLElement && anchor !== this.element) {
            showMenuBelow(anchor, items);
        } else {
            const box = this.element.getBoundingClientRect();
            showMenuBelow(this._anchor(box.left + 80, box.top + 60), items);
        }
        if (!rows.length) {
            this._writeStatus(t('editor.problems.noneMatching'));
        } else {
            this._writeStatus(t('editor.status.problemsFound',
                { n: rows.length }));
        }
    }

    /** 「在 VS Code 中打开」公开入口（命令面板 / 工具栏 / 右键共用 ✓） */
    openInExternal(): void {
        this._openExternal();
    }

    private _openExternal(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) {
            this._toastTop('warning', t('editor.status.noFile'));
            return;
        }
        if (tab.temp) {
            this._toastTop('warning', t('editor.status.externalTemp'));
            return;
        }
        this.options.onCommand('editor_open_external', {
            path: tab.path,
            line: this.cursorLine,
            column: this.cursorColumn,
        });
        this._writeStatus(t('editor.status.externalOpening', {
            name: tab.name, line: this.cursorLine,
        }));
    }

    /** 后端 `editor_external` 补丁：提示打开结果 ✓ */
    setExternalResult(patch: Record<string, unknown>): void {
        const ok = patch?.ok === true;
        const message = String(patch?.message || patch?.error || '');
        if (message) this._writeStatus(message);
        this._toastTop(ok ? 'success' : 'warning',
            message || (ok
            ? t('editor.status.externalOpened')
            : t('editor.status.externalFailed')));
    }

    /** 是否 Markdown 文件（决定「预览」按钮显不显示 ✓） */
    private _isMarkdown(path: string): boolean {
        return /\.(md|markdown)$/i.test(String(path || ''));
    }

    /**
     * 预览标签页显隐 / 内容同步（只有 .md 用 ✓ 2026-12-25）
     *
     * ★ 预览是**标签页**：显示时把那一格的编辑器 host 藏起来、预览铺满 ✓
     * ★ 用户 2026-12-25：**每条 md 一个预览页**（可同时开多个，分屏各显示一个）✓
     * ★ 每次切换标签都要调这里 —— 只清 `panePreview` 不调它 → 预览层还盖着 ✗
     */
    private _syncPreview(): void {
        // ① 哪几格在显示预览（`panePreview[pane]` = 那个 md 的 path ✓）
        const showing: Array<{ pane: number; path: string;
                               preview: PreviewTab; tab: OpenTab }> = [];
        for (const pane of [0, 1]) {
            if (pane === 1 && !this.splitOn) {
                this.panePreview[1] = '';
                continue;
            }
            const path = String(this.panePreview[pane] || '');
            if (!path) continue;
            const preview = this.previewTabs.get(path);
            const tab = this.open.get(path);
            if (!preview || !tab || !this._isMarkdown(path)) {
                this.panePreview[pane] = '';
                continue;
            }
            showing.push({ pane, path, preview, tab });
        }
        // ② 工具栏「预览」按钮：只对 md 显示，可点 = 打开 / 切到它的预览 ✓
        const activeTab = this.open.get(this.activePath);
        const activeMd = !!activeTab && this._isMarkdown(activeTab.path);
        if (this.previewButton) {
            this.previewButton.style.display = activeMd ? '' : 'none';
            this.previewButton.disabled = !activeMd;
            const onThis = activeMd
                && showing.some((item) => item.path === activeTab?.path);
            this.previewButton.classList.toggle('on', onThis);
            this.previewButton.title = onThis
                ? t('editor.preview.onTab')
                : t('editor.preview.openTab');
        }
        // ③ 显示预览的那一格：编辑器 host 藏起来（另一格照常显示 ✓）
        for (const pane of [0, 1]) {
            const host = this._paneHost(pane);
            if (!host) continue;
            host.style.display = showing.some((item) => item.pane === pane)
                ? 'none' : '';
        }
        // ④ 每个预览页：在显示 → 挂进那一格并刷新；不在 → 收起 ✓
        for (const [path, preview] of this.previewTabs) {
            const at = showing.find((item) => item.path === path);
            if (!at) {
                preview.view.style.display = 'none';
                continue;
            }
            const host = this._paneHost(at.pane);
            const holder = (host?.parentNode || null) as HTMLElement | null;
            if (holder && preview.view.parentNode !== holder) {
                holder.appendChild(preview.view);
            }
            preview.view.style.display = '';
            const source = at.tab.editor.value;
            if (preview.html !== source) {
                preview.view.innerHTML = renderMarkdown(source);
                preview.html = source;
            }
        }
    }

    /** 当前激活 pane 里的 PI 会话（有则返回聊天实例）✓ */
    private _activePiChat(): PiChat | null {
        const id = String(this.paneSession[this.activePane] || '');
        if (!id) return null;
        return this.piTabs.get(id)?.chat || null;
    }

    /** 大纲 / 资源管理器高度比例应用（拖动后保存 ✓） */
    private applyOutlineRatio(): void {
        if (!this.side || !this.outline || this.piOpen) return;
        const total = this.side.clientHeight;
        if (total < 160) return;
        const headH = (this.sideHead.offsetHeight || 0)
            + (this.outlineHead.offsetHeight || 0) + 5;
        const minOutline = 70;
        const maxOutline = Math.max(minOutline, total - headH - 80);
        const target = Math.max(minOutline,
            Math.min(maxOutline, Math.round(total * this.outlineRatio)));
        this.outline.style.flex = `0 0 ${target}px`;
        this.outline.style.height = `${target}px`;
    }

    /** 资源管理器 / 大纲之间的分隔条拖动 ✓ */
    private _startOutlineResize(event: PointerEvent): void {
        if (event.button !== 0) return;
        event.preventDefault();
        const startY = event.clientY;
        const startH = this.outline.getBoundingClientRect().height
            || Math.max(70, Math.round((this.side?.clientHeight || 300)
                                       * this.outlineRatio));
        let lastH = startH;
        const totalH = () => this.side?.clientHeight || 0;
        const headH = () => (this.sideHead.offsetHeight || 0)
            + (this.outlineHead.offsetHeight || 0) + 5;
        const onMove = (ev: PointerEvent) => {
            const total = totalH();
            if (!total) return;
            const maxH = Math.max(70, total - headH() - 80);
            lastH = Math.max(70, Math.min(maxH,
                Math.round(startH + (startY - ev.clientY))));
            this.outline.style.flex = `0 0 ${lastH}px`;
            this.outline.style.height = `${lastH}px`;
        };
        const onUp = () => {
            document.removeEventListener('pointermove', onMove);
            document.removeEventListener('pointerup', onUp);
            document.removeEventListener('pointercancel', onUp);
            document.body.classList.remove('desk-resizing-v');
            const total = totalH();
            if (total > 0) {
                this.outlineRatio = Math.max(0.15,
                    Math.min(0.8, Math.round((lastH / total) * 1000) / 1000));
                try {
                    window.localStorage.setItem('desk.editor.outlineRatio',
                                                String(this.outlineRatio));
                } catch { /* ignore */ }
            }
        };
        document.addEventListener('pointermove', onMove);
        document.addEventListener('pointerup', onUp);
        document.addEventListener('pointercancel', onUp);
        document.body.classList.add('desk-resizing-v');
    }

    /** 刷新左侧「大纲」：当前是 PI 会话 → 会话问题节点；否则 Jedi 符号 ✓ */
    private _setOutlineHtml(html: string): void {
        if (!this.outline || this.outlineHtml === html) return;
        this.outlineHtml = html;
        this.outline.innerHTML = html;
    }

    private _refreshOutline(): void {
        if (!this.outline) return;
        // 大纲被折叠 / PI 面板占着左栏时不用重建隐藏 DOM（切回来会再刷 ✓）
        if (this.outline.style.display === 'none') return;
        const chat = this._activePiChat();
        if (chat) {
            const snap = chat.outlineSnapshot();
            if (!snap.items.length) {
                this._setOutlineHtml('<div class="desk-editor-outline-empty">'
                    + `${t('editor.outline.sessionEmpty')}</div>`);
                return;
            }
            this._setOutlineHtml(snap.items.map((item, index) =>
                `<button class="desk-editor-outline-item desk-editor-outline-chat`
                + `${item.active ? ' on' : ''}" data-outline-index="${index}"`
                + ` data-outline-role="${esc(item.role)}"`
                + ` title="${esc(item.preview)}">`
                + `<i>${item.role === 'user' ? 'Q' : 'A'}</i>`
                + `${esc(item.label)}</button>`).join(''));
            return;
        }
        const tab = this.open.get(this.activePath);
        if (!tab) {
            this._setOutlineHtml('');
            return;
        }
        const handle = tab.editor.handle as unknown as {
            outline?: () => Promise<Array<{ name: string; kind: number;
                                            line: number; depth: number }>>;
        } | null;
        if (!handle?.outline) {
            this._setOutlineHtml('');
            return;
        }
        handle.outline().then((items) => {
            // 异步回来时可能已经切到 PI 会话了 → 别覆盖会话大纲 ✓
            if (this._activePiChat()) return;
            if (!items || !items.length) {
                this._setOutlineHtml('<div class="desk-editor-outline-empty">'
                    + `${t('editor.outline.empty')}</div>`);
                return;
            }
            const icon = (kind: number) => (kind === 5 ? 'C'
                : (kind === 12 ? 'ƒ' : 'm'));
            this._setOutlineHtml(items.map((item) =>
                `<button class="desk-editor-outline-item" data-outline-line="${item.line}"
                    data-outline-depth="${item.depth || 0}"
                    title="${esc(t('{v1}（第 {v2} 行）', {
                        v1: item.name, v2: item.line + 1,
                    }))}"
                ><i>${icon(item.kind)}</i>${esc(item.name)}</button>`).join(''));
        }).catch(() => {
            this._setOutlineHtml('');
        });
    }

    /** 设置**某一个会话**的跟随开关；多开时各会话互不影响 ✓ */
    private _setSessionFollow(id: string, enabled: boolean): void {
        const key = String(id || '');
        if (!key) return;
        const next: Record<string, boolean> = {...this.piFollowSessions};
        if (enabled) next[key] = true;
        else delete next[key];
        this.piFollowSessions = next;
        sharedPiFollowSessions = next;
        for (const tab of this.piTabs.values()) {
            tab.chat.setFollowAgent?.(next[tab.id] === true);
        }
        this.options.onCommand('set_setting', {
            key: 'pi_follow_sessions', value: next,
        });
    }

    /** 内置 PI 事件：`event === 'follow'` → 只跟随 PI 页面里开启了开关的会话 ✓ */
    private _onPiFollowEvent(patch: Record<string, unknown>): void {
        if (!this.piOnly || !this.options.piRoot) return;
        const sid = String(patch.id || '');
        if (!sid || !this.piTabs.has(sid)) return;
        if (this.piFollowSessions[sid] !== true) return;
        const location = normalizePiFollow(patch);
        if (!location) return;
        this.pendingFollowLocation = location;
        this.pendingFollowSession = sid;
        if (this.pendingFollowTimer !== undefined) {
            window.clearTimeout(this.pendingFollowTimer);
        }
        this.pendingFollowTimer = window.setTimeout(() => {
            this.pendingFollowTimer = undefined;
            this._applyPiFollow();
        }, 60);
    }

    private _findOpenPath(path: string): string {
        if (this.open.has(path)) return path;
        for (const key of this.open.keys()) {
            if (sameFsPath(key, path)) return key;
        }
        return '';
    }

    private _takePendingFollow(path: string): PiFollowLocation | null {
        const follow = this.pendingFollowOpen;
        if (follow && sameFsPath(follow.path, path)) {
            this.pendingFollowOpen = null;
            return follow;
        }
        return null;
    }

    private _applyPiFollow(): void {
        const follow = this.pendingFollowLocation;
        const sessionId = this.pendingFollowSession;
        this.pendingFollowLocation = null;
        this.pendingFollowSession = '';
        if (!follow || !this.piOnly || !this.options.piRoot) return;
        if (!sessionId || !this.piTabs.has(sessionId)
                || this.piFollowSessions[sessionId] !== true) return;
        if (this.element.style.display === 'none') return;
        const key = `${follow.path.toLowerCase()}|${follow.line}|${follow.action}`;
        const now = Date.now();
        if (key === this.followLastKey && now - this.followLastAt < 260) return;
        this.followLastKey = key;
        this.followLastAt = now;
        // ★ 要求 6（只 PI 页）：跟随时分屏在**另一个 pane** 里跟踪 ✓
        //   没分屏 → 先左右分屏（右边）；已经分屏 → 另一个 pane ✓
        const followPane = this._ensureSplitForOpen();
        const openPath = this._findOpenPath(follow.path);
        if (openPath) {
            const tab = this.open.get(openPath)!;
            if (follow.action === 'edit') {
                if (tab.text === tab.saved) {
                    // 磁盘可能已被 write_file 改写 → 让后端重读一次再刷新 / 定位 ✓
                    this.pendingPane = followPane;
                    this.pendingFollowOpen = {...follow, path: openPath};
                    this.options.onCommand('editor_open', {path: openPath});
                    if (follow.checkpoint) {
                        this._openCheckpointDiff(follow.checkpoint);
                    }
                    return;
                }
                this.options.onToast?.('warning',
                    t('editor.status.noAutoReload', {
                    label: followLabel(follow),
                }));
                this._activate(openPath, followPane, false);
                this.pendingPane = -1;
                this._revealFollowLocation(openPath, follow);
                return;
            }
            this._activate(openPath, followPane, false);
            this.pendingPane = -1;
            this._revealFollowLocation(openPath, follow);
            return;
        }
        this.pendingPane = followPane;
        this.pendingFollowOpen = follow;
        this.options.onCommand('editor_open', {path: follow.path});
        if (follow.action === 'edit' && follow.checkpoint) {
            this._openCheckpointDiff(follow.checkpoint);
        }
    }

    private _revealFollowLocation(path: string, follow: PiFollowLocation): void {
        const tab = this.open.get(path);
        if (!tab) return;
        const apply = (): void => {
            if (this.activePath !== path) return;
            tab.editor.revealLocation({
                line: follow.line, column: follow.column,
                endLine: follow.endLine, endColumn: follow.endColumn,
                action: follow.action,
            });
            this._writeStatus(t('editor.status.follow', {
            label: followLabel(follow),
        }));
        };
        if (tab.editor.handle) {
            apply();
            return;
        }
        void tab.editor.mount().then(apply);
    }

    private _activate(path: string, pane?: number,
                      focus = true): void {
        const tab = this.open.get(path);
        if (!tab) return;
        // ★ 切到文件 → PI 会话不再是「当前激活标签」✓
        //   以前不清 → `_syncWelcome()` 还当有会话在显示（`hasSession=true`）→
        //   初始化页不显示，而聊天 DOM 已被清掉 → 关掉文件后一片空白 ✗
        this.activePi = '';
        this._noteTab(`file:${path}`);
        if (this.checkpointDiffState
                && this.checkpointDiffState.path !== path) {
            this._closeCheckpointDiff(
                true, this.checkpointDiffState.kind === 'proposal');
        }
        // ★ 归属优先（要求 2）：这个标签属于哪个 pane 就在哪个 pane 打开 ✓
        pane = this._resolvePane(this._tabKeyOfFile(path), pane);
        const host = pane === 1 && this.paneB ? this.paneB : this.host;
        this.activePath = path;
        this.activePane = pane;
        this.panePath[pane] = path;
        this.paneSession[pane] = '';
        // ★ 切到文件 → 这一格不显示预览了（预览标签还开着，点它能再切回来 ✓）
        this.panePreview[pane] = '';
        // 另一个 pane 原来挂的就是这个文件 → 清掉（一个 tab 只有一个编辑器）
        const other = pane === 0 ? 1 : 0;
        if (this.panePath[other] === path) this.panePath[other] = '';
        this._syncActivePane();
        host.textContent = '';
        host.appendChild(tab.editor.options.parent);
        void tab.editor.mount().then(() => {
            if (this.activePath === path) {
                if (focus) tab.editor.focus();
                (tab.editor.handle as unknown as {
                    setBreakpoints?: (lines: number[]) => void;
                    setFontSize?: (px: number) => void;
                } | null)?.setBreakpoints?.(
                    this.breakpoints.get(path) || []);
                (tab.editor.handle as unknown as {
                    setFontSize?: (px: number) => void;
                } | null)?.setFontSize?.(this.fontPx);
            }
        });
        this._writeStatus(tab.kind === 'strategy'
            ? t('editor.status.strategyHint')
            : t('editor.status.saveToChart', {
                key: formatShortcutKeys('Ctrl+S'),
            }));
        // 切到文件 → 大纲先清掉会话节点；LSP 连上后再拉文档符号 ✓
        this._refreshOutline();
        window.setTimeout(() => this._refreshOutline(), 1200);
        this._syncPreview();
        this._syncSymbolsButton();
        this._syncStrategyButtons();
        this._setProblemCount(tab.diagCount || 0);
        this._renderTabs();
        this._syncWelcome();
        // ★ 切到某个文件 → 资源管理器定位 / 展开 / 滚动 ✓
        this.revealInExplorer(path);
        if (this.options.piRoot) {
            this.piLastFile = path;
            this.options.onCommand('set_setting',
                                   { key: 'pi_last_file', value: path });
        }
        this.touchPiLayout();
    }

    /** 记下「刚激活的标签」（最新的放最前、去重 ✓） */
    private _noteTab(key: string): void {
        const value = String(key || '');
        if (!value) return;
        const at = this.tabHistory.indexOf(value);
        if (at >= 0) this.tabHistory.splice(at, 1);
        this.tabHistory.unshift(value);
        if (this.tabHistory.length > 60) this.tabHistory.length = 60;
    }

    /** 标签关掉了 → 从历史里删掉 ✓ */
    private _forgetTab(key: string): void {
        const at = this.tabHistory.indexOf(String(key || ''));
        if (at >= 0) this.tabHistory.splice(at, 1);
    }

    /** 这个标签还开着吗（`file:` / `pi:`）✓ */
    private _tabAlive(key: string): boolean {
        if (key.startsWith('file:')) return this.open.has(key.slice(5));
        if (key.startsWith('pi:')) return this.piTabs.has(key.slice(3));
        // ★ 预览标签页（`preview:<path>`）✓ 每条 md 一个
        if (key.startsWith('preview:')) {
            const file = key.slice(8);
            return this.previewTabs.has(file) && this.open.has(file);
        }
        return false;
    }

    /**
     * 激活「最近用过的、还开着的」那个标签 ✓
     *
     * 关标签 / 空宿主自愈都走这里：先按 `tabHistory` 找上次用的（文件或会话），
     * 历史里没有（例如刚恢复出来的标签）→ 退回「最后打开的文件 → 会话」。
     * 一个都没有 → 返回 false（调用方去显示初始化页 / 状态提示 ✓）。
     */
    private _activateMostRecent(): boolean {
        for (const key of [...this.tabHistory]) {
            if (!this._tabAlive(key)) {
                this._forgetTab(key);
                continue;
            }
            if (key.startsWith('file:')) {
                this._activate(key.slice(5));
                return true;
            }
            if (key.startsWith('pi:')) {
                this._activatePi(key.slice(3));
                return true;
            }
            if (key.startsWith('preview:')) {
                this._activatePreviewTab(key.slice(8));
                return true;
            }
        }
        const lastPath = [...this.open.keys()].pop();
        if (lastPath) {
            this._activate(lastPath);
            return true;
        }
        const lastPi = [...this.piTabs.keys()].pop();
        if (lastPi) {
            this._activatePi(lastPi);
            return true;
        }
        return false;
    }

    private _closeTab(path: string, force = false): void {
        const tab = this.open.get(path);
        if (!tab) return;
        if (this.checkpointDiffState
                && sameFsPath(this.checkpointDiffState.path, path)) {
            const state = this.checkpointDiffState;
            if (state.kind === 'proposal' && state.proposalId) {
                this.options.onCommand('pi_proposal_resolve', {
                    proposal_id: state.proposalId, accept: false,
                });
            }
            state.banner?.remove();
            this.checkpointDiffState = null;
        }
        if (!force && tab.text !== tab.saved
            && !window.confirm(t('{v1} 还没保存，确定关闭？', { v1: tab.name }))) {
            return;
        }
        this._clearDraftTimer(path);
        tab.draftBanner?.remove();
        tab.draftBanner = null;
        tab.conflictBanner?.remove();
        tab.conflictBanner = null;
        tab.editor.destroy();
        tab.button.remove();
        this.open.delete(path);
        this._forgetTab(`file:${path}`);
        // ★ md 文件关了 → 它自己的那个预览标签页一起关 ✓（别的预览不动 ✓）
        if (this.previewTabs.has(path)) {
            this.panePreview[0] = this.panePreview[0] === path
                ? '' : this.panePreview[0];
            this.panePreview[1] = this.panePreview[1] === path
                ? '' : this.panePreview[1];
            this._dropPreviewTab(path);
            this._syncPreview();
        }
        this.tabPane.delete(this._tabKeyOfFile(path));
        // ★ 这个文件如果正挂在某个 pane 上 → 那个 pane 清空（分屏时可能是
        //   另一个 pane，而 activePath 还在 pane 0 ✗）
        for (const pane of [0, 1]) {
            if (this.panePath[pane] !== path) continue;
            this.panePath[pane] = '';
            const host = this._paneHost(pane);
            if (host) {
                host.textContent = '';
                if (pane === 1) {
                    host.innerHTML = '<div class="desk-editor-empty">'
                        + t('把另一个标签拖到这里（或再打开一个文件）✓') + '</div>';
                }
            }
        }
        if (this.activePath === path) {
            this.activePath = '';
            this.host.textContent = '';
            // ★ 回到**上一次打开的**标签（文件 / PI 会话都算）✓
            if (!this._activateMostRecent()) {
                this._writeStatus(t('editor.welcome', {
            save: formatShortcutKeys('Ctrl+S'),
        }));
            }
        }
        // ★ 分屏里关掉某个 pane 正在显示的那个 → 让那个 pane 换一个标签（别留白 ✓）
        for (const pane of [0, 1]) this._restorePaneView(pane);
        this._renderTabs();
        this._syncWelcome();       // 关掉最后一个页签 → 回到初始化页 ✓
        this.touchPiLayout();
    }

    /** 请求当前文件的检查点列表 → 后端回 checkpoints 补丁 ✓ */
    private _requestCheckpointList(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        this.options.onCommand('checkpoint_list', {path: tab.path});
    }

    private _checkpointSourceLabel(item: Record<string, unknown>): string {
        const source = String(item.source || '');
        const tool = String(item.tool || '');
        if (source === 'pi') return `PI${tool ? ` · ${tool}` : ''}`;
        if (source === 'restore') return t('回退');
        if (source === 'editor') {
            return tool === 'editor_save' ? t('保存') : (tool || t('编辑'));
        }
        return source || tool || t('修改');
    }

    /** 后端 `checkpoints` 补丁 → 历史菜单 ✓ */
    setCheckpoints(patch: Record<string, unknown>): void {
        const items = Array.isArray(patch.items)
            ? (patch.items as Array<Record<string, unknown>>) : [];
        const anchor = this.historyButton;
        if (!anchor) return;
        const menuItems: MenuItem[] = items.map((item) => {
            const date = new Date(Number(item.ts || 0) * 1000);
            const time = Number.isFinite(date.getTime())
                ? date.toLocaleTimeString('zh-CN', {hour12: false}) : '--';
            const label = `${time} · ${this._checkpointSourceLabel(item)}`
                + ` · ${String(item.summary || t('修改文件'))}`;
            return {
                label,
                run: () => this._openCheckpointDiff(String(item.id || '')),
            };
        });
        if (!menuItems.length) {
            menuItems.push({label: t('暂无检查点（保存或 PI 修改后自动记录）'),
                            disabled: true});
        }
        showMenuBelow(anchor, menuItems);
    }

    private _openCheckpointDiff(id: string): void {
        const key = String(id || '');
        if (!key) return;
        this.options.onCommand('checkpoint_diff', {id: key});
    }

    /** 后端 `checkpoint_diff` 补丁 → 打开文件并显示 unified diff ✓ */
    applyCheckpointDiff(patch: Record<string, unknown>): void {
        const path = String(patch.path || '');
        if (!path) return;
        const openPath = this._findOpenPath(path);
        if (!openPath) {
            this.pendingCheckpointDiff = {
                id: String(patch.id || ''), path, record: patch,
            };
            this.options.onCommand('editor_open', {path});
            return;
        }
        this._showCheckpointDiff(openPath, patch);
    }

    private _maybePendingCheckpointDiff(path: string): void {
        const request = this.pendingCheckpointDiff;
        if (!request || !sameFsPath(request.path, path)) return;
        this.pendingCheckpointDiff = null;
        this._showCheckpointDiff(path, request.record);
    }

    private _closeCheckpointDiff(restore = true,
                                 rejectProposal = false): void {
        const state = this.checkpointDiffState;
        if (!state) return;
        this.checkpointDiffState = null;
        state.banner?.remove();
        if (state.kind === 'proposal' && rejectProposal
                && state.proposalId) {
            this.options.onCommand('pi_proposal_resolve', {
                proposal_id: state.proposalId, accept: false,
            });
        }
        if (state.kind === 'proposal' && state.createdNew && restore) {
            this._closeTab(state.path, true);
            return;
        }
        const tab = this.open.get(state.path);
        if (!tab) return;
        tab.editor.clearDiff?.();
        if (restore) {
            tab.editor.setValue(state.previousText);
            tab.text = state.previousText;
            tab.saved = state.previousSaved;
        }
        this._renderTabs();
    }

    private _createCheckpointBanner(
        path: string, record: Record<string, unknown>,
        state: NonNullable<EditorPanel['checkpointDiffState']>,
    ): HTMLDivElement {
        const banner = document.createElement('div');
        banner.className = 'desk-diff-banner';
        const text = document.createElement('span');
        text.className = 'desk-diff-banner-text';
        text.textContent = t('检查点差异 · {v1}', {
            v1: this._checkpointSourceLabel(record),
        }) + ` · ${String(record.summary || t('修改文件'))}`;
        const restore = document.createElement('button');
        restore.type = 'button';
        restore.className = 'desk-diff-btn danger';
        restore.textContent = t('回退此修改');
        restore.title = t('把文件恢复到这次修改之前的内容（回退本身也会记为检查点）');
        restore.addEventListener('click', () => {
            const tab = this.open.get(path);
            if (tab && tab.text !== tab.saved
                    && !window.confirm(t('当前文件有未保存修改，回退会丢失这些修改，继续？'))) {
                return;
            }
            this.options.onCommand('checkpoint_restore', {
                id: state.checkpointId,
                root: this.root || '',
            });
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-diff-btn';
        close.textContent = t('关闭差异');
        close.addEventListener('click', () => this._closeCheckpointDiff(true));
        banner.append(text, restore, close);
        return banner;
    }

    private _showCheckpointDiff(path: string, record: Record<string, unknown>): void {
        const tab = this.open.get(path);
        if (!tab) return;
        if (this.checkpointDiffState) this._closeCheckpointDiff(true, true);
        const before = record.before === null || record.before === undefined
            ? '' : String(record.before);
        const after = record.after === null || record.after === undefined
            ? '' : String(record.after);
        const state: NonNullable<EditorPanel['checkpointDiffState']> = {
            kind: 'checkpoint',
            path,
            checkpointId: String(record.id || ''),
            previousText: tab.text,
            previousSaved: tab.saved,
            banner: null,
        };
        this.checkpointDiffState = state;
        if (this.activePath !== path) {
            this._activate(path, undefined, false);
        }
        const apply = (): void => {
            if (this.checkpointDiffState !== state) return;
            tab.editor.setValue(after);
            tab.text = after;
            tab.saved = after;
            tab.editor.showDiff(before);
            this._renderTabs();
            const banner = this._createCheckpointBanner(path, record, state);
            state.banner = banner;
            const wrap = this.host?.parentElement;
            if (wrap) wrap.insertBefore(banner, wrap.firstChild);
            this._writeStatus(t('查看差异：{v1}（只读；可回退）', {
                v1: String(record.summary || t('检查点')),
            }));
        };
        if (tab.editor.handle) apply();
        else void tab.editor.mount().then(apply);
    }

    /** 后端 `checkpoint_restored` 补丁 → 应用回退结果 ✓ */
    applyCheckpointRestored(patch: Record<string, unknown>): void {
        const path = String(patch.path || '');
        const deleted = patch.deleted === true;
        const text = patch.text === null || patch.text === undefined
            ? '' : String(patch.text);
        if (this.checkpointDiffState
                && sameFsPath(this.checkpointDiffState.path, path)) {
            this.checkpointDiffState.banner?.remove();
            this.checkpointDiffState = null;
        }
        const openPath = this._findOpenPath(path);
        if (deleted) {
            if (openPath) this._closeTab(openPath, true);
            this._writeStatus(t('已回退到检查点（文件已删除）'));
            return;
        }
        if (!openPath) {
            this.options.onCommand('editor_open', {path});
            return;
        }
        const tab = this.open.get(openPath)!;
        tab.editor.clearDiff?.();
        tab.editor.setValue(text);
        tab.text = text;
        tab.saved = text;
        this._activate(openPath, undefined, false);
        this._renderTabs();
        this._writeStatus(t('已回退到检查点'));
    }

    private _maybePendingProposal(path: string): void {
        const request = this.pendingProposal;
        if (!request || !sameFsPath(request.path, path)) return;
        this.pendingProposal = null;
        this._showProposal(path, request.patch, false);
    }

    /** PI write_file 修改前预览（Cline 式）：打开文件 → 只读 diff + 逐块接受/拒绝 ✓ */
    private _onPiProposal(patch: Record<string, unknown>): void {
        const sid = String(patch.id || '');
        if (!sid || !this.piTabs.has(sid)) return;
        const path = String(patch.path || '');
        const proposalId = String(patch.proposal_id || '');
        if (!path || !proposalId) return;
        const openPath = this._findOpenPath(path);
        if (openPath) {
            this._showProposal(openPath, patch, false);
            return;
        }
        // 未打开：直接用 after 内容建页签（新文件此时尚未写盘）✓
        const after = patch.after === null || patch.after === undefined
            ? '' : String(patch.after);
        this.setFile({path, text: after, kind: 'file'});
        const opened = this._findOpenPath(path) || path;
        this._showProposal(opened, patch, true);
    }

    private _showProposal(path: string, patch: Record<string, unknown>,
                          fresh: boolean): void {
        const tab = this.open.get(path);
        if (!tab) return;
        if (this.checkpointDiffState) this._closeCheckpointDiff(true, true);
        const before = patch.before === null || patch.before === undefined
            ? '' : String(patch.before);
        const after = patch.after === null || patch.after === undefined
            ? '' : String(patch.after);
        const exists = patch.exists !== false;
        const previousText = fresh ? (exists ? before : '') : tab.text;
        const previousSaved = fresh ? (exists ? before : '') : tab.saved;
        const state: NonNullable<EditorPanel['checkpointDiffState']> = {
            kind: 'proposal',
            path,
            checkpointId: '',
            proposalId: String(patch.proposal_id || ''),
            previousText,
            previousSaved,
            banner: null,
            fresh,
            createdNew: fresh && !exists,
        };
        this.checkpointDiffState = state;
        if (this.activePath !== path) {
            this._activate(path, undefined, false);
        }
        const apply = (): void => {
            if (this.checkpointDiffState !== state) return;
            tab.editor.setValue(after);
            tab.text = after;
            tab.saved = after;
            tab.editor.showDiff(before, true);
            this._renderTabs();
            const banner = this._createProposalBanner(path, patch, state);
            state.banner = banner;
            const wrap = this.host?.parentElement;
            if (wrap) wrap.insertBefore(banner, wrap.firstChild);
            this._writeStatus(t('AI 建议修改：{v1}（逐块接受/拒绝后点「应用修改」）', {
                v1: String(patch.summary || ''),
            }));
        };
        if (tab.editor.handle) apply();
        else void tab.editor.mount().then(apply);
    }

    private _createProposalBanner(
        path: string, patch: Record<string, unknown>,
        state: NonNullable<EditorPanel['checkpointDiffState']>,
    ): HTMLDivElement {
        const banner = document.createElement('div');
        banner.className = 'desk-diff-banner proposal';
        const text = document.createElement('span');
        text.className = 'desk-diff-banner-text';
        text.textContent = t('AI 建议修改 · {v1}', {
            v1: String(patch.summary || t('修改文件')),
        });
        const applyButton = document.createElement('button');
        applyButton.type = 'button';
        applyButton.className = 'desk-diff-btn primary';
        applyButton.textContent = t('应用修改');
        applyButton.title = t('把当前差异中接受的修改写入磁盘（拒绝的块会恢复原内容）');
        applyButton.addEventListener('click', () => {
            const tab = this.open.get(path);
            if (!tab) return;
            const finalText = tab.editor.value;
            applyButton.disabled = true;
            rejectButton.disabled = true;
            this.options.onCommand('pi_proposal_resolve', {
                proposal_id: state.proposalId, accept: true,
                text: finalText,
            });
            this._writeStatus(t('正在应用修改…'));
        });
        const rejectButton = document.createElement('button');
        rejectButton.type = 'button';
        rejectButton.className = 'desk-diff-btn danger';
        rejectButton.textContent = t('拒绝');
        rejectButton.title = t('拒绝本次修改，文件保持不变');
        rejectButton.addEventListener('click', () => {
            const pid = state.proposalId;
            if (this.checkpointDiffState === state) {
                this._closeCheckpointDiff(true, false);
            }
            if (pid) {
                this.options.onCommand('pi_proposal_resolve', {
                    proposal_id: pid, accept: false,
                });
            }
            this._writeStatus(t('已拒绝 AI 修改'));
        });
        banner.append(text, applyButton, rejectButton);
        return banner;
    }

    private _onPiProposalClosed(patch: Record<string, unknown>): void {
        const proposalId = String(patch.proposal_id || '');
        const state = this.checkpointDiffState;
        if (!state || state.kind !== 'proposal'
                || String(state.proposalId || '') !== proposalId) return;
        const accepted = patch.accept === true && patch.ok !== false;
        const path = state.path;
        const error = String(patch.error || '');
        this._closeCheckpointDiff(true, false);
        if (accepted) {
            const text = patch.text === null || patch.text === undefined
                ? '' : String(patch.text);
            let openPath = this._findOpenPath(path);
            if (!openPath) {
                this.setFile({path, text, kind: 'file'});
                openPath = this._findOpenPath(path);
            }
            const tab = openPath ? this.open.get(openPath) : null;
            if (tab) {
                tab.editor.clearDiff?.();
                tab.editor.setValue(text);
                tab.text = text;
                tab.saved = text;
                this._activate(openPath!, undefined, false);
                this._renderTabs();
            }
            this._writeStatus(t('已应用修改（已记录检查点）'));
            this.options.onToast?.('success', t('已应用 AI 修改'));
            return;
        }
        this._writeStatus(error
            ? t('未应用修改：{v1}', { v1: error }) : t('已拒绝 AI 修改'));
        this.options.onToast?.('warning',
            error ? t('修改未应用：{v1}', { v1: error }) : t('已拒绝 AI 修改'));
    }

    private _onChange(path: string, value: string): void {
        // ★ 每条 md 各自的预览页都要跟着刷新（没在显示 → 显示时再渲染 ✓）
        if (this._isMarkdown(path) && this.previewTabs.has(path)) {
            if (this.previewTimer !== undefined) {
                window.clearTimeout(this.previewTimer);
            }
            this.previewTimer = window.setTimeout(() => {
                const live = this.previewTabs.get(path);
                if (!live || live.view.style.display === 'none') return;
                live.view.innerHTML = renderMarkdown(value);
                live.html = value;
            }, 200);
        }
        const tab = this.open.get(path);
        if (!tab || tab.text === value) return;
        tab.text = value;
        this._renderTabs();
        this._scheduleDraft(tab);
    }

    /** D4：输入停止 1 秒后把未保存内容写进后端草稿库（崩溃可恢复）✓ */
    private _scheduleDraft(tab: OpenTab): void {
        if (tab.temp) return;
        if (!this.draftTimers) this.draftTimers = new Map<string, number>();
        this._clearDraftTimer(tab.path);
        const handle = window.setTimeout(() => {
            this.draftTimers?.delete(tab.path);
            const current = this.open.get(tab.path);
            if (!current || current.text === current.saved) return;
            this.options.onCommand('editor_drafts', {
                action: 'save', path: current.path, text: current.text,
                base_mtime: current.baseMtime || current.mtime || 0,
            });
        }, 1000);
        this.draftTimers.set(tab.path, handle);
    }

    private _clearDraftTimer(path: string): void {
        if (!this.draftTimers) return;
        const handle = this.draftTimers.get(path);
        if (handle !== undefined) {
            window.clearTimeout(handle);
            this.draftTimers.delete(path);
        }
    }

    /** 草稿恢复横幅（已自动把草稿内容填入编辑器；可直接保存或丢弃）✓ */
    private _showDraftBanner(path: string,
                             draft?: { text?: string; updated?: number } | null): void {
        const tab = this.open.get(path);
        if (!tab) return;
        tab.draftBanner?.remove();
        const banner = document.createElement('div');
        banner.className = 'desk-diff-banner draft';
        const text = document.createElement('span');
        text.className = 'desk-diff-banner-text';
        const at = Number(draft?.updated || 0);
        const when = at > 0
            ? new Date(at * 1000).toLocaleString() : '';
        text.textContent = t('已恢复未保存草稿{v1} — 尚未写入磁盘', {
            v1: when ? t('（{v1}）', { v1: when }) : '',
        });
        const save = document.createElement('button');
        save.type = 'button';
        save.className = 'desk-diff-btn primary';
        save.textContent = t('保存');
        save.addEventListener('click', () => this._save());
        const discard = document.createElement('button');
        discard.type = 'button';
        discard.className = 'desk-diff-btn danger';
        discard.textContent = t('丢弃草稿');
        discard.title = t('丢弃未保存草稿，恢复到磁盘上的版本');
        discard.addEventListener('click', () => {
            const disk = tab.saved;
            tab.editor.setValue(disk);
            tab.text = disk;
            banner.remove();
            tab.draftBanner = null;
            this._renderTabs();
            this.options.onCommand('editor_drafts', {
                action: 'delete', path,
            });
            this._writeStatus(t('已丢弃未保存草稿'));
        });
        banner.append(text, save, discard);
        const wrap = this.host?.parentElement;
        if (wrap) wrap.insertBefore(banner, wrap.firstChild);
        tab.draftBanner = banner;
    }

    /** 后端 `editor_drafts` 补丁：恢复中心列表 / 删除 / 清空 ✓ */
    setDrafts(patch: Record<string, unknown>): void {
        const action = String(patch.action || '');
        const items = (Array.isArray(patch.items) ? patch.items : []) as
            Array<Record<string, unknown>>;
        if (action === 'list') {
            if (!items.length) {
                this._writeStatus(t('没有未保存草稿'));
                this.options.onToast?.('info', t('没有未保存草稿'));
                return;
            }
            const menu: MenuItem[] = [];
            for (const item of items) {
                const path = String(item.path || '');
                const name = String(item.name || path);
                menu.push({
                    label: t('恢复 {v1}', { v1: name }),
                    title: `${path} · ${String(item.preview || '')}`,
                    run: () => this.options.onCommand(
                        'editor_open', {path}),
                });
                menu.push({
                    label: t('   丢弃 {v1}', { v1: name }),
                    run: () => this.options.onCommand('editor_drafts', {
                        action: 'delete', path,
                    }),
                });
            }
            menu.push({ label: '', separator: true });
            menu.push({
                label: t('清空全部草稿（{v1}）', { v1: items.length }),
                run: () => {
                    if (!window.confirm(t('清空所有未保存草稿？'))) return;
                    this.options.onCommand('editor_drafts', {action: 'clear'});
                },
            });
            const anchor = this.draftsButton || this.historyButton;
            if (anchor) showMenuBelow(anchor, menu);
            return;
        }
        if (action === 'delete') {
            const path = String(patch.path || '');
            const openPath = path ? this._findOpenPath(path) : '';
            const tab = openPath ? this.open.get(openPath) : null;
            if (tab) {
                tab.draftBanner?.remove();
                tab.draftBanner = null;
            }
            if (patch.deleted) {
                this._writeStatus(t('已丢弃草稿'));
            }
        } else if (action === 'clear') {
            for (const tab of this.open.values()) {
                tab.draftBanner?.remove();
                tab.draftBanner = null;
            }
            this._writeStatus(t('已清空草稿（{v1}）', {
                v1: String(patch.cleared || 0),
            }));
        }
    }

    /** 后端 `editor_conflict` 补丁：外部修改冲突横幅（不静默覆盖）✓ */
    applyConflict(patch: Record<string, unknown>): void {
        const path = String(patch.path || '');
        const openPath = this._findOpenPath(path) || path;
        const tab = this.open.get(openPath);
        if (!tab) {
            this._writeStatus(t('外部修改冲突：请重新打开该文件后再保存'));
            this.options.onToast?.('warning', t('文件已被外部修改，请重新打开'));
            return;
        }
        if (this.activePath !== openPath) {
            this._activate(openPath, undefined, false);
        }
        tab.conflictBanner?.remove();
        const diskText = patch.disk_text === null || patch.disk_text === undefined
            ? '' : String(patch.disk_text);
        const diskMtime = Number(patch.disk_mtime || 0);
        const banner = document.createElement('div');
        banner.className = 'desk-diff-banner conflict';
        const text = document.createElement('span');
        text.className = 'desk-diff-banner-text';
        text.textContent = t('外部修改冲突：{v1} 在磁盘上已被修改，未自动覆盖', {
            v1: tab.name,
        });
        const keep = document.createElement('button');
        keep.type = 'button';
        keep.className = 'desk-diff-btn primary';
        keep.textContent = t('保留我的（覆盖）');
        keep.title = t('用编辑器中当前内容覆盖磁盘版本');
        keep.addEventListener('click', () => {
            keep.disabled = true;
            this.options.onCommand('editor_save', {
                path: tab.path, text: tab.text, format: this.formatOnSave,
                force: true, base_mtime: diskMtime,
            });
            this._writeStatus(t('正在用我的版本覆盖…'));
        });
        const useDisk = document.createElement('button');
        useDisk.type = 'button';
        useDisk.className = 'desk-diff-btn';
        useDisk.textContent = t('使用磁盘版本');
        useDisk.title = t('丢弃我的修改，加载磁盘上的最新内容');
        useDisk.addEventListener('click', () => {
            tab.editor.clearDiff?.();
            tab.editor.setValue(diskText);
            tab.text = diskText;
            tab.saved = diskText;
            tab.mtime = diskMtime;
            tab.baseMtime = diskMtime;
            banner.remove();
            tab.conflictBanner = null;
            this._renderTabs();
            this.options.onCommand('editor_drafts', {
                action: 'delete', path: tab.path,
            });
            this._writeStatus(t('已加载磁盘版本'));
        });
        const diff = document.createElement('button');
        diff.type = 'button';
        diff.className = 'desk-diff-btn';
        diff.textContent = t('查看差异');
        diff.title = t('查看磁盘版本（旧）与我的编辑（新）的差异');
        diff.addEventListener('click', () => {
            tab.editor.showDiff(diskText);
            this._writeStatus(t('差异：左 = 磁盘版本，右 = 我的编辑'));
        });
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-diff-btn';
        close.textContent = t('editor.image.close');
        close.addEventListener('click', () => {
            tab.conflictBanner?.remove();
            tab.conflictBanner = null;
        });
        banner.append(text, keep, useDisk, diff, close);
        const wrap = this.host?.parentElement;
        if (wrap) wrap.insertBefore(banner, wrap.firstChild);
        tab.conflictBanner = banner;
        this._writeStatus(t('保存被拦截：文件已被外部修改（请选择保留或使用磁盘版本）'));
        this.options.onToast?.('warning', t('文件已被外部修改，保存已拦截'));
    }

    /** 后端 `dev_tool` 补丁：模板菜单 / attach 配置 / 热重载 ✓ */
    setDevTool(patch: Record<string, unknown>): void {
        const action = String(patch.action || '');
        if (action === 'templates') {
            const rows = (Array.isArray(patch.items) ? patch.items : []) as
                Array<Record<string, unknown>>;
            const menu: MenuItem[] = rows.map((item) => ({
                label: `${item.kind === 'strategy' ? t('策略') : t('指标')} · ${
                    String(item.label || item.id || '')}`,
                title: String(item.description || ''),
                run: () => this._newPersonal(
                    item.kind === 'strategy' ? 'strategy' : 'indicator',
                    String(item.id || '')),
            }));
            const anchor = this.devButton || this.draftsButton;
            if (anchor) showMenuBelow(anchor, menu);
            return;
        }
        if (action === 'attach_config') {
            if (patch.ok) {
                this._writeStatus(t('已生成 VS Code attach 配置：{v1}', {
                    v1: String(patch.path || ''),
                }));
                this.options.onToast?.('success', t('已生成 VS Code 调试配置'));
            } else {
                const error = String(patch.error || t('生成配置失败'));
                this._writeStatus(error);
                this.options.onToast?.('warning', error);
            }
            return;
        }
        if (action === 'reload') {
            const count = Array.isArray(patch.entries)
                ? patch.entries.length : 0;
            this._writeStatus(t('已热重载{v1}', {
                v1: count ? t('（{v1} 项）', { v1: count }) : '',
            }));
            this.options.onToast?.('success', t('已热重载当前文件'));
        }
    }

    private _syncButtons(): void {
        const tab = this.open.get(this.activePath);
        // ★ 临时文件（打开指标 / 策略时自动生成）→ 按钮显示「另存」，
        //   点它才弹路径选择；保存过之后就是普通文件 → 「保存」（覆盖 ✓）
        if (tab) {
            const label = tab.temp ? t('editor.toolbar.saveAs')
                : t('editor.toolbar.save');
            this.saveButton.innerHTML = `${ICON_PENCIL}<span>${label}</span>`;
            this.saveButton.title = tab.temp
                ? t('另存为…（这个源码是临时打开的，还没写入本地）')
                : t('保存（Ctrl+S，覆盖保存）');
        }
        this.saveButton.disabled = !tab;
        this.saveButton.classList.toggle('on',
            !!tab && tab.text !== tab.saved);
        this.checkButton.disabled = !tab;
        this.formatButton.disabled = !tab;
        if (this.historyButton) this.historyButton.disabled = !tab;
        // 指标 / 策略都能加到图表（策略优先，后端判断 ✓）——只要有打开的文件
        this.addButton.disabled = !tab;
    }

    /** 设置 → 编辑器「保存时自动格式化」✓ */
    setFormatOnSave(enabled: boolean): void {
        this.formatOnSave = !!enabled;
    }

    /** 应用一批编辑器设置（页面 setSettings / app 补丁统一入口 ✓） */
    applyEditorSettings(values: Record<string, unknown> | null | undefined): void {
        const data = values || {};
        if ('editor_format_on_save' in data) {
            this.setFormatOnSave(data.editor_format_on_save === true);
        }
        if ('editor_keymap' in data) {
            this.setKeymapPreset(String(data.editor_keymap || 'default'));
        }
        const next = mergeEditorOptions(this.editorOptions, data);
        if (JSON.stringify(next) !== JSON.stringify(this.editorOptions)) {
            this.setEditorOptions(next);
        }
    }

    private _save(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        if (tab.temp) {
            this._saveAs(tab);
            return;
        }
        this._clearDraftTimer(tab.path);
        this.options.onCommand('editor_save', {
            path: tab.path, text: tab.text, format: this.formatOnSave,
            base_mtime: tab.baseMtime || tab.mtime || 0,
        });
    }

    /**
     * 临时文件 → **另存为**（弹「选文件夹 + 改文件名」的对话框 ✓）
     *
     * 保存后这个页签就变成普通文件 → 按钮回到「保存」（覆盖保存 ✓）
     */
    private _saveAs(tab: OpenTab): void {
        const fallback = tab.suggested || tab.path;
        const dotAt = fallback.lastIndexOf('.');
        const slashAt = Math.max(fallback.lastIndexOf('/'),
                                 fallback.lastIndexOf(String.fromCharCode(92)));
        const dir = slashAt > 0 ? fallback.slice(0, slashAt) : '';
        const name = fallback.slice(slashAt + 1) || `${tab.name || 'script'}.py`;
        const text = tab.text;
        const from = tab.path;
        const dialog = this._ensureSaveDialog();
        dialog.open(dir, dotAt > slashAt ? name : `${name}.py`,
            (path: string) => {
                this.options.onCommand('editor_save', {
                    path, text, format: this.formatOnSave,
                    from, saveAs: true,
                });
            });
        void text;
    }

    /** 「另存为」对话框（懒创建；主题跟随编辑器 ✓） */
    private _ensureSaveDialog(): SaveAsDialog {
        if (!this.saveAsDialog) {
            this.saveAsDialog = new SaveAsDialog(
                (cmd, payload) => this.options.onCommand(cmd, payload));
        }
        this.saveAsDialog.setTheme(themeMode(this.options.theme));
        return this.saveAsDialog;
    }

    /** 后端 `{type:'fs_list'}` → 另存为对话框的目录列表 ✓ */
    setSaveList(payload: SaveListPayload): void {
        this.saveAsDialog?.applyListing(payload);
    }

    /**
     * 「另存」成功后：把**临时**页签换成真实路径（之后的保存就是覆盖 ✓）
     *
     * 编辑器把 `path` 写死在构造里（LSP 绑定）→ 直接换一个新的编辑器页签，
     * 关掉临时那个（撤销历史清掉可接受，毕竟刚刚另存）✓
     */
    adoptPath(from: string, to: string, text = ''): void {
        const tab = this.open.get(from);
        if (!tab) {
            if (to && !this.open.has(to)) {
                this.setFile({ path: to, text });
            }
            return;
        }
        if (from === to) {
            tab.temp = false;
            this._syncButtons();
            return;
        }
        this._closeTab(from, true);
        this.setFile({
            path: to, text: text || tab.text, kind: tab.kind,
            temp: false, suggested: '',
        });
    }

    private _check(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        this.options.onCommand('editor_check', { path: tab.path, text: tab.text });
    }

    private _format(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        this.options.onCommand('editor_format', {
            path: tab.path, text: tab.text,
        });
    }

    /**
     * 当前文件是不是 Strategy；决定「策略回测 / 参数优化」是否可用 ✓
     *
     * ⚠ 判据不能只看 `tab.kind`：文件**打开时**还不是策略（刚新建 / 刚写完类
     * 还没保存）时 kind 会是 `file`，之后永远灰着（用户实测：关掉回测页后
     * 两个按钮还是不可用 ✗）。这里再按**当前源码**兜底判一次 ✓
     */
    private _syncStrategyButtons(): void {
        const tab = this.open.get(this.activePath);
        const source = String(tab?.text ?? '');
        const looksStrategy = tab?.kind === 'strategy'
            || /class\s+\w+\s*\([^)]*Strategy[^)]*\)/.test(source);
        void looksStrategy;
        if (looksStrategy && tab && tab.kind !== 'strategy') {
            tab.kind = 'strategy';           // 兜底修正，下次直接用 ✓
        }
        // ★ 用户要求：**不限制**（不因为「已有一个回测页 / 文件不是策略」而灰掉）
        //   没有处理函数才禁用（那种情况点了也没用）
        const enabled = !!(this.options.onBacktest || this.options.onOptimize);
        this.backtestButton.disabled = !enabled;
        this.optimizeButton.disabled = !enabled;
    }

    /** 策略实盘状态（后端 `strategy_live` 补丁 → 按钮变「运行中 PID」✓） */
    setStrategyLive(patch: Record<string, any>): void {
        // ★ 策略实盘可以**同时跑多个**（一个文件一个子进程）✓
        const items: Array<Record<string, any>> = Array.isArray(patch.items)
            ? patch.items : [];
        const alive = items.filter((item) => !!item.running);
        const running = items.length ? alive.length > 0 : !!patch.running;
        const count = alive.length;
        const pid = Number(alive[0]?.pid || patch.pid) || 0;
        if (this.liveButton) {
            this.liveButton.textContent = running
                ? (count > 1 ? t('运行中 {v1}', { v1: count })
                    : (pid ? t('运行中 {v1}', { v1: pid }) : t('运行中')))
                : t('策略实盘');
            this.liveButton.title = running
                ? t('策略正在后台运行（{v1} 个{v2}）：天勤模拟/实盘会真的下单', {
                    v1: count,
                    v2: pid ? t('，首个 PID {v1}', { v1: pid }) : '',
                })
                : t('把当前策略常驻运行（天勤模拟号 / 实盘会真的下单；可同时跑多个）');
            this.liveButton.classList.toggle('on', running);
        }
        if (this.stopLiveButton) {
            // 实时图表始终显示「停止实盘」，未运行时禁用；
            // 本地图表（allowLive=false）始终隐藏 ✓
            const allowLive = this.options.allowLive !== false;
            this.stopLiveButton.style.display = allowLive ? '' : 'none';
            this.stopLiveButton.disabled = !running;
            this.stopLiveButton.title = running
                ? t('停止**全部** {v1} 个策略实盘（结束子进程，不平仓 ✓）', {
                    v1: count,
                })
                : t('当前没有运行中的策略实盘');
        }
        // 状态栏徽标（像 VS Code 底部）
        const badge = this.status.querySelector('[data-live]') as
            HTMLElement | null;
        if (badge) {
            badge.className = 'desk-editor-live-badge '
                + (running ? 'on' : 'off');
            badge.textContent = running
                ? t('● 实盘 运行中{v1}', {
                    v1: count > 1 ? ` ×${count}` : (pid ? ` · PID ${pid}` : ''),
                })
                : t('● 实盘 未运行');
            badge.title = running
                ? t('策略实盘在后台运行（{v1} 个）—— 点「停止实盘」全部结束', {
                    v1: count,
                })
                : t('策略实盘未运行（点工具栏「策略实盘」启动）');
        }
        if (patch.error) this._toastTop('error', String(patch.error));
    }

    /** 外部（关掉回测 / 优化页签后）刷新两个按钮的可用状态 ✓ */
    refreshStrategyButtons(): void {
        this._syncStrategyButtons();
    }

    /**
     * 回测 / 参数优化：**先体检**（语法 → Strategy 子类 → `op_config`）✓
     *
     * 以前直接开策略 Tab，没语法没策略也能开一个空白页 ✗
     * 现在把检查交给后端（只读源码、不执行），不通过就在**顶部中间**弹提示。
     */
    private _strategyAction(mode: 'backtest' | 'optimize'): void {
        const tab = this.open.get(this.activePath);
        if (!tab) {
            this._toastTop('warning', t('先打开一个 Strategy 文件'));
            return;
        }
        if (tab.text !== tab.saved) this._save();
        const id = String(Date.now());
        this.pendingStrategy.set(id, { path: tab.path, mode });
        this.options.onCommand('strategy_check',
                               { id, path: tab.path, mode });
    }

    /** 后端体检结果：通过 → 开策略 Tab；否则顶部中间提示 ✓ */
    setStrategyCheck(patch: Record<string, any>): void {
        const id = String(patch.id || '');
        const pending = this.pendingStrategy.get(id);
        this.pendingStrategy.delete(id);
        const ok = !!patch.ok;
        if (!ok) {
            this._toastTop('warning', String(patch.reason || t('检查没有通过')));
            return;
        }
        const path = String(patch.path || pending?.path || '');
        const mode = (patch.mode === 'optimize' ? 'optimize' : 'backtest') as
            'backtest' | 'optimize';
        const strategies = (patch.strategies || []) as string[];
        if (mode === 'backtest') this.options.onBacktest?.(path);
        else this.options.onOptimize?.(path);
        if (strategies.length > 1) {
            this._toastTop('info',
                t('文件里有 {v1} 个策略：{v2}', {
                    v1: strategies.length, v2: strategies.join(' / '),
                }));
        }
    }

    /**
     * 后端 LSP 就绪（或重连）→ 给**已经打开但没有 LSP** 的编辑器补连 ✓
     *
     * 以前编辑器建的时候 `lsp` 为空就永远是「LSP 未启用」（用户实测 2026-11-18 ✗）。
     */
    refreshLsp(force = false): void {
        const info = this.options.lsp?.();
        if (!info?.url) return;
        let reconnected = false;
        for (const tab of this.open.values()) {
            // 已连上且地址没变（且不是强制）→ 跳过 ✓
            if (tab.editor.hasLsp && !force
                && tab.editor.options.lsp?.url === info.url) continue;
            try {
                if (tab.editor.attachLsp(info, force || !tab.editor.hasLsp)) {
                    reconnected = true;
                }
            } catch { /* ignore */ }
        }
        if (reconnected) {
            this._setLspStatus(
                t('LSP 已连接（jedi：补全 / 悬停 / 跳转 / 语法检查）'), 'ok');
        }
    }

    /**
     * 写状态栏文字：**保留右侧的 LSP 徽标**（`textContent = ''` 会连徽标一起清掉 ✗）
     *
     * ★ 2026-11-08：文字改成单独的 `<span>`（`flex: 0 1 auto` + 省略号）——
     *   以前是裸文本节点，窄窗口里**不肯收缩**，把行/列与 LSP 徽标顶到屏幕外 ✗
     */
    /** 编辑器刚建好但 LSP 还没就绪 → 退避重试几次补连 ✓ */
    private _scheduleLspRetry(): void {
        // ⚠ `[]` 也是 truthy → 以前这里永远 return，重试从来没跑过 ✗
        if (this.lspRetried.length) return;
        this.lspRetried = [];
        const delays = [600, 1600, 3500, 7000];
        delays.forEach((delay, index) => {
            const timer = window.setTimeout(() => {
                if (this.options.lsp?.()?.url) {
                    this.refreshLsp();
                    this.lspRetried.length = 0;
                    return;
                }
                if (index === delays.length - 1) this.lspRetried.length = 0;
            }, delay);
            this.lspRetried.push(timer);
        });
    }

    private _writeStatus(text: string): void {
        const keep = Array.from(this.status.children).filter(
            (child) => (child as HTMLElement).dataset?.statusText !== '1');
        const label = document.createElement('span');
        label.className = 'desk-editor-status-text';
        label.dataset.statusText = '1';
        label.textContent = text;
        this.status.textContent = '';
        this.status.appendChild(label);
        for (const child of keep) this.status.appendChild(child);
        if (!keep.length) this._ensureLspBadge();
    }

    private _ensureLspBadge(): void {
        if (this.status.querySelector('[data-meta]')) {
            /* 元信息已就位 ✓ */
        } else {
            const meta = document.createElement('span');
            meta.className = 'desk-editor-meta';
            meta.dataset.meta = '1';
            const cursor = document.createElement('span');
            cursor.dataset.cursor = '1';
            cursor.textContent = t('行 1，列 1');
            meta.append(cursor, document.createTextNode(
                t('    LF    UTF-8    空格: 4')));
            this.status.appendChild(meta);
        }
        if (!this.status.querySelector('[data-live]')) {
            // ★ 状态栏「策略实盘」徽标（● 运行中 PID / 未运行 ✓）
            const live = document.createElement('span');
            live.className = 'desk-editor-live-badge off';
            live.dataset.live = '1';
            live.textContent = t('● 实盘 未运行');
            live.title = t('策略实盘状态（点工具栏「策略实盘」启动）');
            this.status.appendChild(live);
        }
        if (this.status.querySelector('[data-lsp]')) return;
        const badge = document.createElement('span');
        badge.className = 'desk-editor-lsp';
        badge.dataset.lsp = '1';
        badge.dataset.level = 'off';
        badge.textContent = t('LSP 未启用');
        badge.title = this._lspTitle();
        this.status.appendChild(badge);
        // ★ 「重启 LSP」圆点按钮（用户要求 2026-11-18）：
        //   * LSP **未启用** → 可用 + **红灯闪烁**（一眼看出要处理）；
        //   * LSP **已启用** → 绿灯 + 不可点（不用点）；
        //   * 悬停 tooltip：`重启 LSP 服务` ✓
        const restart = document.createElement('button');
        restart.className = 'desk-editor-lsp-dot';
        restart.dataset.lspRestart = '1';
        restart.type = 'button';
        restart.textContent = '';             // 圆点，无文本 ✓
        restart.setAttribute('aria-label', t('重启 LSP 服务'));
        restart.title = t('重启 LSP 服务');
        restart.disabled = false;             // 初始：还没连上 → 可点 ✓
        restart.addEventListener('click', () => this.restartLsp());
        this.status.appendChild(restart);
        this._syncLspRestart();
    }

    /**
     * 「重启 LSP」圆点状态 ✓
     *
     * * 已启用 → `data-level="ok"`（绿点）+ `disabled`；
     * * 未启用 / 出错 / 断线 → `data-level="off"`（**闪烁红点**）+ 可点。
     */
    private _syncLspRestart(): void {
        const dot = this.status.querySelector<HTMLButtonElement>(
            '[data-lsp-restart]');
        if (!dot) return;
        // ★ 绿点 = **真的连上了**（只拿到端口不算；重新打开图表页时
        //   后端早就在跑，但这一页的编辑器还没连 → 应该是红点 ✓）
        const ready = this.lspConnected;
        dot.dataset.level = ready ? 'ok' : 'off';
        dot.disabled = ready;
        dot.title = ready ? t('LSP 已启用（绿点）') : t('重启 LSP 服务');
        dot.setAttribute('aria-label',
            ready ? t('LSP 已启用') : t('重启 LSP 服务'));
    }

    /**
     * 手动重启 LSP（状态栏按钮）✓
     *
     * 先请后端**真重启**（`lsp_start` + `restart: true`，会先 stop），
     * 再把已经打开的编辑器补连；后端回 `{type:'lsp'}` 时 app 还会再兜一次 ✓
     */
    restartLsp(): void {
        // 先转红（还没连上），点一下 = 后端真重启 + 所有编辑器重新连 ✓
        this.lspConnected = false;
        this._setLspStatus(t('LSP 正在重启…'), 'off');
        this._syncLspRestart();
        try {
            this.options.onCommand('lsp_start', { restart: true });
        } catch { /* ignore */ }
        for (const delay of [600, 1500, 3000, 5000]) {
            window.setTimeout(() => {
                if (this.lspConnected) return;
                const info = this.options.lsp?.();
                if (info?.url) this.refreshLsp(true);   // 地址可能变了 → 强制
            }, delay);
        }
        // 6.5 秒还没连上 → 明说失败（红点继续闪，可以再点 ✓）
        window.setTimeout(() => {
            if (this.lspConnected) return;
            this._setLspStatus(
                this.options.lsp?.()?.url
                    ? t('LSP 连接超时（点红点重试）') : t('LSP 未启用（点红点重试）'),
                'error');
        }, 6500);
        this._syncLspRestart();
    }

    /**
     * LSP 徽标的 tooltip：带上**编辑器解析到的 minibt 路径** ✓
     *
     * 「悬停看不到 minibt 的注释」九成是编辑器（jedi）的 sys.path 里没有 minibt
     * （没装 + 也不在仓库里）→ 这里直接把路径写出来，省得靠猜 🔍
     */
    private _lspTitle(): string {
        const info = this.options.lsp?.();
        const base = t('LSP（jedi）：补全 / 悬停 / 跳转定义 / 语法浪线');
        if (!info) return base;
        const parts = [base];
        const where = String(info.minibtPath || '');
        if (where) {
            parts.push(`minibt → ${where}`);
        } else {
            parts.push(t('minibt 未在 sys.path 上（悬停不会有注释，检查是否已安装 / 是否打开仓库目录）'));
        }
        const count = Number(info.sysPathCount) || 0;
        if (count) parts.push(t('sys.path {v1} 项', { v1: count }));
        return parts.join(' · ');
    }

    /** LSP 状态（状态栏右侧的小徽标 ✓） */
    private _setLspStatus(text: string, level?: 'ok' | 'error' | 'off'): void {
        const badge = this.element.querySelector('[data-lsp]') as HTMLElement
            | null;
        if (!badge) return;
        // ★ 2026-11-08：徽标只留短标签（长说明进 tooltip），
        //   否则 `LSP 已连接（jedi：补全 / 悬停 / 跳转 / 语法检查）` 236px
        //   会把窄窗口的状态栏顶出屏幕 ✗
        const short = /^[^（(]{1,20}/.exec(text)?.[0]?.trim() || text;
        badge.textContent = short;
        badge.dataset.level = level || 'off';
        badge.title = short === text ? this._lspTitle()
            : `${text}
${this._lspTitle()}`;
        // ★ 「重启 LSP」圆点跟着**真实连接状态**走（绿点 = 已连上 ✓）
        this.lspConnected = (level || 'off') === 'ok';
        this._syncLspRestart();
    }

    /** 顶部中间的提示（体检不通过 / 多个策略 等 ✓） */
    private _toastTop(level: string, text: string): void {
        this.options.onToast?.(level, text, [], undefined, 'top');
    }

    /** 把参数写回当前文件的编辑器缓冲区（不自动保存 ✓） */
    applyParams(path: string, params: Record<string, unknown>): void {
        const tab = this.open.get(path);
        if (!tab || !params || !Object.keys(params).length) return;
        const entries = Object.entries(params).map(([key, value]) =>
            `${key}=${typeof value === 'string' ? JSON.stringify(value) : value}`
        ).join(', ');
        const replacement = `params = dict(${entries})`;
        let text = tab.text;
        const replaced = replaceParamsDict(text, replacement);
        if (replaced !== null) {
            text = replaced;
        } else {
            const classLine = /^class\s+\w+\s*\([^)]*\)\s*:\s*$/m;
            if (classLine.test(text)) {
                text = text.replace(classLine, (line) => `${line}
    ${replacement}`);
            } else {
                text += `
${replacement}
`;
            }
        }
        tab.text = text;
        tab.editor.setValue(text);
        this._activate(path);
        this.options.onToast?.('info', t('最优参数已写回编辑器缓冲区（未保存）'));
    }

    /** 相对路径（相对**资源管理器根目录**；用 `/` 分隔 ✓）
     *
     * 不在根目录里（比如从别处打开的文件）→ 退回绝对路径，绝不给空串 ✓
     */
    relativePath(path: string): string {
        const full = String(path || '');
        const root = String(this.root || '').replace(/[\\/]+$/, '');
        if (!full) return '';
        if (!root) return full.replace(/\\/g, '/');
        const normal = (value: string) => value
            .replace(/\\/g, '/').replace(/\/+$/, '');
        const target = normal(full);
        const base = normal(root);
        const same = target.toLowerCase() === base.toLowerCase();
        if (same) return './';
        const prefix = `${base.toLowerCase()}/`;
        if (!target.toLowerCase().startsWith(prefix)) return target;
        return target.slice(base.length + 1);
    }

    /** 复制**相对地址**（相对资源管理器根目录 ✓，用户 2026-11 要求） */
    private _copyRelativePath(path: string): void {
        const text = this.relativePath(path);
        if (!text) return;
        this.options.onCommand('clipboard_set', { text });
        this.options.onToast?.('success',
            t('已复制相对地址：{v1}', { v1: text }));
    }

    /** 复制文件 / 文件夹的**绝对路径**（走后端系统剪贴板，`file://` 也能用 ✓） */
    private _copyPath(path: string): void {
        const text = String(path || '');
        if (!text) return;
        // ★ 先让**后端**写系统剪贴板：`file://` 页面里 navigator.clipboard
        //   需要安全上下文，实测直接 reject → 以前「复制地址点不动」✗
        this.options.onCommand('clipboard_set', { text });
        this.options.onToast?.('success',
            t('已复制地址：{v1}', { v1: text }));
    }

    private _addToChart(pathOverride?: string, overlay = false): void {
        const path = String(pathOverride
            || this.open.get(this.activePath)?.path
            || this.activePath || '');
        if (!path) {
            this.options.onToast?.('warning', t('先打开一个指标文件'));
            return;
        }
        if (overlay && !this.options.local) {
            this.options.onToast?.(
                'warning', t('只读叠加目前只支持本地图表（实时图表请用策略实盘）'));
            return;
        }
        // 后端按**文件路径**算 `pi:<分类>/<名字>`（类 / 函数都认 ✓）
        this.options.onCommand('editor_add_indicator', {
            path,
            local: !!this.options.local,
            overlay: !!overlay,
            symbol: this.options.symbol ? this.options.symbol() : '',
            cell: this.options.cell ? this.options.cell() : 0,
        });
    }

    private _newEntry(action: 'new_file' | 'new_folder',
                      item?: ExplorerItem): void {
        const base = item
            ? (item.dir ? item.path : this.activeDir)
            : (this.activeDir || this.root);
        const name = window.prompt(
            action === 'new_file' ? t('新文件名（如 demo.py）') : t('新文件夹名'), '');
        if (!name) return;
        this.options.onCommand('explorer_op', { action, path: base, name });
    }

    /** 在**指定目录**新建文件 / 文件夹（空白处右键用 ✓） */
    private _newEntryAt(action: 'new_file' | 'new_folder',
                        base: string): void {
        const name = window.prompt(
            action === 'new_file' ? t('新文件名（如 demo.py）') : t('新文件夹名'), '');
        if (!name) return;
        this.options.onCommand('explorer_op', { action, path: base, name });
    }

    private _newPersonal(kind: 'indicator' | 'strategy',
                         template = ''): void {
        const name = window.prompt(kind === 'strategy'
            ? t('策略文件名（不用写 .py）') : t('指标文件名（不用写 .py）'), '');
        if (!name) return;
        const payload: Record<string, unknown> = { kind, name };
        if (template) payload.template = template;
        this.options.onCommand('editor_new', payload);
    }

    private _removeFile(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        if (!window.confirm(t('删除 {v1}？', { v1: tab.name }))) return;
        this.options.onCommand('editor_delete', { path: tab.path });
    }

    private _copyAll(): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        void navigator.clipboard?.writeText(tab.text);
        this._writeStatus(t('已复制全部代码到剪贴板'));
    }

    /** 编辑器右键的剪切 / 复制 / 粘贴（走系统剪贴板 ✓） */
    private _clipboard(mode: 'cut' | 'copy' | 'paste'): void {
        const tab = this.open.get(this.activePath);
        if (!tab) return;
        const editor = tab.editor;
        if (mode === 'paste') {
            void navigator.clipboard?.readText().then((text) => {
                if (text) editor.insert(text);
            }).catch(() => {
                this.options.onToast?.('warning',
                    t('editor.clipboard.unavailable'));
            });
            return;
        }
        const selected = editor.getSelection();
        if (!selected) {
            this.options.onToast?.('info', t('editor.clipboard.selectFirst'));
            return;
        }
        void navigator.clipboard?.writeText(selected);
        if (mode === 'cut') editor.insert('');
        this._writeStatus(t(mode === 'cut'
            ? 'editor.clipboard.cutDone' : 'editor.clipboard.copyDone'));
    }

    private _button(label: string,
                    run: (button: HTMLButtonElement) => void): HTMLButtonElement {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'desk-editor-btn';
        button.textContent = label;
        if (String(label || '').trim()) {
            button.setAttribute('aria-label', String(label).trim());
        }
        button.addEventListener('click', () => run(button));
        return button;
    }

    private _ensureStyle(): void {
        if (document.getElementById(STYLE_ID)) return;
        const style = document.createElement('style');
        style.id = STYLE_ID;
        style.textContent = CSS;
        document.head.appendChild(style);
    }
}
