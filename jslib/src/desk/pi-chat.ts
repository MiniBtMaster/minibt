/**
 * PiChat —— PI 会话的对话页（v1.3.7-20），对齐 `Pi-Agent-Web-main` 的
 * `ChatWindow` / `MessageView` / `ChatMinimap` / `ChatInput`（**纯 TS，零 npm**）：
 *
 *   ┌────────────────────────────── ↑2k ↓58 <$0.01  3% / 1.0M ┐ 顶栏只用右侧
 *   │ 我：看看这个指标…                                    │
 *   │ deepseek-flash  ↓412 · 12.3 t/s                      │      ┌ 节点导航
 *   │ ▸ 思考                                            3s │      │ ● 用户
 *   │ ▾ bash  sed -n 1455,1500p …                       3s │      │ ○ 回答
 *   │     参数 / 输出（收起可点开）                          │      │ ● …
 *   │ 已修复。根因是…（markdown，代码块带「复制」）            │      │
 *   │ 输入 41,068 · 输出 457 · 缓存 2,560 · $0.0129 ⧉ 复制   │      └
 *   ├──────────────────────────────────────────────────────┤
 *   │ [输入消息…]（右键 = 粘贴剪贴板）              → 发送   │
 *   │ @文件  模型 ▾  强度 ▾  权限 ▾  压缩  🎤(置灰)          │
 *   └──────────────────────────────────────────────────────┘
 */
import {
    closeMenu, menuOpen, showMenu, showMenuBelow, type MenuItem,
} from './menu';
import { ICON_COPY, ICON_CUT, ICON_PASTE } from './icons';
import { esc } from './pi-util';
import {
    normalizeInputHistory, normalizePiAssistantSettings,
    type PiAssistantSettings,
} from './pi-settings';
import {
    closeImageViewer, imageEntriesOf, imageIndexOf, openImageViewer,
} from './pi-image-viewer';
import {
    fileChangeTotals, normalizeFileChanges, type PiFileChange,
} from './pi-files';
import {
    attachmentKey, attachmentSrc, isImageAttachment,
} from './pi-attach';
import { p8T } from './i18n/phase8-i18n';

/** 输入框（对话框）**最高**高度：600px（用户 2026-11 要求 ✓） */
export const MAX_COMPOSER_HEIGHT = 600;
/** 输入框最低高度 */
export const MIN_COMPOSER_HEIGHT = 44;
/** 上下文占用到这里 → 提醒用户压缩一次（用户 2026-11 要求 ✓） */
export const CONTEXT_WARN_PERCENT = 95;
/**
 * 流式渲染节流间隔（ms）—— 用户 2026-11：「大模型执行命令时整个界面卡着不动」
 *
 * 根因：以前**每来一个 token 就整轮重建 DOM**（思考卡 + 每张工具卡 + 整段
 * markdown 正文），工具输出几十万字时是 O(n²) → 渲染进程 100% 满载，
 * 连图表都卡死 ✗。现在：节流到 ~80ms 一次，且只做**增量**更新 ✓
 */
export const LIVE_PAINT_MS = 80;
/**
 * 前端最多保留多少条消息（仅界面显示上限；后端按 token 预算保留历史）✓
 *
 * 长任务（工具轮数无限制）时后端会持续推送新轮次；以前前端 `messages`
 * 无限增长 + 每轮 `render()` 重建整页 DOM → QtWebEngine 内存越滚越大、
 * 速度掉到 0.4 t/s（用户 2026-12 实测 6.6GB）✗
 */
export const MAX_UI_MESSAGES = 600;
export const PRUNE_UI_MESSAGES = 400;
/** 单个工具参数进入事件 / 卡片的字符上限（write_file 可能带整份大文件）✓ */
export const MAX_TOOL_ARGS_CHARS = 12000;

/** `/` 命令：`kind: 'local'` 走界面动作；`prompt` 展开成一句话发出去 ✓ */
export interface PiSlashCommand {
    name: string;
    hint: string;
    kind: 'local' | 'prompt';
    /** local：交给 EditorPanel 的动作名（models / skills / new / stop / compress） */
    action?: string;
    /** prompt：展开后发给模型的文字 */
    text?: string;
}

/**
 * 两类命令的**标签**（用户 2026-11 要求：要能看出哪些**不跟模型交互** ✓）
 *
 *   local  = 界面动作，**不发给模型**（开对话框 / 压缩 / 停止 / 新建…）
 *   prompt = 展开成提示词**发给模型**（要花钱、会占上下文 ✓）
 */
export const SLASH_KIND_LABEL: Record<string, { title: string; tag: string;
    tip: string }> = {
    local: {
        title: '本地命令 · 不发给模型',
        tag: '本地',
        tip: '只在界面里动作，**不会**调用大模型、不占上下文',
    },
    prompt: {
        title: '提示词 · 会发给模型',
        tag: '发送',
        tip: '展开成一段提示词发给模型（会计入上下文 / 花费）',
    },
};

export const PI_COMMANDS: PiSlashCommand[] = [
    { name: 'help', hint: '显示可用命令', kind: 'local', action: 'help' },
    { name: 'compress', hint: '马上压缩上下文（把旧对话总结成摘要）',
      kind: 'local', action: 'compress' },
    { name: 'model', hint: '打开「模型」对话框（供应商 / API Key）',
      kind: 'local', action: 'models' },
    { name: 'skills', hint: '打开「技能」对话框', kind: 'local',
      action: 'skills' },
    { name: 'new', hint: '新建一个 PI 会话', kind: 'local', action: 'new' },
    { name: 'stop', hint: '停止当前这一轮生成', kind: 'local',
      action: 'stop' },
    { name: 'init', hint: '让 AI 读项目并写一份项目说明', kind: 'prompt',
      text: '请先看一遍当前工作区的目录结构和关键文件，写一份简明项目说明：'
        + '核心模块、入口命令、主要数据流、可以改进的点。' },
    { name: 'review', hint: '让 AI review 当前打开的文件', kind: 'prompt',
      text: '请 review 我当前打开的文件，找出潜在 bug、边界条件和可读性问题，'
        + '按「问题 → 证据 → 建议」列表给出。' },
    { name: 'explain', hint: '让 AI 解释当前文件', kind: 'prompt',
      text: '请解释我当前打开的文件整体在做什么：输入输出、核心流程、'
        + '关键函数，尽量用短句。' },
    { name: 'test', hint: '让 AI 为当前文件补 pytest 单测', kind: 'prompt',
      text: '请为我当前打开的文件补一份 pytest 单元测试，覆盖主要分支和'
        + '边界条件，直接给出可以跑的测试文件内容。' },
    { name: 'fix', hint: '让 AI 修一个 bug（后面接着说现象）', kind: 'prompt',
      text: '我遇到一个问题，请帮我定位并修复：' },
];

/**
 * `/` 本地命令在对话里的反馈文案（用户 2026-12-19：以前只有
 * 状态栏一行小字，对话区里看不到 ✗）
 */
const SLASH_NOTICE: Record<string, string> = {
    compress: '/compress · 正在压缩上下文（旧对话 → 摘要）…',
    stop: '/stop · 已请求停止当前这一轮…',
    models: '/model · 已打开「模型」对话框',
    skills: '/skills · 已打开「技能」对话框',
    new: '/new · 正在新建 PI 会话…',
};

export interface PiChatOptions {
    onCommand: (cmd: string, payload?: unknown) => void;
    onToast?: (level: string, text: string, actions?: unknown[],
               detail?: string, placement?: 'bottom' | 'top') => void;
    /** 编辑器当前文件（`@文件` 按钮 / 引用用 ✓） */
    context?: () => { path?: string; code?: string };
    /** `/` 命令里的**界面动作**（打开模型 / 技能、新建会话、停止、压缩 ✓） */
    // ★ 第二个参数：**你正在输入的这个会话** id（`/compress` 不能压错会话 ✓）
    onLocal?: (action: string, sessionId?: string) => void;
    /** 输入框高度变了（拖动结束）→ 上层存起来（`pi_input_height` ✓） */
    onComposerHeight?: (px: number) => void;
    /** **比例**变了（输入框 / 整个对话区）→ 上层存 `pi_input_ratio` ✓ */
    onComposerRatio?: (ratio: number) => void;
    /** 上次记住的输入框高度（0 = 用默认 ✓） */
    composerHeight?: number;
    /** 上次记住的**比例**（0 = 用默认；优先于高度 ✓ 换窗口大小也合适） */
    composerRatio?: number;
    /** 输入框内容变了（含附件）→ 上层存起来（`pi_drafts` ✓） */
    onDraft?: (draft: PiDraft) => void;
    /** 上次没发出去的草稿（关掉 PI 助手 / 关程序时存的 ✓） */
    draft?: PiDraft;
    /** 设置页「PI 助手」里的性能 / 样式限制 ✓ */
    settings?: PiAssistantSettings;
    /** 会话节点 / 当前选中节点变化 → 大纲刷新 ✓ */
    onOutlineChange?: () => void;
    /** 资源管理器文件拖进输入框 → 后端读取成附件 ✓ */
    onAttachPath?: (path: string) => void;
    /** 这个会话持久化的输入历史（↑↓ 翻问题 ✓） */
    history?: string[];
    /** 输入历史变化 → 上层存盘（pi_input_history）✓ */
    onHistoryChange?: (items: string[]) => void;
    /** 是否显示「跟随 PI 助手」按钮（只在 PI 页面显示 ✓） */
    followAvailable?: boolean;
    /** 跟随开关当前状态（默认关闭）✓ */
    followEnabled?: boolean;
    /** 用户点了跟随开关 → 上层落盘 + 同步其它会话 ✓ */
    onFollowChange?: (enabled: boolean) => void;
    /** 点击「文件已更改」卡片里的路径 → 在编辑器打开文件 / 行 ✓ */
    onOpenFile?: (path: string, line?: number) => void;
    /**
     * 输入框下方按钮的子集 / 顺序（不传 = 保持全部旧按钮 ✓）
     * 例如图表右侧栏的 PI 会话页只开：模型 / 强度 / 权限 / 压缩 / 用量。
     */
    chips?: PiChipId[];
    /**
     * 输入框下方按钮改用图标（tooltip 显示当前状态；图表右侧栏窄面板用 ✓）
     * 默认 false = 保持旧文字按钮（PI 助手页 / 编辑器不改观感）。
     */
    iconChips?: boolean;
}

/** 输入框下方可配置按钮 id */
export type PiChipId =
    | 'at' | 'model' | 'effort' | 'permission' | 'compress' | 'usage' | 'mic';

/** 大纲里的一个会话节点（和右侧圆点导航一一对应 ✓） */
export interface PiOutlineItem {
    role: string;
    label: string;
    preview: string;
    active: boolean;
}

/** 输入框草稿（文字 + 附件；关掉 PI / 退出程序后能恢复 ✓） */
export interface PiDraft {
    text: string;
    attachments?: Array<{
        name: string; mime: string; kind: 'image' | 'text';
        data?: string; text?: string; size?: number;
    }>;
}

export interface PiModelsState {
    active?: { provider?: string; model?: string };
    providers?: Array<Record<string, unknown>>;
    models?: Record<string, unknown>;
}

/** 单次调用的用量（服务端回的 usage，缺了就本地粗估 ✓） */
interface PiUsage {
    prompt?: number;
    completion?: number;
    cached?: number;
    cost?: number;
    total?: number;
}

/** 一次工具调用（参数 / 结果 / 耗时 ✓） */
interface PiTool {
    name: string;
    args?: string;
    content?: string;
    elapsed?: number;
    /** 开始执行的时间戳（前端收到 tool 事件时记，用于执行中计时 ✓） */
    startedAt?: number;
    /** 输出被「工具输出」上限截断过（界面上提示一句 ✓） */
    truncated?: boolean;
    /** 那次的输出上限（0 = 无限制） */
    limit?: number;
    /** D3：大输出落盘后的文件路径 ✓ */
    spilled?: string;
    /** D1：工具副作用检查点 id ✓ */
    checkpoint?: string;
}

/** 一条附件（图片带 dataURL / 文本带内容 ✓） */
export interface PiAttachment {
    name: string;
    mime: string;
    kind: 'image' | 'text';
    /** 图片：dataURL；文本：不填（用 `text`） */
    data?: string;
    /** 大图**分片上传**后的服务端 id（有它就发它，不再发 base64 ✓） */
    uploadId?: string;
    /** 分片上传中的临时 token（后端回 `pi_attach_uploaded` 时对回来 ✓） */
    uploadToken?: string;
    /** 分片上传失败原因（失败后不要退回整段 base64 直接发 ✓） */
    uploadError?: string;
    /** 分片上传确认超时计时器（内部用） */
    uploadTimer?: number;
    /** 文本附件内容（后端直接拼进 prompt） */
    text?: string;
    size?: number;
}

/** 附件上限（和后端 `MAX_ATTACHMENTS` 对齐 ✓） */
export const MAX_ATTACHMENTS = 12;
export const MAX_ATTACH_BYTES = 4 * 1024 * 1024;
/** 图片原图上限：手机照片 10~20MB 也可先选进来，再压缩/分片上传 ✓ */
export const MAX_IMAGE_PICK_BYTES = 30 * 1024 * 1024;
/** 超过这个大小 → 附件前先压缩（用户要求：超过 1MB 才压缩 ✓） */
export const SHRINK_IMAGE_OVER = 1024 * 1024;
/** 压缩后的最长边（像素） */
export const SHRINK_IMAGE_SIDE = 1600;
/** 压缩目标：尽量压到 600KB 以内（base64 约 80 万字符，走旧版内联通道 ✓） */
export const SHRINK_IMAGE_TARGET = 600 * 1024;
/** 点了发送多久没等到后端 `start` → 认为这条没送到（用户 2026-12-19 ✓）
 *  ★ 30s：desk 主线程忙（重建 bundle / 布局重建）时 `start` 会晚到 →
 *    20s 太急，误报过一次（用户 2026-12-23 截图 ✗） */
export const SEND_ACK_TIMEOUT = 30000;
/** 附件 base64 不分片的长度上限：1MB 原图 base64 约 140 万字符，
 *  留余量到 150 万 → 未压缩的 1MB 图仍然直接内联，不走分片 ✓ */
export const INLINE_IMAGE_MAX = 1500000;
/** 只有超过 INLINE_IMAGE_MAX 的**超大图**才分片上传；
 *  分块缩到 3.2 万字符（块内 JSON 约 35KB），兼容桥限制 ✓ */
export const ATTACH_CHUNK = 32000;

interface PiMessage {
    role: string;
    content: string;
    /** 用户消息带的附件（图片缩略图 / 文件名 ✓） */
    attachments?: PiAttachment[];
    index?: number;
    /** 思考过程（模型原始输出，默认收起 ✓） */
    thinking?: string;
    /** 这一轮的用量（输入 / 输出 / 缓存 / 金额 ✓） */
    usage?: PiUsage;
    model?: string;
    /** 这一轮生成用了多少秒（思考块右侧显示 ✓） */
    seconds?: number;
    tools?: PiTool[];
    /** 历史里的工具行（后端单独存一条 `role: 'tool'` ✓） */
    name?: string;
    args?: string;
    elapsed?: number;
    /** 回答完成后留存的「文件已更改」摘要（Trae 风格卡片 ✓） */
    files?: PiFileChange[];
}

/** 压缩比例的快捷档位（50%~100%）✓ 用户 2026-12-25 */
export const COMPRESS_AT_STEPS = [0.5, 0.6, 0.7, 0.8, 0.9, 1.0];

const EFFORTS = [
    { value: 'low', label: 'low' },
    { value: 'medium', label: 'medium' },
    { value: 'high', label: 'high' },
];
const PERMISSIONS = [
    // 和 pi-agent-studio 的 `permission.mode = FullAccess` 一致：
    // 完全访问 = 所有工具都放行（含操控 desk）、**从不询问** ✓
    { value: 'full', label: '完全访问（不询问）' },
    // ★ v1.3.7-24：能改界面（切合约 / 加指标 / 布局），但不动钱 ✓
    { value: 'desk', label: '操控 desk（会点按钮）' },
    { value: 'default', label: '默认（只改代码）' },
    { value: 'readonly', label: '只读' },
];

/** 输入框下方「图标按钮」SVG（iconChips 模式用；32 位内联紧凑 ✓） */
const CHIP_ICON_MODEL = '<svg width="14" height="14" viewBox="0 0 24 24" '
    + 'fill="none" stroke="currentColor" stroke-width="1.8" '
    + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<rect x="6" y="6" width="12" height="12" rx="2"/>'
    + '<path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4"/>'
    + '</svg>';
const CHIP_ICON_EFFORT = '<svg width="14" height="14" viewBox="0 0 24 24" '
    + 'fill="none" stroke="currentColor" stroke-width="1.8" '
    + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M13 2 4 14h7l-1 8 9-12h-7l1-8z"/></svg>';
const CHIP_ICON_PERMISSION = '<svg width="14" height="14" viewBox="0 0 24 24" '
    + 'fill="none" stroke="currentColor" stroke-width="1.8" '
    + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M12 3 5 6v6c0 4.5 3 7.5 7 9 4-1.5 7-4.5 7-9V6l-7-3z"/>'
    + '<path d="m9 12 2 2 4-4"/></svg>';
const CHIP_ICON_COMPRESS = '<svg width="14" height="14" viewBox="0 0 24 24" '
    + 'fill="none" stroke="currentColor" stroke-width="1.8" '
    + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M12 3v6M9 6l3 3 3-3M12 21v-6M9 18l3-3 3 3"/>'
    + '<path d="M4 12h16"/></svg>';
const CHIP_ICON_USAGE = '<svg width="14" height="14" viewBox="0 0 24 24" '
    + 'fill="none" stroke="currentColor" stroke-width="1.8" '
    + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/></svg>';
const CHIP_ICON_ATTACH = '<svg width="14" height="14" viewBox="0 0 24 24" '
    + 'fill="none" stroke="currentColor" stroke-width="1.8" '
    + 'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    + '<path d="m21 11.5-8.5 8.5a5 5 0 0 1-7-7L14 4.5a3.5 3.5 0 0 1 5 5L10.5 18a2 2 0 0 1-3-3l8-8"/>'
    + '</svg>';

/** 复制到剪贴板：优先**后端**系统剪贴板（QtWebEngine 里浏览器 API 常失败 ✗） */
function copyText(text: string, send?: (cmd: string,
                                        payload?: unknown) => void): Promise<void> {
    if (send) {
        // 后端 `clipboard_set` 用 QApplication.clipboard() / tkinter → 稳 ✓
        send('clipboard_set', { text });
        return Promise.resolve();
    }
    const clipboard = navigator.clipboard;
    if (clipboard && typeof clipboard.writeText === 'function') {
        return clipboard.writeText(text).catch(() => fallbackCopy(text));
    }
    return Promise.resolve(fallbackCopy(text));
}

function fallbackCopy(text: string): void {
    const area = document.createElement('textarea');
    area.value = text;
    area.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0;';
    document.body.appendChild(area);
    area.select();
    try {
        document.execCommand('copy');
    } catch {
        /* 复制不了就算了（不弹窗打扰 ✓） */
    } finally {
        area.remove();
    }
}

function fmtNum(value: number): string {
    const number = Math.round(Number(value) || 0);
    return number.toLocaleString('en-US');
}

function fmtCost(value: number): string {
    const cost = Number(value) || 0;
    if (!cost) return '$0';
    return `$${cost.toFixed(cost < 0.1 ? 4 : 3)}`;
}

function fmtSeconds(value: number): string {
    const seconds = Number(value);
    if (!Number.isFinite(seconds) || seconds < 0) return '';
    if (seconds >= 60) return `${(seconds / 60).toFixed(1)}m`;
    if (seconds >= 1) return `${Math.round(seconds * 10) / 10}s`;
    if (seconds > 0) return `${Math.max(0.01, Math.round(seconds * 100) / 100)}s`;
    return '0s';
}

/** `输入 1,234 · 输出 56 · 缓存 78 · $0.0012`（对齐 pi 的 `formatUsage` ✓） */
function usageText(usage: PiUsage | undefined): string {
    const parts: string[] = [];
    const data = usage || {};
    if (data.prompt) parts.push(`输入 ${fmtNum(data.prompt)}`);
    if (data.completion) parts.push(`输出 ${fmtNum(data.completion)}`);
    if (data.cached) parts.push(`缓存 ${fmtNum(data.cached)}`);
    if (data.cost) parts.push(fmtCost(data.cost));
    return parts.join(' · ');
}

/** 工具卡标题里的预览：命令 / 路径 / 正则（对齐 pi 的 `getToolPreview` ✓） */
function toolPreview(tool: PiTool): string {
    const raw = String(tool.args || '');
    let args: Record<string, unknown> = {};
    try {
        const parsed = JSON.parse(raw);
        if (parsed && typeof parsed === 'object') {
            args = parsed as Record<string, unknown>;
        }
    } catch {
        return raw.replace(/\s+/g, ' ').slice(0, 120);
    }
    for (const key of ['command', 'path', 'file_path', 'pattern', 'query']) {
        if (key in args) return String(args[key] ?? '').slice(0, 160);
    }
    const first = Object.values(args)[0];
    return first === undefined ? '' : String(first).slice(0, 120);
}

/** 表格分隔行：`|---|:--:|` */
export function isTableDivider(line: string | undefined): boolean {
    const text = String(line || '').trim();
    if (!text || !text.includes('-')) return false;
    const cells = splitTableRow(text);
    return cells.length > 0
        && cells.every((cell) => /^:?-{2,}:?$/.test(cell));
}

/** 把 `| a | b |` 拆成单元格（去掉首尾竖线；`\|` 当普通字符） */
export function splitTableRow(line: string): string[] {
    let text = String(line || '').trim();
    if (!text.includes('|')) return [];
    text = text.replace(/^\|/, '').replace(/\|$/, '');
    return text.split('|').map((cell) => cell.trim());
}

/** 分隔行 → 每列对齐（`:--` 左、`--:` 右、`:-:`` 居中） */
export function tableAligns(line: string | undefined): string[] {
    return splitTableRow(line || '').map((cell) => {
        const left = cell.startsWith(':');
        const right = cell.endsWith(':');
        if (left && right) return 'center';
        if (right) return 'right';
        return left ? 'left' : '';
    });
}

/** 画表格（列多时外层横向滚动；单元格支持行内格式 ✓） */
export function renderPiTable(header: string[], rows: string[][],
                              aligns: string[] = [],
                              raw = false): string {
    const cols = Math.max(header.length, ...rows.map((row) => row.length), 1);
    const cell = (tag: string, text: string, index: number) => {
        const align = aligns[index] || '';
        const style = align ? ` style="text-align:${align}"` : '';
        // `raw=true`：调用方已经做过行内格式化 + 转义（`markdownInline`）✓
        return `<${tag}${style}>${raw ? String(text ?? '')
            : esc(text ?? '')}</${tag}>`;
    };
    const head = header.length
        ? '<thead><tr>'
          + Array.from({ length: cols }, (_, index) =>
              cell('th', header[index] ?? '', index)).join('')
          + '</tr></thead>'
        : '';
    const body = rows.length
        ? '<tbody>' + rows.map((row) => '<tr>'
            + Array.from({ length: cols }, (_, index) =>
                cell('td', row[index] ?? '', index)).join('')
            + '</tr>').join('') + '</tbody>'
        : '';
    return `<div class="desk-pi-table-wrap"><table class="desk-pi-table">${
        head}${body}</table></div>`;
}

/** 行内格式：`**粗**` / 反引号代码（先转义 ✓） */
export function piInline(text: string): string {
    return esc(text)
        .replace(/`([^`\n]+)`/g, '<code>$1</code>')
        .replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>');
}

/** 压缩比例夹到 0.5~1.0（传 60 这种百分数也认 ✓） */
export function clampCompressAt(value: unknown, fallback = 0.9): number {
    const number = Number(value);
    if (!Number.isFinite(number) || number <= 0) return fallback;
    const ratio = number > 1 ? number / 100 : number;
    return Math.max(0.5, Math.min(1, ratio));
}

/** 按行画：标题 / 列表 / 表格 / 段落 ✓ */
export function piMarkdownText(chunk: string): string {
    const lines = String(chunk || '').replace(/\r\n?/g, '\n').split('\n');
    const out: string[] = [];
    let paragraph: string[] = [];
    let items: string[] = [];
    const flushParagraph = () => {
        if (!paragraph.length) return;
        out.push(`<p>${paragraph.join('<br>')}</p>`);
        paragraph = [];
    };
    const flushList = () => {
        if (!items.length) return;
        out.push(`<ul>${items.map((item) => `<li>${item}</li>`).join('')}`
            + '</ul>');
        items = [];
    };
    for (let index = 0; index < lines.length; index += 1) {
        const line = lines[index].trim();
        if (!line) {
            flushParagraph();
            flushList();
            continue;
        }
        // ★ 表格（GFM）：`| a | b |` + `|---|---|` → `<table>` ✓
        if (/^\|.*\|$/.test(line) && isTableDivider(lines[index + 1])) {
            const header = splitTableRow(line);
            const aligns = tableAligns(lines[index + 1]);
            const rows: string[][] = [];
            let cursor = index + 2;
            while (cursor < lines.length
                    && /^\|.*\|$/.test(lines[cursor].trim())) {
                const cells = splitTableRow(lines[cursor]);
                if (cells.length) rows.push(cells);
                cursor += 1;
            }
            flushParagraph();
            flushList();
            // `piInline` 已经转义 + 加了 `<b>/<code>` → raw=true（别二次转义 ✓）
            out.push(renderPiTable(header.map((text) => piInline(text)),
                                   rows.map((row) => row.map(
                                       (text) => piInline(text))),
                                   aligns, true));
            index = cursor - 1;
            continue;
        }
        const bullet = /^[-*+]\s+(.*)$/.exec(line);
        if (bullet) {
            flushParagraph();
            items.push(piInline(bullet[1]));
            continue;
        }
        const ordered = /^\d+[.)]\s+(.*)$/.exec(line);
        if (ordered) {
            flushParagraph();
            items.push(piInline(ordered[1]));
            continue;
        }
        const heading = /^(#{1,4})\s+(.*)$/.exec(line);
        if (heading) {
            flushParagraph();
            flushList();
            const level = Math.min(5, heading[1].length + 2);
            out.push(`<h${level}>${piInline(heading[2])}</h${level}>`);
            continue;
        }
        flushList();
        paragraph.push(piInline(line));
    }
    flushParagraph();
    flushList();
    return out.join('');
}

/** 完整 Markdown → HTML（代码块带「复制」按钮 / 表格 / 列表 ✓） */
export function markdownToHtml(source: string): string {
    const blocks = String(source || '').split('```');
    const out: string[] = [];
    blocks.forEach((chunk, index) => {
        if (index % 2 === 1) {
            const lines = chunk.split('\n');
            let lang = (lines[0] || '').trim();
            if (/^[A-Za-z0-9+#._-]*$/.test(lang)) lines.shift();
            else lang = '';
            const code = lines.join('\n').replace(/\n$/, '');
            out.push('<div class="desk-pi-code-wrap">'
                + `<div class="desk-pi-code-head"><span>${
                    esc(lang || 'code')}</span>`
                + '<button class="desk-pi-link" data-pi-copy="1" data-i18n-translate="1">复制</button>'
                + '</div>'
                + `<pre class="desk-pi-code"><code>${esc(code)}</code></pre>`
                + '</div>');
            return;
        }
        out.push(piMarkdownText(chunk));
    });
    return out.join('');
}

export class PiChat {
    readonly element: HTMLDivElement;
    readonly sessionId: string;
    private readonly options: PiChatOptions;
    private readonly meter: HTMLDivElement;
    private readonly log: HTMLDivElement;
    private readonly nav: HTMLDivElement;
    private readonly jump: HTMLButtonElement;
    private readonly input: HTMLTextAreaElement;
    private readonly status: HTMLDivElement;
    private readonly chips: HTMLDivElement;
    private readonly titleEl: HTMLSpanElement;
    /** 发送 / 停止 / 发送方式菜单按钮 ✓ */
    private sendButton: HTMLButtonElement | null = null;
    /** 设置项（PiAssistantSettings）✓ */
    private maxUiMessages = MAX_UI_MESSAGES;
    private pruneUiMessages = PRUNE_UI_MESSAGES;
    private streamPaintMs = LIVE_PAINT_MS;
    private composerMaxHeight = MAX_COMPOSER_HEIGHT;
    private fontSize = 12.5;
    private toolArgsMaxChars = MAX_TOOL_ARGS_CHARS;
    private toolResultMaxChars = 200000;
    private thinkingMaxChars = 20000;
    /** 是否压缩图片（设置 → PI 助手；关闭后所有图片直接内联发送） */
    private imageCompress = true;
    /** 图片压缩阈值（字节，默认 1MB） */
    private imageCompressSize = SHRINK_IMAGE_OVER;
    private messages: PiMessage[] = [];
    /** 最近一次「按轮撤销」后可重做的检查点 ids（D1 ✓） */
    private lastUndo: {sessionId: string; redo: string[]} | null = null;
    /** D2：用量 / 预算面板 ✓ */
    private usagePanel: HTMLDivElement | null = null;
    /** 对话里的「命令 / 系统」反馈行（用户 2026-12-19 要求：`/` 命令
     *  执行了什么、结果怎么样，要在对话区里能看见 ✓）*/
    private notices: Array<{ text: string; kind: string }> = [];
    private title = '新会话';
    private model = '';
    private effort = 'medium';
    private permission = 'full';
    private compress = false;
    /** 自动压缩的触发比例（占窗口，0.5~1.0；默认 **90%** ✓ 用户 2026-12-25） */
    private compressAt = 0.9;
    private streaming = false;
    private usage: Record<string, unknown> = {};
    private contextTokens = 0;
    private windowTokens = 0;
    private providers: Array<Record<string, unknown>> = [];
    private modelsData: Record<string, unknown> = {};
    private refs = new Set<string>();
    /** 待发送的附件（图片 / 文本；发出去就清空 ✓） */
    private attachments: PiAttachment[] = [];
    /**
     * 历史附件的图片 dataURL 缓存（key = `attachmentKey`）✓
     *
     * ⚠ 只能缓存**当前还显示着**的那些：界面只渲染最近 `maxUiMessages` 条，
     *   超出窗口的消息等于已经从会话里删掉 → 它们的图也必须从缓存里清掉，
     *   否则缓存**只增不减**（长会话越跑越占内存 ✗ 用户 2026-12-18 要求）✓
     */
    private readonly imageCache = new Map<string, string>();
    /** 附件条（输入框上方）✓ */
    private attachBar: HTMLDivElement | null = null;
    private fileInput: HTMLInputElement | null = null;
    private readonly files: HTMLDivElement;
    /**
     * `@文件` 悬浮窗的候选行（↑↓ 选、Enter 插入、Esc 关闭 ✓）
     *
     * `dir: true` = 目录（`@build/` 这种）→ 插入后**不关**面板、继续在那个
     * 目录里找（用户 2026-12-17：支持当前目录下的路径查找 ✓）
     */
    private fileRows: Array<{ path: string; label: string; dir?: boolean }> = [];
    private fileAt = -1;
    private filesOpen = false;
    private fileTimer: number | undefined;
    /** 流式中的这一轮（对齐 pi 的 assistant 消息 ✓） */
    private live: PiMessage | null = null;
    /** 流式中那一轮的 DOM（新开一轮时清空 → 不会画错元素 ✓） */
    private liveEl: HTMLElement | null = null;
    /** 这一轮的工具已经跑完 → 下一次 delta 要新开一轮 ✓ */
    private roundClosed = true;
    private liveTool: PiTool | null = null;
    private startedAt = 0;
    /** 用户在往上翻 → 不自动滚到底部 ✓ */
    private follow = true;
    /** 右键粘贴时的光标位置（等后端剪贴板回来 ✓） */
    private pasteAt: { start: number; end: number } | null = null;
    /** 右键菜单「剪贴板有没有内容」的那次询问（等后端 `clipboard_state` ✓） */
    private clipboardProbe: {
        token: string;
        finish: (hasText: boolean) => void;
        timer: number;
    } | null = null;
    /** 发送后等后端回执（`start`）的看门狗 ✓ */
    private sendWatchdog: number | undefined;
    /** 看门狗已经报过「发送失败」（后来 `start` 到了要把提示收回去 ✓） */
    private sendTimedOut = false;
    /** 「发送方式」菜单（排队 / 立即 / 追加）是不是我们弹出来的 ✓ */
    private sendModeMenu = false;
    /** 发过的消息（↑↓ 翻历史；按会话持久化，最多 historyLimit 条 ✓） */
    private readonly history: string[] = [];
    private historyAt = -1;
    /** 进历史浏览前**正在写的内容**（按 ↓ 回到最后要还原它，别清成空 ✗）✓ */
    private historyDraft = '';
    private historyLimit = 10;
    private navTimer: number | undefined;
    /** 导航节点对应的行（DOM 顺序 newest→oldest；用于高亮）✓ */
    private navRows: HTMLElement[] = [];
    /** 导航节点的标签 / 预览（大纲和右侧圆点共用同一份数据 ✓） */
    private navMeta: Array<{role: string; label: string; preview: string}> = [];
    /** 行 DOM → 导航按钮（长任务每轮只新增 / 更新变化的节点，不重建整列 ✓） */
    private navButtonOf = new WeakMap<HTMLElement, HTMLButtonElement>();
    private navKeyOf = new WeakMap<HTMLElement, string>();
    private activeNavIndex = -1;
    /** 点击节点后短暂锁定选中，避免平滑滚动过程中被比例算法改掉 ✓ */
    private pendingActive = -1;
    private navLockTimer: number | undefined;
    /** 工具执行中计时器（每秒刷新「执行中… 已用 Ns」✓） */
    private toolTimer: number | undefined;
    /** `/` 命令**悬浮窗**（浮在输入框上方，不占布局 ✓） */
    private cmds: HTMLDivElement | null = null;
    private slashRows: PiSlashCommand[] = [];
    private slashAt = -1;
    /** 输入框块（.desk-pi-composer）——比例记忆要用它的高度 ✓ */
    private composer: HTMLDivElement | null = null;
    /** 草稿上报的节流定时器 ✓ */
    private draftTimer: number | undefined;
    /** 流式刷新节流用的定时器 / 上次画的时间 ✓ */
    private liveTimer: number | undefined;
    private liveAt = 0;
    /** live 正文上次已画的内容 → 只有 thinking 变化时别重复 markdown ✓ */
    private liveBodyContent = '';
    /** resize 监听器引用（关闭会话时解绑，避免整页泄漏 ✓） */
    private resizeHandler: (() => void) | null = null;
    /** 自定义滚动条（PI 日志 overflow:hidden 后用，避免 QtWebEngine 滚动容器泄漏） */
    private scrollbar: HTMLDivElement | null = null;
    private scrollThumb: HTMLElement | null = null;
    /**
     * 工具卡 DOM 复用表 —— 结构变化时**不重建**已有的卡 ✓
     *
     * 一次任务有几十个工具调用、每个输出几万字 → 每次都重建的话是 O(n²)
     * （用户 2026-11：执行命令时整个界面卡死 ✗）
     */
    private toolNodes = new WeakMap<PiTool, HTMLElement>();
    /** 消息对象 → 它对应的 DOM 行（裁剪旧消息时只删对应 DOM，**不整页重建** ✓） */
    private rowNodes = new WeakMap<PiMessage, HTMLElement>();
    /** 输出区 : 输入框 的比例（0 = 没设过，用 CSS 默认 ✓） */
    private composerRatio = 0;
    /** 上下文 >= 95% 只提醒一次（压缩 / 掉下去之后才会再提醒 ✓） */
    private contextWarned = false;
    /** 上下文数字哪来的：`model` = 模型报回来的真值；`estimate` = 本地按字数估 ✓ */
    private contextSource = '';
    /** 跟随 PI 助手读写文件位置（默认关闭；只在 PI 页面显示按钮）✓ */
    private followAgent = false;
    private followBtn: HTMLButtonElement | null = null;

    constructor(sessionId: string, options: PiChatOptions) {
        this.sessionId = String(sessionId);
        this.options = options;
        this._assignPiSettings(
            normalizePiAssistantSettings(options.settings || {}));
        for (const row of normalizeInputHistory(options.history,
                                                this.historyLimit)) {
            this.history.push(row);
        }
        this.element = document.createElement('div');
        this.element.className = 'desk-pi-chat';

        // 顶栏：**只保留右侧**的上行/下行/花费/上下文（按用户要求 ✓）
        const head = document.createElement('div');
        head.className = 'desk-pi-chat-head';
        this.titleEl = document.createElement('span');
        this.titleEl.className = 'desk-pi-chat-title';
        this.titleEl.textContent = '新会话';
        this.meter = document.createElement('div');
        this.meter.className = 'desk-pi-meter';
        this.followAgent = options.followEnabled === true;
        head.append(this.titleEl, this.meter);

        const body = document.createElement('div');
        body.className = 'desk-pi-body';
        this.log = document.createElement('div');
        this.log.className = 'desk-pi-log';
        // ★ 右键菜单：复制 / 剪切 / 粘贴（用户 2026-12-26 要求 ✓）
        //   对话区只读 → 选中的文字能「复制」；剪切 / 粘贴要去输入框里用 ✓
        this.log.addEventListener('contextmenu', (event) => {
            this.openEditMenu(event, null);
        });
        this.nav = document.createElement('div');
        this.nav.className = 'desk-pi-nav';
        // ★ v1.3.7-106：原生 title 关掉 —— 悬停时本来就会浮出
        //   `.desk-pi-nav-label`，两个提示叠在一起 ✗（用户实测）
        this.nav.setAttribute('aria-label', '对话节点导航（点一下跳过去）');
        body.append(this.log, this.nav);
        // ★ 日志区 overflow:hidden（防 QtWebEngine 可滚动容器 DOM 变动泄漏）→
        //   自己画一条细滚动条，支持拖动 / 点轨道 ✓
        this.scrollbar = document.createElement('div');
        this.scrollbar.className = 'desk-pi-sbar';
        this.scrollThumb = document.createElement('i');
        this.scrollbar.appendChild(this.scrollThumb);
        body.appendChild(this.scrollbar);

        this.jump = document.createElement('button');
        this.jump.className = 'desk-pi-jump';
        this.jump.textContent = '↓ 回到底部';
        this.jump.style.display = 'none';
        this.jump.addEventListener('click', () => {
            this.follow = true;
            this.scrollToEnd();
        });
        body.appendChild(this.jump);

        // ★ `@` 文件选择 = **悬浮窗**（浮在输入框上方，不再占布局被挤成一条 ✓）
        this.files = document.createElement('div');
        this.files.className = 'desk-pi-files';
        this.files.style.display = 'none';
        // ★ 用户 2026-11 要求：输入 `/` → **悬浮窗**（浮在输入框上方，
        //   不占布局、不会被挤扁 → 命令全看得见 ✓）
        this.cmds = document.createElement('div');
        this.cmds.className = 'desk-pi-cmds';
        this.cmds.style.display = 'none';

        const composer = document.createElement('div');
        composer.className = 'desk-pi-composer';
        this.input = document.createElement('textarea');
        this.input.className = 'desk-pi-input';
        this.input.placeholder = p8T(
            '输入消息…（空闲 Enter 发送；交互中 Enter 选择发送方式 / '
            + 'Shift+Enter 换行 / Alt+↑↓ 翻历史 / 右键粘贴 ✓）');
        // 输入框失焦（点了别处 / 切了标签）→ 悬浮命令窗自动收起 ✓
        this.input.addEventListener('blur', () => {
            window.setTimeout(() => {
                if (this.slashAt >= 0) this.closeSlash();
            }, 120);
        });
        this.input.addEventListener('keydown', (event) => {
            // ★ `/` 命令面板开着时：↑↓ 选、Enter / Tab 执行、Esc 关掉 ✓
            if (this.slashAt >= 0) {
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                    event.preventDefault();
                    const step = event.key === 'ArrowDown' ? 1 : -1;
                    const total = this.slashRows.length;
                    if (total) {
                        this.slashAt = (this.slashAt + step + total) % total;
                        this.renderSlash();
                    }
                    return;
                }
                if (event.key === 'Enter' || event.key === 'Tab') {
                    const picked = this.slashRows[this.slashAt];
                    if (picked) {
                        event.preventDefault();
                        this.applySlash(picked);
                        return;
                    }
                }
                if (event.key === 'Escape') {
                    event.preventDefault();
                    this.closeSlash();
                    return;
                }
            }
            // ★ `@文件` 悬浮窗：↑↓ 选、Enter / Tab 插入、Esc 关闭 ✓
            if (this.filesOpen && this.fileRows.length) {
                if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
                    event.preventDefault();
                    const step = event.key === 'ArrowDown' ? 1 : -1;
                    const total = this.fileRows.length;
                    this.fileAt = ((this.fileAt + step) % total + total) % total;
                    this.renderFiles();
                    return;
                }
                if (event.key === 'Enter' || event.key === 'Tab') {
                    const picked = this.fileRows[this.fileAt];
                    if (picked) {
                        event.preventDefault();
                        this.applyFileRef(picked.path);
                        return;
                    }
                }
                if (event.key === 'Escape') {
                    event.preventDefault();
                    this.hideFiles();
                    return;
                }
            }
            if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                this._onEnterKey();
            } else if (event.key === 'ArrowUp') {
                // ★ ↑ 翻历史：**光标在第一行**才翻；多行时交给 textarea 移光标 ✓
                //   （用户 2026-12-26；以前一律被历史吃掉，还把正在写的内容覆盖 ✗）
                this._historyStep(event, -1);
            } else if (event.key === 'ArrowDown') {
                // ★ ↓ 同理：光标在最后一行、且正在翻历史时才翻 ✓
                this._historyStep(event, 1);
            } else if (event.key === 'Escape') {
                this.hideFiles();
            }
        });
        this.input.addEventListener('input', () => {
            // ★ 翻历史时又改了内容 → 退出历史浏览，改过的内容当新草稿 ✓
            //   （以前 `historyAt` 不复位 → 按 ↓ 会把刚改的东西覆盖掉 ✗）
            if (this.historyAt >= 0) {
                this.historyAt = -1;
                this.historyDraft = String(this.input.value || '');
            }
            this.onInput();
            this.scheduleDraft();
        });
        this.draftTimer = undefined;
        // ★ 输入框右键 = 复制 / 剪切 / 粘贴菜单（用户 2026-12-26 改 ✓）
        //   以前右键直接粘（2026-11-08）→ 现在是菜单，粘贴仍是其中一项 ✓
        //   QtWebEngine 里 `navigator.clipboard.readText()` 读不到 →
        //   剪贴板一律让后端读（`clipboard_read` / `pi_paste` 命令 ✓）
        this.input.addEventListener('contextmenu', (event) => {
            this.openEditMenu(event, this.input);
        });

        // ★ 附件条（图片缩略图 / 文件名 + ✕）：只在有附件时显示 ✓
        this.attachBar = document.createElement('div');
        this.attachBar.className = 'desk-pi-attach-bar';
        this.attachBar.style.display = 'none';

        const row = document.createElement('div');
        row.className = 'desk-pi-composer-row';
        this.chips = document.createElement('div');
        this.chips.className = 'desk-pi-chips';
        // ★ 跟随 PI 助手：放在输入框下方「附件」按钮左边（靶心图标，每会话独立）✓
        if (options.followAvailable) {
            const follow = document.createElement('button');
            follow.type = 'button';
            follow.className = 'desk-pi-chip desk-pi-follow';
            follow.setAttribute('aria-pressed', 'false');
            follow.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24"
                fill="none" stroke="currentColor" stroke-width="1.8"
                stroke-linecap="round" stroke-linejoin="round"
                aria-hidden="true"><circle cx="12" cy="12" r="7"/>
                <circle cx="12" cy="12" r="2.4"/><path d="M12 2v4M12 18v4
                M2 12h4M18 12h4"/></svg>`;
            follow.addEventListener('click', () => {
                this.setFollowAgent(!this.followAgent);
                this.options.onFollowChange?.(this.followAgent);
            });
            this.followBtn = follow;
            this.setFollowAgent(this.followAgent);
        }
        // 📎 上传附件（图片 / 代码 / 文本）—— file input 在 QtWebEngine 里可用 ✓
        const iconMode = options.iconChips === true;
        const attachButton = document.createElement('button');
        attachButton.className = 'desk-pi-chip desk-pi-attach-btn'
            + (iconMode ? ' icon' : '');
        if (iconMode) {
            attachButton.innerHTML = CHIP_ICON_ATTACH;
            attachButton.title = p8T('附件');
            attachButton.setAttribute('aria-label', p8T('附件'));
        } else {
            attachButton.textContent = p8T('📎 附件');
            attachButton.title = p8T('上传图片 / 代码 / 文本（也可直接粘贴或拖进来）');
        }
        attachButton.addEventListener('click', () => this.pickAttachments());
        this.fileInput = document.createElement('input');
        this.fileInput.type = 'file';
        this.fileInput.multiple = true;
        this.fileInput.accept = 'image/*,.py,.md,.txt,.json,.csv,.log,.yml,'
            + '.yaml,.ts,.js,.html,.css,.sql,.sh';
        this.fileInput.style.display = 'none';
        this.fileInput.addEventListener('change', () => {
            const files = Array.from(this.fileInput?.files || []);
            this.addFiles(files);
            if (this.fileInput) this.fileInput.value = '';
        });
        const sendButton = document.createElement('button');
        sendButton.className = 'desk-pi-send' + (iconMode ? ' icon' : '');
        sendButton.textContent = iconMode ? '→' : p8T('→ 发送');
        sendButton.title = p8T('发送（Enter）');
        sendButton.addEventListener('click', () => this._onSendButton());
        this.sendButton = sendButton;
        row.append(...(this.followBtn ? [this.followBtn] : []),
                   attachButton, this.chips, sendButton);

        this.status = document.createElement('div');
        this.status.className = 'desk-pi-status';
        // ★ 状态行是**固定一行**（CSS 定高：没信息也占位，输入框不跳 ✓）→
        //   文字超长会省略号截断 → 把全文同步到 `title`（悬停能看全 ✓）
        try {
            if (typeof MutationObserver !== 'undefined') {
                new MutationObserver(() => {
                    this.status.title = String(this.status.textContent || '');
                }).observe(this.status, {
                    childList: true, characterData: true, subtree: true,
                });
            }
        } catch { /* 老内核没有 MutationObserver → 只是没 tooltip ✓ */ }

        // 粘贴图片（Ctrl+V）/ 拖文件进来 ✓
        this.input.addEventListener('paste', (event) => {
            const items = Array.from(event.clipboardData?.items || []);
            const files = items
                .filter((item) => item.kind === 'file')
                .map((item) => item.getAsFile())
                .filter((file): file is File => !!file);
            if (files.length) {
                event.preventDefault();
                this.addFiles(files);
            }
        });
        composer.addEventListener('dragover', (event) => {
            event.preventDefault();
            composer.classList.add('drag');
        });
        composer.addEventListener('dragleave', () => {
            composer.classList.remove('drag');
        });
        composer.addEventListener('drop', (event) => {
            event.preventDefault();
            composer.classList.remove('drag');
            // ★ 资源管理器文件拖入：内部路径 → 后端读成附件（等同附件按钮）✓
            const internal = String(
                event.dataTransfer?.getData('application/x-minibt-path') || '');
            if (internal) {
                this.options.onAttachPath?.(internal);
                return;
            }
            const files = Array.from(event.dataTransfer?.files || []);
            if (files.length) this.addFiles(files);
        });

        composer.append(this.attachBar, this.input, row, this.status,
                        this.fileInput);

        // ★ 用户 2026-11 要求：**输出区 / 对话框之间的分界线可拖动** ✓
        //   （以前大小固定，长回答要翻半天、写长 prompt 又看不见上下文）
        this.splitter = document.createElement('div');
        this.splitter.className = 'desk-pi-splitter';
        this.splitter.title = '拖动调整输入框高度（双击恢复默认）';
        // ★ 用 pointerdown（配 pointer capture）→ 鼠标拖到窗口外松开也收得到 ✓
        this.splitter.addEventListener('pointerdown', (event) => {
            this.startDragComposer(event as PointerEvent);
        });
        this.splitter.addEventListener('dblclick', () => {
            this.input.style.height = '';
            this.input.style.maxHeight = '';
            this.rememberComposer(0);
            this.composerRatio = 0;
            this.options.onComposerRatio?.(0);
            this.scrollToEnd();
        });

        this.composer = composer;
        // ★ 「排队中」列表（用户 2026-12-23）：① 分隔线上面、对话区下面 ✓
        this.queueBar = document.createElement('div');
        this.queueBar.className = 'desk-pi-queue';
        this.queueBar.style.display = 'none';
        // ★ `files` / `cmds` 都是**悬浮层**（position:absolute）→ 放在最后，
        //   不参与 flex 布局（以前 files 夹在 splitter 和 composer 之间，被挤成
        //   一条看不见 ✗ 用户 2026-12-17）
        this.element.append(head, body, this.queueBar, this.splitter, composer,
                            this.files, this.cmds);
        // ★ 上次没发出去的草稿（文字 + 附件）→ 塞回输入框 ✓
        //   （放在 attachBar 建好之后，附件条才画得出来）
        this.log.style.fontSize = `${this.fontSize}px`;
        this.input.style.fontSize = `${this.fontSize}px`;
        this.restoreDraft();
        this._syncSendButton();

        // 滚动：跟到底部 / 用户上翻就停（对齐 pi 的行为 ✓）
        this.log.addEventListener('scroll', () => {
            // ★ 拖动输入框分隔线期间：**不读任何布局**（scrollHeight 会强制重排
            //   整个聊天 DOM → QtWebEngine 内存暴涨 → 闪退 ✗ 用户 2026-12-23）
            if (this.draggingComposer) return;
            // ★ column-reverse：scrollTop=0 是底部，向上翻是**负数**（-xxx）✓
            //   以前按正数判断 → follow 永远 true → 回到底部按钮永远不出现 ✗
            const distance = Math.abs(this.log.scrollTop || 0);
            this.follow = distance < 28;
            this.jump.style.display = this.follow ? 'none' : '';
            this.syncActiveNode();
            this._updateScrollbar();
        });
        // ★ overflow:hidden 后原生滚轮失效 → JS 接管滚轮（不触发可滚动容器泄漏）✓
        this.log.addEventListener('wheel', (event) => {
            const raw = Number((event as WheelEvent).deltaY || 0);
            if (!raw) return;
            event.preventDefault();
            const mode = Number((event as WheelEvent).deltaMode || 0);
            const unit = mode === 1 ? 16
                : (mode === 2 ? Math.max(40, this.log.clientHeight * 0.85) : 1);
            const delta = raw * unit;
            const max = Math.max(0, this.log.scrollHeight - this.log.clientHeight);
            const current = this.log.scrollTop || 0;   // 向上为负
            const next = Math.max(-max, Math.min(0, current + delta));
            if (next !== current) this.log.scrollTop = next;
            this.follow = Math.abs(next) < 28;
            this.jump.style.display = this.follow ? 'none' : '';
            if (!this.follow) this.pendingActive = -1;
            this.syncActiveNode();
            this._updateScrollbar();
        }, { passive: false });
        // 自定义滚动条：拖滑块 / 点轨道跳转 ✓
        this.scrollbar.addEventListener('pointerdown', (event) => {
            if (event.button !== 0) return;
            this._onScrollbarDown(event as PointerEvent);
        });

        // 代码块「复制」/ 工具卡开合都用事件委托（重渲染也不丢 ✓）
        this.log.addEventListener('click', (event) => {
            const target = event.target as HTMLElement | null;
            if (!target) return;
            const copy = target.closest('[data-pi-copy]') as HTMLElement | null;
            if (copy) {
                // ★ 工具卡现在的结构是 `.desk-pi-fold.tool`（旧类名
                //   `.desk-pi-tool` 只剩兼容）→ 以前找不到容器，复制的是空串 ✗
                const holder = (copy.closest('.desk-pi-code-wrap')
                    || copy.closest('.desk-pi-fold.tool')
                    || copy.closest('.desk-pi-tool')) as HTMLElement | null;
                const source = holder?.querySelector('pre');
                let text = source?.textContent || '';
                if (holder && holder.classList.contains('desk-pi-fold')) {
                    // 工具卡：参数和输出分成两行（参数在 body 的 div 里）✓
                    const argsEl = holder.querySelector('.desk-pi-tool-args');
                    const body = holder.querySelector('.desk-pi-fold-body') as
                        HTMLElement | null;
                    if (body) {
                        const clone = body.cloneNode(true) as HTMLElement;
                        clone.querySelector('.desk-pi-tool-args')?.remove();
                        const argText = argsEl?.textContent || '';
                        const output = clone.textContent || '';
                        text = [argText, output]
                            .filter((part) => part.trim()).join(String.fromCharCode(10));
                    }
                }
                if (!text) text = holder?.textContent || '';
                text = text.trim();
                copyText(text, this._send).then(() => {
                    copy.textContent = '已复制';
                    window.setTimeout(() => {
                        copy.textContent = '复制';
                    }, 1500);
                });
                return;
            }
            const toggle = target.closest('.desk-pi-fold-head') as
                HTMLElement | null;
            if (toggle) {
                const box = toggle.parentElement;
                box?.classList.toggle('open');
            }
        });

        this.buildChips();
        this.renderMeter();
        this.render();
        this.restoreComposer();
    }

    // ------------------------------------------------------------- 数据
    /** 这个会话的工作目录（资源管理器定位用 ✓） */
    private cwd = '';

    sessionDir(): string { return this.cwd; }

    bind(session: Record<string, unknown>): void {
        this.cwd = String(session.cwd || '');
        this.title = String(session.title || session.name || '新会话');
        this.titleEl.textContent = this.title;
        const options = (session.options || {}) as Record<string, unknown>;
        this.effort = String(options.effort || 'medium');
        this.permission = String(options.permission || 'full');
        this.compress = options.compress === true;
        this.compressAt = clampCompressAt(options.compress_at, this.compressAt);
        this.model = String(options.model || this.model || '');
        this.messages = ((session.messages || []) as PiMessage[])
            .filter((item) => item && item.role !== 'system')
            .slice(-this.maxUiMessages);
        // ★ 换会话 / 重新回填 → 旧的那批图已经不在界面上了 → 清缓存 ✓
        this.imageCache.clear();
        // ★ 老会话没存过输入历史 → 从用户消息里迁移最近 N 条问题 ✓
        if (!this.history.length) {
            const derived = this.messages
                .filter((message) => message.role === 'user'
                    && String(message.content || '').trim())
                .map((message) => String(message.content || ''));
            for (const row of normalizeInputHistory(derived,
                                                    this.historyLimit)) {
                this.history.push(row);
            }
        }
        this.liveBodyContent = '';
        // ★ 重开 / 切会话：把排队中的消息也恢复出来 ✓
        this.setQueue(Array.isArray(session.queue)
            ? (session.queue as Array<Record<string, unknown>>) : []);
        // ★ 用户 2026-12-19：上下文进度**只交给后端 context_report**（模型报回来的
        //   真值；没有就是 'estimate' → 界面显示「—」）→ 前端不再自己留旧数 / 换算
        //   （以前那段 keepReal 保守逻辑已删 ✓）
        const nextUsage = (session.usage || {}) as Record<string, unknown>;
        const nextContext = Number(session.context || 0);
        const nextWindow = Number(session.window || 0);
        const nextSource = String(session.contextSource || '');
        this.usage = nextUsage;
        this.contextTokens = nextContext;
        this.contextSource = nextSource;

        if (nextWindow > 0) this.windowTokens = nextWindow;
        this.contextWarned = false;
        this._stopToolTimer();
        this.pendingActive = -1;
        this.live = null;
        this.liveEl = null;
        this.liveTool = null;
        this.roundClosed = true;
        this.streaming = session.running === true;
        this.buildChips();
        this.render();
        this._syncSendButton();
        this.follow = true;
        this.scrollToEnd();
        this._updateScrollbar();
        this.checkContextWarn();
    }

    setModels(state: PiModelsState): void {
        this.providers = (state.providers || []) as Array<Record<string, unknown>>;
        this.modelsData = (state.models || {}) as Record<string, unknown>;
        const active = (state.active || {}) as Record<string, unknown>;
        if (!this.model) this.model = String(active.model || '');
        this.buildChips();
    }

    event(patch: Record<string, unknown>): void {
        if (String(patch.id || '') !== this.sessionId) return;
        const kind = String(patch.event || '');
        const text = String(patch.text || '');
        if (kind === 'start') {
            this._disarmSendWatchdog();          // 后端收下了 ✓
            this._clearSendTimeoutNotice();      // 迟到的回执 → 收回失败提示 ✓
            this.streaming = true;
            this.follow = true;
            this.live = null;
            this.liveEl = null;
            this.liveTool = null;
            this.liveBodyContent = '';
            this.roundClosed = true;
            this.startedAt = Date.now();
            if (patch.model) this.model = String(patch.model);
            const options = (patch.options || {}) as Record<string, unknown>;
            if (options.effort) this.effort = String(options.effort);
            if (options.permission) this.permission = String(options.permission);
            this.buildChips();
            this.renderMeter();
            this._syncSendButton();
            // ★ 不再整页 render（长会话里每轮全量重建 DOM 是内存暴涨主因）✓
            this._removeStreamingArtifacts();
            if (!this.messages.length) {
                this.render();
            } else {
                const cursor = document.createElement('span');
                cursor.className = 'desk-pi-cursor';
                cursor.textContent = '▍';
                this.log.insertBefore(cursor, this.log.firstChild);
                this.jump.style.display = this.follow ? 'none' : '';
            }
            return;
        }
        if (kind === 'user') {
            const attached = Array.isArray(patch.attachments)
                ? (patch.attachments as PiAttachment[]) : undefined;
            // 执行中插话：上一轮 live 行先收尾，再追加用户行 ✓
            this._finishLiveRow();
            this.live = null;
            this.liveEl = null;
            this.roundClosed = true;
            this._pushMessageRow({ role: 'user', content: text,
                                   attachments: attached });
            return;
        }
        if (kind === 'thinking') {
            const round = this.ensureRound();
            round.thinking = (round.thinking || '') + text;
            this.refreshLive();
            return;
        }
        if (kind === 'delta') {
            const round = this.ensureRound();
            round.content += text;
            this.refreshLive();
            return;
        }
        if (kind === 'assistant') {
            if (this.live && !this.roundClosed) {
                this.live.content = text || this.live.content;
                this.refreshLive();
            } else {
                this._pushMessageRow({ role: 'assistant', content: text,
                                       model: this.model, tools: [] });
            }
            return;
        }
        if (kind === 'tool') {
            const round = this.ensureRound();
            let args = JSON.stringify(patch.args || {});
            if (args.length > this.toolArgsMaxChars) {
                args = args.slice(0, this.toolArgsMaxChars) + '…';
            }
            const tool: PiTool = { name: String(patch.name || ''),
                                   args,
                                   startedAt: Date.now() };
            round.tools = [...(round.tools || []), tool];
            this.liveTool = tool;
            this._syncToolTimer();
            this.refreshLive();
            return;
        }
        if (kind === 'tool_result') {
            const tool = this.liveTool || this.lastPendingTool();
            if (tool) {
                // ★ 工具卡原地刷新（不 delete 缓存 / 不重建整张卡）✓
                tool.content = text;
                tool.elapsed = Number(patch.elapsed || 0);
                // ★ 被「模型 → 高级 → 工具输出」截断过 → 卡片上标一下
                //   （用户可选「无限制」✓）
                tool.truncated = patch.truncated === true;
                tool.limit = Number(patch.limit || 0);
            }
            this.liveTool = null;
            this.roundClosed = true;          // 下一次 delta 就是新一轮 ✓
            this._syncToolTimer();
            this.refreshLive();
            return;
        }
        if (kind === 'usage') {
            this.usage = (patch.usage || {}) as Record<string, unknown>;
            if (patch.context !== undefined) {
                this.contextTokens = Number(patch.context || 0);
            }
            if (patch.window !== undefined) {
                this.windowTokens = Number(patch.window || 0);
            }
            if (patch.source) this.contextSource = String(patch.source);
            const round = this.lastRound();
            const roundUsage = patch.round as PiUsage | undefined;
            if (round && roundUsage && typeof roundUsage === 'object') {
                round.usage = roundUsage;
            }
            this.renderMeter();
            // ★ 任务结束后的最终 usage 事件没有 live 行 → 不要触发整页 render ✓
            if (this.live) this.refreshLive();
            this.checkContextWarn();
            // ★ 兜底：最终 usage（AgentRun finally 发 `final:true`）都到了但
            //   done 因极端情况丢失 / 乱序 → 必须解除「交互中」，否则输入框
            //   永远停在停止按钮 ✗
            if (patch.final === true && this.streaming) {
                this.streaming = false;
                this._stopToolTimer();
                this._finishLiveRow();
                this.live = null;
                this.liveEl = null;
                this.liveTool = null;
                this.roundClosed = true;
                this.status.textContent = '';
                this._syncSendButton();
                try { this._ensureLastRowMarkdown(); } catch { /* ignore */ }
                this.scheduleNav();
                this.scrollToEnd();
                this._updateScrollbar();
            }
            return;
        }
        if (kind === 'queue') {
            // ★ 后端推来**排队中的消息列表**（空数组 = 队列空了）✓
            this.setQueue(Array.isArray(patch.items)
                ? (patch.items as Array<Record<string, unknown>>) : []);
            return;
        }
        if (kind === 'appended') {
            this._disarmSendWatchdog();          // 后端收到了（追加成功）✓
            this._clearSendTimeoutNotice();
            // 执行中追加成功 / 压缩开始：本轮下一步就会带上（对话里也显示 ✓）
            this.pushNotice(String(patch.text
                || '已追加：模型下一步就会看到这句'));
            return;
        }
        if (kind === 'queued') {
            this._disarmSendWatchdog();          // 后端收到了（排上队了）✓
            this._clearSendTimeoutNotice();
            // 上一轮还没跑完 → 后端排队了；提示一下，别让用户以为丢了 ✓
            this.pushNotice(String(patch.text
                || '正在执行：已排队，本轮结束后自动发送'), 'warn');
            return;
        }
        if (kind === 'compressed') {
            // ★ 用户 2026-12-19：压完**必须给一句结果** —— 以前这里直接
            //   return，对话里永远挂着「命令 正在压缩更早的对话…」，
            //   根本看不出压完没有 ✗（手动「立即压缩」必现）
            this.contextWarned = false;
            this.resolveCompressNotice(this.compressDoneText(patch),
                'ok', patch.manual === true);
            return;
        }
        if (kind === 'context_warn' || kind === 'trimmed') {
            // ★ 用户 2026-12-19：**裁剪不再往对话里推提示行**
            //   （「这个作用不大」）✓
            //   上下文进度只认顶栏那个数（模型报回来的真值）：
            //   裁剪 / 压缩处理完后端已经 publish_context
            //   （推了 `usage` 事件）→ 顶栏自己会变 ✓
            return;
        }
        if (kind === 'error') {
            this._disarmSendWatchdog();
            this.streaming = false;
            this._stopToolTimer();
            this._finishLiveRow();
            this.live = null;
            this.liveEl = null;
            this.liveTool = null;
            this.roundClosed = true;
            this._syncSendButton();
            this._pushMessageRow({
                role: 'assistant',
                content: `⚠ ${String(patch.error || '出错了')}`,
                model: this.model, tools: [],
            });
            if (patch.retry && String(patch.error || '').includes('压缩')) {
                // ★ 占位行「正在压缩更早的对话…」要改成**失败**，不能一直挂着 ✗
                this.resolveCompressNotice(
                    `压缩失败：${String(patch.error || '出错了')}`,
                    'error', true);
                this.status.textContent =
                    '压缩失败，可重试：点「压缩 → 立即压缩」';
            }
            this.scheduleNav();
            return;
        }
        if (kind === 'done' || kind === 'stopped') {
            this._disarmSendWatchdog();
            this.streaming = false;
            this._stopToolTimer();
            this._finishLiveRow();
            this.live = null;
            this.liveEl = null;
            this.liveTool = null;
            this.roundClosed = true;
            try {
                const files = normalizeFileChanges(patch.files);
                if (files.length) {
                    // 卡片渲染异常不能影响输入框解锁 ✓
                    try { this._attachFileSummary(files); } catch { /* ignore */ }
                }
                const note = String(patch.note || '');
                if (note) {
                    const last = this.messages[this.messages.length - 1];
                    if (!(last && last.role === 'assistant'
                        && String(last.content || '').includes(note))) {
                        this._pushMessageRow({ role: 'assistant', content: note,
                                               model: this.model, tools: [] });
                    }
                }
            } finally {
                this.status.textContent = '';
                this._syncSendButton();
                // ★ 兜底：最后那条结论必须是 markdown（用户 2026-12-25）✓
                try { this._ensureLastRowMarkdown(); } catch { /* ignore */ }
                this.scheduleNav();
                this.scrollToEnd();
                this._updateScrollbar();
            }
            return;
        }
        this.render();
    }

    focus(): void {
        this.input.focus();
    }

    /** 「发给 AI」：把代码 / 文件地址插进输入框（不自动发送 ✓） */
    appendToInput(text: string): void {
        const block = String(text || '').trim();
        if (!block) return;
        const value = this.input.value.replace(/\s+$/, '');
        this.input.value = value ? value + '\n' + '\n' + block : block;
        const end = this.input.value.length;
        this.input.selectionStart = end;
        this.input.selectionEnd = end;
        this.input.focus();
        this.onInput();
        this.status.textContent = '已插入代码，按 Enter 发送';
    }

    /**
     * 后端 `ai_files` 结果 → **悬浮窗**的 `@文件` 候选（点一下 / Enter 插入 `@路径` ✓）
     *
     * 用户 2026-12-17：这个列表以前夹在输入框和对话输出之间，被 flex 压成一条
     * 看不见 → 现在浮在输入框上方（同 `/` 命令面板一套样式），↑↓ 选、Enter
     * 插入、Esc 关闭 ✓
     */
    setFiles(items: Array<Record<string, unknown>>): void {
        const rows: Array<{ path: string; label: string; dir?: boolean }> = [];
        for (const item of items || []) {
            const path = String(item.path || '');
            if (!path) continue;
            const isDir = item.dir === '1' || item.dir === true
                || path.endsWith('/');
            rows.push({ path, label: path, dir: isDir });
            if (rows.length >= 30) break;
        }
        // 目录排前面（`@build/` → 先看到子目录，再是文件 ✓）
        rows.sort((left, right) => Number(!!right.dir) - Number(!!left.dir));
        this.fileRows = rows;
        if (!rows.length) {
            this.hideFiles();
            return;
        }
        this.fileAt = 0;
        this.renderFiles();
    }

    /** 把 `@文件` 悬浮窗画出来（`fileRows` 空 → 收起 ✓） */
    private renderFiles(): void {
        const box = this.files;
        if (!box) return;
        box.textContent = '';
        if (!this.fileRows.length) {
            box.style.display = 'none';
            this.filesOpen = false;
            return;
        }
        const head = document.createElement('div');
        head.className = 'desk-pi-cmds-head desk-pi-files-head';
        const title = document.createElement('span');
        title.textContent = '@ 引用文件';
        const keys = document.createElement('span');
        keys.className = 'desk-pi-cmds-keys';
        keys.textContent = '↑↓ 选择 · Enter 插入 · Esc 关闭';
        head.append(title, keys);
        box.appendChild(head);

        const list = document.createElement('div');
        list.className = 'desk-pi-cmds-list desk-pi-files-list';
        this.fileRows.forEach((row, index) => {
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-pi-file' + (index === this.fileAt ? ' on' : '');
            button.textContent = row.dir ? `📁 ${row.label}` : row.label;
            button.title = row.dir
                ? `${row.path} · 进这个目录继续找（Enter）`
                : row.path;
            // mousedown：别让输入框失焦（失焦后 selectionStart 会丢 ✓）
            button.addEventListener('mousedown', (event) => {
                event.preventDefault();
                this.applyFileRef(row.path, !!row.dir);
            });
            list.appendChild(button);
        });
        box.appendChild(list);
        box.style.display = '';
        this.filesOpen = true;
        this.positionFiles();
        const on = list.querySelector('.desk-pi-file.on') as HTMLElement | null;
        if (on && on.scrollIntoView) {
            try { on.scrollIntoView({ block: 'nearest' }); } catch { /* */ }
        }
    }

    /**
     * 选中一个候选：把 `@路径` 插到光标处（替换掉正在输入的 `@xxx` ✓）
     *
     * `dir=true`（`@build/` 这种目录）→ **不留空格**、面板不关，继续在那个
     * 目录里找（用户 2026-12-17 要求支持当前目录下的路径查找 ✓）
     */
    private applyFileRef(path: string, dir = false): void {
        const value = this.input.value;
        const caret = this.input.selectionStart ?? value.length;
        const isDir = dir || String(path).endsWith('/');
        const tail = String(path).endsWith('/') ? String(path)
            : `${path}${isDir ? '/' : ''}`;
        const insert = isDir ? `@${tail}` : `@${tail} `;
        const head = value.slice(0, caret).replace(
            /(^|\s)@[\w./-]*$/, `$1${insert}`);
        this.input.value = head + value.slice(caret);
        const next = head.length;
        this.input.selectionStart = next;
        this.input.selectionEnd = next;
        if (!isDir) {
            this.refs.add(path);
            this.hideFiles();
        }
        this.input.focus();
        if (isDir) {
            // 目录 → 继续在该目录里找（等价于用户又输入了一拍 ✓）
            this.onInput();
        }
    }

    /** 收起 `@文件` 悬浮窗 ✓ */
    private hideFiles(): void {
        this.filesOpen = false;
        this.fileRows = [];
        this.fileAt = -1;
        if (this.files) this.files.style.display = 'none';
    }

    /** 悬浮窗跟着输入框高度走（拖分隔线 / 改窗口大小时也跟 ✓） */
    private positionFiles(): void {
        const box = this.files;
        if (!box) return;
        const height = this.composer?.offsetHeight || 0;
        box.style.bottom = `${Math.round(height) + 6}px`;
        const total = this.element.clientHeight || window.innerHeight;
        if (total > 0) {
            box.style.maxHeight = `${Math.max(160, Math.round(total * 0.45))}px`;
        }
    }

    // ------------------------------------------------------- 流式轮次管理
    /** 拿到「当前这一轮」；上一轮已经收尾就新开一轮 ✓ */
    private ensureRound(): PiMessage {
        if (this.live && !this.roundClosed) return this.live;
        // 上一轮工具已结束（roundClosed）→ 只把它自己的行收尾成最终样式 ✓
        if (this.live && this.liveEl) this._finishLiveRow();
        const round: PiMessage = { role: 'assistant', content: '',
                                   thinking: '', model: this.model,
                                   tools: [] };
        this.live = round;
        this.liveEl = null;
        this.liveBodyContent = '';
        this.roundClosed = false;
        // ★ 只追加本轮 DOM（不再整页 render → O(n²) DOM 分配 / 内存暴涨）✓
        this._pushMessageRow(round);
        return round;
    }

    /** 收尾当前 live 行：原地更新（不重建整行 DOM，减少 Blink 分配残留 ✓） */
    private _finishLiveRow(): void {
        const message = this.live;
        const row = this.liveEl;
        this.live = null;
        this.liveEl = null;
        if (!message || !row || !row.isConnected) return;
        row.classList.remove('live');
        // 先按非流式状态更新正文（Text → Markdown 一次）/ 工具卡 / 页脚
        this.patchRound(row, message);
        // 去掉流式统计 ✓
        row.querySelector('.desk-pi-stream-stats')?.remove();
        // 最后一条完成后补上「重新生成」操作（只换 meta 右侧小节点）✓
        const last = this.messages[this.messages.length - 1];
        if (message === last) {
            const meta = row.querySelector('.desk-pi-msg-meta') as
                HTMLElement | null;
            const oldActions = meta?.querySelector('.desk-pi-row-actions');
            if (meta) {
                const actions = this.roundActions(message);
                if (oldActions) oldActions.replaceWith(actions);
                else meta.appendChild(actions);
            }
        }
        this.liveBodyContent = '';
        // ★ 收尾兜底（用户 2026-12-25）：结论必须是 markdown ✓
        try { this._ensureRowMarkdown(row, message); } catch { /* ignore */ }
        // ★ 不在这里 scheduleNav：长任务每轮工具都触发会反复重建导航 / 大纲 DOM
        //   （QtWebEngine 内存累积）；改为用户消息 / 任务结束 / 裁剪时刷新 ✓
    }

    /**
     * 把某一行的正文**强制**渲染成 markdown（幂等；已经是就不动）✓
     *
     * 用户 2026-12-25：流式正文是纯文本，收尾要换 markdown —— 但只要有哪条路径
     * 漏了（`live/liveEl` 被 `bind()` 清、`_finishLiveRow()` 因 DOM 换过提前 return
     * ……）这一行就永远停在纯文本 ✗ → 这里按 `dataset.md` 兜底补一次 ✓
     */
    private _ensureRowMarkdown(row: HTMLElement, message: PiMessage): void {
        if (!row || !row.isConnected) return;
        const body = row.querySelector('.desk-pi-msg-body') as
            HTMLElement | null;
        if (!body) return;
        const content = String(message.content || '');
        if (!content) return;
        if (content.length > 40000) {
            if (body.dataset.md !== '') {
                body.textContent = content;
                body.dataset.md = '';
            }
            return;
        }
        if (body.dataset.md === '1') return;
        body.classList.remove('streaming');
        body.innerHTML = this.markdown(content);
        body.dataset.md = '1';
        this.liveBodyContent = content;
    }

    /** 任务结束兜底：最后那条 assistant 行的正文必须是 markdown ✓ */
    private _ensureLastRowMarkdown(): void {
        for (let index = this.messages.length - 1; index >= 0; index -= 1) {
            const message = this.messages[index];
            if (!message || message.role !== 'assistant') continue;
            if (!String(message.content || '')) continue;
            const row = this.rowNodes.get(message);
            if (row) this._ensureRowMarkdown(row, message);
            return;
        }
    }

    /** 移除空状态 / 流式光标 ✓ */
    private _removeStreamingArtifacts(): void {
        for (const selector of ['.desk-pi-empty', '.desk-pi-cursor']) {
            this.log.querySelectorAll(selector).forEach((node) => node.remove());
        }
    }

    /**
     * 裁剪最旧的界面消息：**只移除对应 DOM 行**，不再整页 render ✓
     *
     * 以前一超过 `maxUiMessages`（600）就 `render()` 重建 400 条完整消息/
     * 工具卡（长任务每轮都触发）→ QtWebEngine 反复销毁 / 重建大 DOM，
     * 内存持续涨到数 GB（用户 2026-12-18 实测 6.1GB）✗
     */
    private _pruneMessages(limit: number): number {
        const keep = Math.max(1, Math.floor(Number(limit) || 1));
        if (this.messages.length <= keep) return 0;
        const removed = this.messages.splice(
            0, this.messages.length - keep);
        for (const message of removed) {
            const row = this.rowNodes.get(message);
            if (row) row.remove();
            if (row) {
                this.navButtonOf.get(row)?.remove();
                this.navKeyOf.delete(row);
                // 别在 navRows / navMeta 里继续引用已裁剪的旧行 DOM ✓
                const navAt = this.navRows.indexOf(row);
                if (navAt >= 0) {
                    this.navRows.splice(navAt, 1);
                    this.navMeta.splice(navAt, 1);
                }
            }
        }
        // ★ 这些消息已经被裁掉（等于从会话里删了）→ 它们的图片缓存也要清 ✓
        //   不然长会话里图片缓存**只增不减** ✗（用户 2026-12-18 要求）
        if (removed.length) this.pruneImageCache();
        return removed.length;
    }

    /**
     * 在对话里追加一条「命令 / 系统」反馈（**不发给模型 / 不存盘** ✓）
     *
     * 用户 2026-12-19：用 `/` 执行 PI 命令（如 `/compress`）时，以前只有底部
     * 状态栏一行小字 → 对话区里看不到任何反馈，以为没生效。
     */
    private pushNotice(text: string, kind: string = 'info'): void {
        const value = String(text || '').trim();
        if (!value) return;
        const last = this.notices[this.notices.length - 1];
        if (last && last.text === value && last.kind === kind) return;
        const notice = { text: value, kind };
        this.notices.push(notice);
        if (this.notices.length > 20) this.notices.shift();
        this.log.classList.remove('empty');
        this.log.insertBefore(this.noticeRow(notice), this.log.firstChild);
        this.status.textContent = value;
        if (this.follow) this.log.scrollTop = 0;
        this.scheduleNav();
        this._updateScrollbar();
    }

    /** 一条「命令 / 系统」反馈行的 DOM */
    private noticeRow(notice: { text: string; kind: string }): HTMLElement {
        const row = document.createElement('div');
        // ★ 类名**不能**叫 `desk-pi-notice`（那是右上角 toast 的类：
        //   position:fixed + opacity:0，加 .on 才显示）→ 对话里那行
        //   会透明看不见 ✗（用户 2026-12-19）→ 用独立的 .desk-pi-note ✓
        row.className = `desk-pi-note ${notice.kind || 'info'}`;
        row.dataset.role = 'notice';
        const tag = document.createElement('span');
        tag.className = 'desk-pi-note-tag';
        tag.textContent = notice.kind === 'error' ? '失败'
            : (notice.kind === 'ok' ? '完成'
                : (notice.kind === 'warn' ? '提示' : '命令'));
        const body = document.createElement('span');
        body.className = 'desk-pi-note-text';
        body.textContent = notice.text;
        row.append(tag, body);
        return row;
    }

    /** 「压缩完成」反馈文案（带条数 / 上下文占比，用户 2026-12-19 ✓） */
    private compressDoneText(patch: Record<string, unknown>): string {
        const before = Number(patch.before || 0) || 0;
        const after = Number(patch.after || 0) || 0;
        const dropped = Number(patch.dropped || 0) || 0;
        const context = Number(patch.context || 0) || 0;
        const percent = Number(patch.percent || 0) || 0;
        const pieces: string[] = [];
        if (before > 0 && after > 0) {
            pieces.push(`${before} 条消息 → ${after} 条`
                + (dropped > 0 ? `（合并 ${dropped} 条成摘要）` : ''));
        } else if (dropped > 0) {
            pieces.push(`合并 ${dropped} 条消息成摘要`);
        }
        if (context > 0) {
            pieces.push(`上下文 ${context.toLocaleString()} tokens`
                + (percent > 0 ? ` · ${percent.toFixed(1)}%` : ''));
        } else if (percent > 0) {
            pieces.push(`上下文 ${percent.toFixed(1)}%`);
        }
        const note = String(patch.note || '').trim();
        const tail = pieces.join(' · ') || note || '更早的对话已合并成摘要';
        return `压缩完成：${tail}`;
    }

    /**
     * 把「正在压缩更早的对话…」那条占位行**改成结果**（完成 / 失败）
     *
     * 用户 2026-12-19：点「压缩 → 立即压缩」后，对话里一直挂着
     * 「命令 正在压缩更早的对话…」→ 看不出到底压完没有 ✗
     *
     * * `addIfMissing`：手动压缩（后端 `manual: true`）没找到占位也补一行 ✓；
     * * 自动压缩（到 60% 自己压，对话里本来就没有占位行）→ 只更新底部状态栏，
     *   **不往对话里塞行**（用户 2026-12-19：「这个作用不大」✓）。
     */
    private resolveCompressNotice(text: string, kind: string,
                                  addIfMissing: boolean = false): void {
        const value = String(text || '').trim();
        if (!value) return;
        // ★ 取**最早**那条（占位行最先推）→ 后面「正在压缩上下文…」那条不动 ✓
        const index = this.notices.findIndex(
            (item) => String(item.text || '').indexOf('正在压缩') >= 0);
        if (index < 0) {
            this.status.textContent = value;
            if (addIfMissing) this.pushNotice(value, kind);
            return;
        }
        const oldText = String(this.notices[index].text || '');
        this.notices[index] = { text: value, kind };
        this.log.querySelectorAll('.desk-pi-note').forEach((node) => {
            const body = node.querySelector('.desk-pi-note-text');
            if (!body || String(body.textContent || '') !== oldText) return;
            node.className = `desk-pi-note ${kind}`;
            const tag = node.querySelector('.desk-pi-note-tag');
            if (tag) tag.textContent = kind === 'error' ? '失败' : '完成';
            body.textContent = value;
        });
        this.status.textContent = value;
        this.scheduleNav();
        this._updateScrollbar();
    }

    /** 清掉对话里的命令反馈行（发新消息 / 关会话时 ✓）*/
    private clearNotices(): void {
        if (!this.notices.length) return;
        this.notices = [];
        this.log.querySelectorAll('.desk-pi-note')
            .forEach((node) => node.remove());
    }

    /** 追加一条消息行；超过上限时只删最旧的 DOM 行（不整页重建 ✓） */
    private _pushMessageRow(message: PiMessage): void {
        this.messages.push(message);
        if (this.messages.length > this.maxUiMessages) {
            const dropped = this._pruneMessages(this.pruneUiMessages);
            if (dropped > 0 && !this.streaming) this.scheduleNav();
        }
        this._removeStreamingArtifacts();
        this.log.classList.remove('empty');
        const row = message.role === 'user'
            ? this.userRow(message) : this.assistantRow(message);
        this.rowNodes.set(message, row);
        if (message === this.live) this.liveEl = row;
        // ★ column-reverse：新行放最前面 = 显示在最底部；不需要 scrollTop /
        //   scrollHeight（QtWebEngine 在 DOM 变动后强制布局会持续泄漏内存）✗
        this.log.insertBefore(row, this.log.firstChild);
        if (message.role === 'user') {
            this.follow = true;
            this.log.scrollTop = 0;
            this.scheduleNav();
            this._updateScrollbar();
        }
        this.jump.style.display = this.follow ? 'none' : '';
        if (!this.streaming) this.syncActiveNode();
    }

    /** 关闭会话时释放监听 / 定时器 / DOM ✓ */
    destroy(): void {
        // ★ 图片浏览器是挂在 body 上的遮罩 → 会话关掉要一起收 ✓
        try { closeImageViewer(); } catch { /* ignore */ }
        // ★ 图片 dataURL 缓存在页面销毁时全清（不然关掉的会话还占着内存 ✗）✓
        this.imageCache.clear();
        this.hideFiles();
        if (this.liveTimer !== undefined) {
            window.clearTimeout(this.liveTimer);
            this.liveTimer = undefined;
        }
        if (this.navTimer !== undefined) {
            window.clearTimeout(this.navTimer);
            this.navTimer = undefined;
        }
        if (this.navLockTimer !== undefined) {
            window.clearTimeout(this.navLockTimer);
            this.navLockTimer = undefined;
        }
        this._stopToolTimer();
        this._disarmSendWatchdog();
        if (this.draftTimer !== undefined) {
            window.clearTimeout(this.draftTimer);
            this.draftTimer = undefined;
        }
        if (this.fileTimer !== undefined) {
            window.clearTimeout(this.fileTimer);
            this.fileTimer = undefined;
        }
        if (this.resizeHandler) {
            window.removeEventListener('resize', this.resizeHandler);
            this.resizeHandler = null;
        }
        try { this.ratioObserver?.disconnect(); } catch { /* ignore */ }
        this.ratioObserver = null;
        if (this.ratioSyncFrame) {
            const host = (typeof window !== 'undefined' ? window : globalThis) as {
                cancelAnimationFrame?: (id: number) => void;
            };
            try { host.cancelAnimationFrame?.(this.ratioSyncFrame); } catch { /* ignore */ }
            this.ratioSyncFrame = 0;
        }
        this.messages.length = 0;
        this.notices = [];
        this.toolNodes = new WeakMap<PiTool, HTMLElement>();
        this.rowNodes = new WeakMap<PiMessage, HTMLElement>();
        this.element.remove();
    }

    /** 更新自定义滚动条滑块位置 / 显隐（只在用户滚动 / 结束 / 回填时读布局 ✓） */
    private _updateScrollbar(): void {
        // ★ 拖分隔线时跳过（这里读 scrollHeight = 强制布局 ✗）
        if (this.draggingComposer) return;
        const bar = this.scrollbar;
        const thumb = this.scrollThumb;
        if (!bar || !thumb) return;
        const sh = this.log.scrollHeight;
        const ch = this.log.clientHeight;
        const max = sh - ch;
        if (max <= 2 || ch <= 0) {
            bar.classList.remove('on');
            return;
        }
        const track = bar.clientHeight;
        if (track <= 0) return;
        bar.classList.add('on');
        const thumbH = Math.max(20, Math.round(track * ch / sh));
        const span = Math.max(1, track - thumbH);
        const offset = Math.min(max, Math.abs(this.log.scrollTop || 0));
        // scrollTop=0 是底部 → 滑块在最下面；往上翻（offset 变大）滑块往上走 ✓
        const top = Math.max(0, Math.min(span, (1 - offset / max) * span));
        thumb.style.height = `${thumbH}px`;
        thumb.style.transform = `translateY(${Math.round(top)}px)`;
    }

    /** 拖自定义滚动条（column-reverse：向上滚动 = scrollTop 变负）✓ */
    private _onScrollbarDown(event: PointerEvent): void {
        const bar = this.scrollbar;
        const thumb = this.scrollThumb;
        if (!bar || !thumb) return;
        event.preventDefault();
        const max = Math.max(0, this.log.scrollHeight - this.log.clientHeight);
        if (max <= 0) return;
        const track = bar.clientHeight || 1;
        const thumbH = thumb.offsetHeight || 20;
        const span = Math.max(1, track - thumbH);
        const barTop = bar.getBoundingClientRect().top;
        const startTop = this.log.scrollTop || 0;
        const onThumb = event.target === thumb;
        if (!onThumb) {
            // 点轨道：滑块中心移到点击位置（顶部=最旧，底部=最新）✓
            const local = event.clientY - barTop - thumbH / 2;
            const top = Math.max(0, Math.min(span, local));
            this.log.scrollTop = -((1 - top / span) * max);
            this._updateScrollbar();
            return;
        }
        const startY = event.clientY;
        bar.classList.add('drag');
        const onMove = (move: PointerEvent) => {
            const dy = move.clientY - startY;
            // 滑块往下拖 → 往底部（scrollTop 趋向 0，offset 减小）✓
            const nextOffset = (-startTop) - dy / span * max;
            this.log.scrollTop = -Math.max(0, Math.min(max, nextOffset));
            this._updateScrollbar();
        };
        const onUp = () => {
            bar.classList.remove('drag');
            window.removeEventListener('pointermove', onMove);
            window.removeEventListener('pointerup', onUp);
            window.removeEventListener('pointercancel', onUp);
        };
        window.addEventListener('pointermove', onMove);
        window.addEventListener('pointerup', onUp);
        window.addEventListener('pointercancel', onUp);
    }

    private lastRound(): PiMessage | null {
        for (let index = this.messages.length - 1; index >= 0; index -= 1) {
            if (this.messages[index].role === 'assistant') {
                return this.messages[index];
            }
        }
        return null;
    }

    private lastPendingTool(): PiTool | null {
        const round = this.lastRound();
        const tools = round?.tools || [];
        for (let index = tools.length - 1; index >= 0; index -= 1) {
            if (tools[index].content === undefined) return tools[index];
        }
        return null;
    }

    // ------------------------------------------------------------- 渲染
    private buildChips(): void {
        if (!this.chips) return;
        this.chips.textContent = '';
        const iconMode = this.options.iconChips === true;
        const chip = (label: string, title: string,
                      run: (button: HTMLButtonElement) => void,
                      disabled = false, icon = '') => {
            const button = document.createElement('button');
            button.className = iconMode ? 'desk-pi-chip icon' : 'desk-pi-chip';
            if (iconMode) {
                button.innerHTML = icon || label;
                button.setAttribute('aria-label', title);
            } else {
                button.textContent = label;
            }
            button.title = title;
            button.disabled = disabled;
            button.addEventListener('click', () => run(button));
            this.chips.appendChild(button);
            return button;
        };
        const configured = this.options.chips;
        const wanted = new Set<PiChipId>(configured || [
            'at', 'model', 'effort', 'permission', 'compress', 'usage', 'mic',
        ]);
        if (wanted.has('at')) {
            chip('@', p8T('引用当前文件（@文件）'), () => this.attachFile());
        }
        if (wanted.has('model')) {
            const modelText = this.model || p8T('未选择');
            chip(p8T('模型：{v1}', { v1: modelText }),
                iconMode ? modelText : p8T('选择模型 / 供应商'),
                () => this.pickModel(), false, CHIP_ICON_MODEL);
        }
        if (wanted.has('effort')) {
            const effortText = String(this.effort || '');
            chip(p8T('强度：{v1}', { v1: effortText }),
                iconMode ? effortText : p8T('推理强度'), () => {
                showMenuBelow(this._anchor(), EFFORTS.map((item) => ({
                    label: item.label,
                    run: () => {
                        this.effort = item.value;
                        this.buildChips();
                        this.saveOptions();
                    },
                })));
            }, false, CHIP_ICON_EFFORT);
        }
        if (wanted.has('permission')) {
            const permissionLabel = p8T(PERMISSIONS.find(
                (item) => item.value === this.permission)?.label
                || '完全访问（不询问）');
            chip(p8T('权限：{v1}', { v1: permissionLabel }),
                iconMode ? permissionLabel
                    : p8T('工具权限：完全访问 = 不询问（等同 pi 的 FullAccess）'), () => {
                showMenuBelow(this._anchor(), PERMISSIONS.map((item) => ({
                    label: p8T(item.label),
                    run: () => {
                        this.permission = item.value;
                        this.buildChips();
                        this.saveOptions();
                    },
                })));
            }, false, CHIP_ICON_PERMISSION);
        }
        // ★ 「压缩」按钮（用户 2026-11 要求：先确认它到底能不能用 ✓）
        //   以前只有「自动压缩：开/关」这一个开关，而且**不落盘**（要等下一句话
        //   才随 payload 存）→ 现在给小菜单：立即压缩 / 自动压缩（立刻存 ✓）
        const compressPct = Math.round(this.compressAt * 100);
        const compressState = this.compress
            ? p8T('：自动 {v1}%', { v1: compressPct }) : p8T('：关');
        if (wanted.has('compress')) {
            const compressStateText = this.compress
                ? p8T('自动 {v1}%', { v1: compressPct }) : p8T('关');
            chip(p8T('压缩') + compressState,
                iconMode ? compressStateText
                    : p8T('压缩上下文：立即压缩 / 自动压缩 / 压缩比例'), (button) => {
                showMenuBelow(button, [
                    { label: p8T('立即压缩上下文（把旧对话总结成摘要）'),
                      run: () => this.compressNow() },
                    { label: '', separator: true },
                    { label: `${this.compress ? '✓ ' : ''}`
                        + p8T('{v1}自动压缩（到 {v2}% 自动压）', {
                            v1: this.compress ? '✓ ' : '',
                            v2: compressPct,
                        }),
                      run: () => {
                          this.compress = !this.compress;
                          this.buildChips();
                          this.saveOptions();
                      } },
                    {
                        // ★ 用户 2026-12-25：压缩比例（50%~100%）→ 二三级菜单 ✓
                        label: p8T('压缩比例：{v1}%', { v1: compressPct }),
                        submenu: [
                            ...COMPRESS_AT_STEPS.map((value) => ({
                                label: `${value === this.compressAt ? '✓ ' : ''}`
                                    + `${Math.round(value * 100)}%`,
                                selected: value === this.compressAt,
                                run: () => this.setCompressAt(value),
                            })),
                            { label: '', separator: true },
                            { label: p8T('自定义…'),
                              run: () => this._promptCompressAt() },
                        ],
                    },
                ]);
            }, false, CHIP_ICON_COMPRESS);
        }
        if (wanted.has('usage')) {
            chip(p8T('用量'),
                iconMode ? p8T('用量')
                    : p8T('查看本次 / 今日 / 本月用量与月度预算'), () => {
                this.options.onCommand('pi_usage', {
                    action: 'summary', id: this.sessionId,
                });
                this.status.textContent = p8T('读取 PI 用量…');
            }, false, CHIP_ICON_USAGE);
        }
        if (wanted.has('mic')) {
            // 麦克风：浏览器语音需要额外服务 → 置灰（用户要求 ✓）
            chip('🎤', p8T('语音输入（本机未启用）'), () => undefined, true);
        }
    }

    /**
     * 更新「排队中」的消息列表（后端 `queue` 事件 / 会话 payload ✓）
     */
    setQueue(items: Array<Record<string, unknown>>): void {
        const rows: Array<{ text: string; mode: string;
                            attachments: Array<{ name: string; kind: string }> }> = [];
        for (const item of items || []) {
            if (!item || typeof item !== 'object') continue;
            const files: Array<{ name: string; kind: string }> = [];
            for (const raw of (item.attachments as unknown[] || [])) {
                if (!raw || typeof raw !== 'object') continue;
                const row = raw as Record<string, unknown>;
                files.push({ name: String(row.name || '附件'),
                             kind: String(row.kind || '') });
            }
            rows.push({ text: String(item.text || ''),
                        mode: String(item.mode || 'queue'),
                        attachments: files });
        }
        this.queueItems = rows;
        this.queueEditing = -1;
        this.renderQueueBar();
    }

    /** 队列操作（编辑 / 删除 / 清空 / 换发送方式 / 立即发送）✓ */
    private _queueCommand(action: string, index?: number,
                          extra: Record<string, unknown> = {}): void {
        this.options.onCommand('pi_queue_op', {
            id: this.sessionId,
            action,
            ...(typeof index === 'number' ? { index } : {}),
            ...extra,
        });
    }

    private _saveQueueEdit(index: number, value: string): void {
        const text = String(value ?? '').trim();
        const item = this.queueItems[index];
        if (!text && !(item && item.attachments.length)) {
            this.status.textContent = '排队消息不能为空';
            return;
        }
        this.queueEditing = -1;
        if (item) item.text = text;
        this.renderQueueBar();
        this._queueCommand('edit', index, { text });
        this.status.textContent = '正在修改排队消息…';
    }

    private _promoteQueueItem(index: number): void {
        this._queueCommand('now', index);
        this.status.textContent = '正在停止当前任务并立即发送这条排队消息…';
    }

    private _openQueueModeMenu(anchor: HTMLElement, index: number,
                               item: { mode: string;
                                       attachments: Array<unknown> }): void {
        const options: Array<[string, string, string]> = [
            ['queue', '排队发送', '等当前任务完全结束后再发送这条'],
            ['now', '立即发送', '停止当前任务，然后立即发送这条'],
            ['append', '追加发送',
                '把这条消息并入当前任务，大模型下一轮一起处理（带附件时不支持）'],
        ];
        showMenuBelow(anchor, options.map(([mode, label, title]) => ({
            label,
            title,
            selected: item.mode === mode,
            disabled: mode === 'append' && item.attachments.length > 0,
            run: () => {
                if (mode === 'now') {
                    this._promoteQueueItem(index);
                    return;
                }
                this._queueCommand('mode', index, { mode });
                this.status.textContent = `已改为${label}`;
            },
        })));
    }

    /** 画出「排队中」列表（空就藏起来 ✓） */
    private renderQueueBar(): void {
        const box = this.queueBar;
        if (!box) return;
        box.textContent = '';
        if (!this.queueItems.length) {
            this.queueEditing = -1;
            box.style.display = 'none';
            return;
        }
        box.style.display = '';
        const open = this.queueOpen !== false;
        box.classList.toggle('collapsed', !open);
        const head = document.createElement('div');
        head.className = 'desk-pi-queue-head';
        const toggle = document.createElement('button');
        toggle.type = 'button';
        toggle.className = 'desk-pi-queue-toggle';
        toggle.textContent = open ? '▾' : '▸';
        toggle.title = open ? '收起排队消息' : '展开排队消息';
        toggle.addEventListener('click', () => {
            this.queueOpen = !open;
            this.renderQueueBar();
        });
        const title = document.createElement('span');
        title.className = 'desk-pi-queue-title';
        title.textContent = `排队中 ${this.queueItems.length} 条消息`;
        title.title = '当前任务结束后按顺序自动发送；可编辑 / 删除 / 改发送方式';
        const clear = document.createElement('button');
        clear.type = 'button';
        clear.className = 'desk-pi-queue-clear';
        clear.textContent = '全部清除';
        clear.title = '清空所有排队消息（不发送）';
        clear.addEventListener('click', () => {
            this._queueCommand('clear');
            this.status.textContent = '已清空排队消息';
        });
        head.append(toggle, title, clear);
        box.appendChild(head);
        if (!open) return;
        const list = document.createElement('div');
        list.className = 'desk-pi-queue-list';
        box.appendChild(list);
        this.queueItems.forEach((item, index) => {
            const row = document.createElement('div');
            row.className = 'desk-pi-queue-item'
                + (index === 0 ? ' next' : '');
            const order = document.createElement('span');
            order.className = 'desk-pi-queue-order';
            order.textContent = String(index + 1);
            if (this.queueEditing === index) {
                const input = document.createElement('textarea');
                input.className = 'desk-pi-queue-edit';
                input.value = item.text || '';
                input.rows = 2;
                input.addEventListener('keydown', (event: any) => {
                    if (event.key === 'Enter' && !event.shiftKey) {
                        event.preventDefault();
                        this._saveQueueEdit(index, input.value);
                    } else if (event.key === 'Escape') {
                        event.preventDefault();
                        this.queueEditing = -1;
                        this.renderQueueBar();
                    }
                });
                const save = document.createElement('button');
                save.type = 'button';
                save.className = 'desk-pi-queue-now';
                save.textContent = '保存';
                save.title = '保存修改（Enter）';
                save.addEventListener('click', () =>
                    this._saveQueueEdit(index, input.value));
                const cancel = document.createElement('button');
                cancel.type = 'button';
                cancel.className = 'desk-pi-queue-icon';
                cancel.textContent = '✕';
                cancel.title = '取消修改（Esc）';
                cancel.addEventListener('click', () => {
                    this.queueEditing = -1;
                    this.renderQueueBar();
                });
                row.append(order, input, save, cancel);
                list.appendChild(row);
                return;
            }
            const main = document.createElement('div');
            main.className = 'desk-pi-queue-main';
            const text = document.createElement('span');
            text.className = 'desk-pi-queue-text';
            const oneLine = String(item.text || '').replace(/\s+/g, ' ');
            text.textContent = oneLine.length > 120
                ? `${oneLine.slice(0, 120)}…` : (oneLine || '（请看附件）');
            text.title = String(item.text || '');
            const meta = document.createElement('div');
            meta.className = 'desk-pi-queue-meta';
            const tag = document.createElement('button');
            tag.type = 'button';
            tag.className = 'desk-pi-queue-tag ' + item.mode;
            tag.textContent = item.mode === 'now' ? '立即'
                : (item.mode === 'append' ? '追加' : '排队');
            tag.title = (item.mode === 'now'
                ? '立即发送：先停下当前任务，随后马上发这条'
                : (item.mode === 'append'
                    ? '追加发送：优先于其它排队消息'
                    : '排队发送：上一个问题处理完再发这条'))
                + ' · 点击更换发送方式';
            tag.addEventListener('click', (event: any) => {
                event?.stopPropagation?.();
                this._openQueueModeMenu(tag, index, item);
            });
            meta.appendChild(tag);
            if (item.attachments.length) {
                const files = document.createElement('span');
                files.className = 'desk-pi-queue-files';
                files.textContent = `📎 ${item.attachments.length}`;
                files.title = item.attachments
                    .map((file) => file.name).join('、');
                meta.appendChild(files);
            }
            main.append(text, meta);
            const actions = document.createElement('div');
            actions.className = 'desk-pi-queue-actions';
            const edit = document.createElement('button');
            edit.type = 'button';
            edit.className = 'desk-pi-queue-icon';
            edit.textContent = '✎';
            edit.title = '编辑这条排队消息';
            edit.addEventListener('click', () => {
                this.queueEditing = index;
                this.renderQueueBar();
            });
            const remove = document.createElement('button');
            remove.type = 'button';
            remove.className = 'desk-pi-queue-icon danger';
            remove.textContent = '🗑';
            remove.title = '删除这条排队消息';
            remove.addEventListener('click', () => {
                this._queueCommand('remove', index);
                this.status.textContent = '已删除排队消息';
            });
            const now = document.createElement('button');
            now.type = 'button';
            now.className = 'desk-pi-queue-now';
            now.textContent = '立即发送';
            const kbd = document.createElement('kbd');
            kbd.textContent = 'Enter';
            now.appendChild(kbd);
            now.title = '立即发送这条排队消息（先停止当前任务）';
            now.addEventListener('click', () =>
                this._promoteQueueItem(index));
            actions.append(edit, remove, now);
            row.append(order, main, actions);
            if (index === 0) row.title = '下一条（当前任务结束后就发它）';
            list.appendChild(row);
        });
        if (this.queueEditing >= 0) {
            const edit = list.querySelector(
                '.desk-pi-queue-edit') as HTMLTextAreaElement | null;
            try { edit?.focus?.(); } catch { /* stub / 无焦点 */ }
        }
    }

    /**
     * 设「自动压缩比例」（0.5~1.0 = 50%~100%，超出夹住）✓ 用户 2026-12-25
     */
    setCompressAt(value: number): void {
        const next = clampCompressAt(value, this.compressAt);
        if (next === this.compressAt) return;
        this.compressAt = next;
        this.buildChips();
        this.saveOptions();
        this.status.textContent =
            `自动压缩比例：${Math.round(next * 100)}%（到时自动压缩旧对话）`;
    }

    /** 「自定义…」：手输 50~100 的百分数 ✓ */
    private _promptCompressAt(): void {
        const current = Math.round(this.compressAt * 100);
        const answer = window.prompt(
            p8T('自动压缩比例（50–100，%）：'), String(current));
        if (answer === null) return;
        const value = Number(String(answer).replace(/[^0-9.]/g, ''));
        if (!Number.isFinite(value) || value <= 0) {
            this.status.textContent = '压缩比例要填 50~100 的数字';
            return;
        }
        this.setCompressAt(value > 1 ? value / 100 : value);
    }

    /** 立即压缩上下文（「压缩」按钮 / 输入框 `/compress` ✓） */
    private compressNow(): void {
        this.options.onCommand('pi_compress', { id: this.sessionId });
        this.status.textContent = '正在压缩更早的对话…';
    }

    /** 选项改了立刻存后端（模型 / 强度 / 权限 / 自动压缩）✓ */
    private saveOptions(): void {
        this.options.onCommand('pi_option', {
            id: this.sessionId,
            options: {
                model: this.model, effort: this.effort,
                permission: this.permission, compress: this.compress,
                compress_at: this.compressAt,
            },
        });
    }

    /** 后端回了 `pi_options`（别处改了选项 / 自己刚存完）→ 只更新 chip ✓ */
    /** 后端 `pi_usage` 补丁：展示用量汇总与月度预算设置（D2）✓ */
    applyUsageSummary(patch: Record<string, unknown>): void {
        const action = String(patch.action || 'summary');
        const summary = (patch.summary && typeof patch.summary === 'object'
            ? patch.summary : patch) as Record<string, unknown>;
        const totals = (summary.totals || {}) as Record<string, unknown>;
        const budget = (summary.budget || patch.budget || {}) as
            Record<string, unknown>;
        const panel = this._ensureUsagePanel();
        panel.textContent = '';
        panel.style.display = 'block';
        const head = document.createElement('div');
        head.className = 'desk-pi-usage-head';
        const title = document.createElement('span');
        const period = String(patch.period || summary.period || 'month');
        const periodLabel = period === 'today' ? '今日'
            : (period === 'all' ? '全部' : '本月');
        title.textContent = `PI 用量 · ${periodLabel}`;
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-pi-chip';
        close.textContent = '关闭';
        close.addEventListener('click', () => {
            panel.style.display = 'none';
        });
        head.append(title, close);
        panel.appendChild(head);

        const line = document.createElement('div');
        line.className = 'desk-pi-usage-line';
        const calls = Number(totals.calls || 0) || 0;
        const prompt = Number(totals.prompt || 0) || 0;
        const completion = Number(totals.completion || 0) || 0;
        const cached = Number(totals.cached || 0) || 0;
        const cost = Number(totals.cost || 0) || 0;
        line.textContent = `${calls} 次调用 · 输入 ${prompt.toLocaleString()}`
            + ` · 输出 ${completion.toLocaleString()}`
            + ` · 缓存 ${cached.toLocaleString()} · ${fmtCost(cost)}`;
        panel.appendChild(line);

        const budgetLine = document.createElement('div');
        budgetLine.className = 'desk-pi-usage-line';
        const costLimit = Number(budget.cost_limit || 0) || 0;
        const tokenLimit = Number(budget.token_limit || 0) || 0;
        const spentCost = Number(budget.spent_cost || 0) || 0;
        const spentTokens = Number(budget.spent_tokens || 0) || 0;
        const parts = [`预算：本月已用 ${fmtCost(spentCost)}`,
            `${spentTokens.toLocaleString()} tok`];
        if (costLimit > 0) parts.push(`费用上限 ${fmtCost(costLimit)}`);
        if (tokenLimit > 0) parts.push(`token 上限 ${tokenLimit.toLocaleString()}`);
        if (budget.blocked) parts.push('⚠ 已超预算');
        budgetLine.textContent = parts.join(' · ');
        if (budget.blocked) budgetLine.classList.add('over');
        panel.appendChild(budgetLine);

        const groups = document.createElement('div');
        groups.className = 'desk-pi-usage-groups';
        const addGroup = (label: string, data: unknown, limit = 5): void => {
            const rows = Object.entries(
                (data && typeof data === 'object' ? data : {}) as
                    Record<string, Record<string, unknown>>);
            if (!rows.length) return;
            const block = document.createElement('div');
            block.className = 'desk-pi-usage-group';
            const headText = document.createElement('b');
            headText.textContent = label;
            block.appendChild(headText);
            for (const [name, value] of rows.slice(0, limit)) {
                const row = document.createElement('div');
                row.className = 'desk-pi-usage-row';
                const n = Number(value.calls || 0) || 0;
                const c = Number(value.cost || 0) || 0;
                const t = Number(value.total || 0) || 0;
                row.textContent = `${name} · ${n} 次 · ${t.toLocaleString()} tok`
                    + ` · ${fmtCost(c)}`;
                block.appendChild(row);
            }
            groups.appendChild(block);
        };
        addGroup('按模型', summary.by_model, 8);
        addGroup('按会话', summary.by_session, 5);
        addGroup('按 run', summary.by_run, 5);
        panel.appendChild(groups);

        const controls = document.createElement('div');
        controls.className = 'desk-pi-usage-budget';
        const costInput = document.createElement('input');
        costInput.type = 'number';
        costInput.min = '0';
        costInput.step = '0.01';
        costInput.value = String(costLimit || 0);
        costInput.title = '月度费用上限（USD；0 = 不限制）';
        const tokenInput = document.createElement('input');
        tokenInput.type = 'number';
        tokenInput.min = '0';
        tokenInput.step = '1000';
        tokenInput.value = String(tokenLimit || 0);
        tokenInput.title = '月度 token 上限（0 = 不限制）';
        const costLabel = document.createElement('label');
        costLabel.textContent = '月度费用上限 $';
        costLabel.appendChild(costInput);
        const tokenLabel = document.createElement('label');
        tokenLabel.textContent = 'token 上限 ';
        tokenLabel.appendChild(tokenInput);
        const saveBudget = document.createElement('button');
        saveBudget.type = 'button';
        saveBudget.className = 'desk-pi-chip';
        saveBudget.textContent = '保存预算';
        saveBudget.addEventListener('click', () => {
            this.options.onCommand('pi_usage', {
                action: 'set_budget', id: this.sessionId,
                cost: Number(costInput.value || 0),
                tokens: Number(tokenInput.value || 0),
            });
            this.status.textContent = '保存 PI 月度预算…';
        });
        const clear = document.createElement('button');
        clear.type = 'button';
        clear.className = 'desk-pi-chip';
        clear.textContent = '清空统计';
        clear.addEventListener('click', () => {
            if (!window.confirm(p8T('清空全部 PI 用量统计？'))) return;
            this.options.onCommand('pi_usage', {
                action: 'clear', id: this.sessionId,
            });
        });
        controls.append(costLabel, tokenLabel, saveBudget, clear);
        panel.appendChild(controls);
        if (action === 'set_budget') {
            this.status.textContent = '已保存 PI 月度预算';
        } else if (action === 'clear') {
            this.status.textContent = '已清空 PI 用量统计';
        } else {
            this.status.textContent = budget.blocked
                ? 'PI 用量已读取（已超月度预算，付费请求将被拦截）'
                : 'PI 用量已读取';
        }
    }

    private _ensureUsagePanel(): HTMLDivElement {
        if (this.usagePanel) return this.usagePanel;
        const panel = document.createElement('div');
        panel.className = 'desk-pi-usage-panel';
        panel.style.display = 'none';
        (this.composer || this.element).appendChild(panel);
        this.usagePanel = panel;
        return panel;
    }

    /** 后端 `pi_undo` 补丁：记录可重做 ids 并刷新操作按钮 ✓ */
    applyUndo(patch: Record<string, unknown>): void {
        const action = String(patch.action || 'undo');
        const redo = Array.isArray(patch.redo)
            ? patch.redo.map((item) => String(item || ''))
                .filter((item) => !!item)
            : [];
        if (action === 'undo' && redo.length) {
            this.lastUndo = { sessionId: this.sessionId, redo };
        } else if (action === 'redo') {
            this.lastUndo = null;
        }
        const count = Number(patch.undone || 0) || 0;
        this.status.textContent = action === 'redo'
            ? `已重做 ${count} 个文件修改`
            : (count ? `已撤销 ${count} 个文件修改` : '没有可撤销的文件修改');
        this.render();
    }

    applyOptions(options: Record<string, unknown>): void {
        if (!options || typeof options !== 'object') return;
        if (options.effort) this.effort = String(options.effort);
        if (options.permission) this.permission = String(options.permission);
        if (options.compress !== undefined) {
            this.compress = options.compress === true;
        }
        if (options.compress_at !== undefined) {
            this.compressAt = clampCompressAt(options.compress_at,
                this.compressAt);
        }
        if (options.model) this.model = String(options.model);
        this.buildChips();
    }

    private pickModel(): void {
        const items: MenuItem[] = [];
        const providers = this.providers || [];
        const saved = (this.modelsData.providers || {}) as Record<
            string, Record<string, unknown>>;
        for (const provider of providers) {
            const id = String(provider.id || '');
            const label = String(provider.label || id);
            const record = saved[id] || {};
            const models = (record.models as string[] | undefined)
                || (provider.models as string[] | undefined) || [];
            const configured = !!record.apiKey
                || provider.kind === 'local' || provider.configured === true;
            items.push({
                label: `${label}${configured ? '' : '（未配置 Key）'}`,
                disabled: !models.length,
                run: () => {
                    if (!models.length) {
                        this.options.onCommand('pi_models', {});
                        this.options.onToast?.('info',
                            '这个供应商还没有模型：点左下「模型」添加');
                        return;
                    }
                    showMenuBelow(this._anchor(), models.slice(0, 40).map(
                        (model) => ({
                            label: model,
                            run: () => {
                                this.model = model;
                                this.buildChips();
                                this.options.onCommand('pi_option', {
                                    id: this.sessionId,
                                    options: { model, provider: id },
                                });
                            },
                        })));
                },
            });
        }
        items.push({ label: '', separator: true });
        items.push({ label: '管理供应商 / API Key…', run: () =>
            this.options.onCommand('pi_models', {}) });
        showMenuBelow(this._anchor(), items);
    }

    /** 整体重画（打开会话 / 新增用户消息 / 结束时 ✓） */
    private render(): void {
        this.log.textContent = '';
        this.rowNodes = new WeakMap<PiMessage, HTMLElement>();
        this.log.classList.toggle('empty', !this.messages.length);
        this.navRows = [];
        if (!this.messages.length) {
            // ★ 新会话先显示「初始化界面」（同一套欢迎样式，标题 + 建议 ✓）
            const empty = document.createElement('div');
            empty.className = 'desk-pi-empty desk-pi-welcome-inline';
            const title = document.createElement('div');
            title.className = 'desk-pi-welcome-title';
            title.innerHTML = 'PI 助手'
                + '<span class="desk-pi-welcome-sub">用简单的话讲清楚。'
                + '</span>';
            const hint = document.createElement('div');
            hint.className = 'desk-pi-welcome-hint';
            hint.textContent = '直接说需求：读代码 / 改文件 / 跑命令 / 查指标；'
                + 'Enter 发送，Shift+Enter 换行。';
            const chips = document.createElement('div');
            chips.className = 'desk-pi-welcome-suggestions';
            for (const text of ['读一下这个文件，指出问题',
                                '帮我改一个指标',
                                '跑一下测试']) {
                const chip = document.createElement('button');
                chip.className = 'desk-pi-welcome-chip';
                chip.textContent = text;
                chip.addEventListener('click', () => {
                    this.input.value = text;
                    this.input.focus();
                });
                chips.appendChild(chip);
            }
            empty.append(title, hint, chips);
            this.log.appendChild(empty);
        }
        let blocks: HTMLElement | null = null;
        for (const message of this.messages) {
            if (message.role === 'user') {
                // column-reverse：insertBefore(firstChild) 保持时间正序（旧上/新下）✓
                const userEl = this.userRow(message);
                this.rowNodes.set(message, userEl);
                this.log.insertBefore(userEl, this.log.firstChild);
                blocks = null;
                continue;
            }
            if (message.role === 'tool') {
                // 历史里的工具结果（后端单独一行）→ 填进上一轮那张卡 ✓
                const filled = this.fillToolCard(blocks, {
                    name: message.name || 'tool',
                    args: String(message.args || ''),
                    content: message.content,
                    elapsed: Number(message.elapsed || 0),
                });
                if (!filled) {
                    const card = this.toolCard({
                        name: message.name || 'tool',
                        args: String(message.args || ''),
                        content: message.content,
                        elapsed: Number(message.elapsed || 0),
                    });
                    if (blocks) blocks.appendChild(card);
                    else {
                        this.rowNodes.set(message, card);
                        this.log.insertBefore(
                            card, this.log.firstChild);
                    }
                }
                continue;
            }
            const row = this.assistantRow(message);
            this.rowNodes.set(message, row);
            if (message === this.live) this.liveEl = row;
            blocks = row.querySelector('.desk-pi-blocks') as HTMLElement | null;
            this.log.insertBefore(row, this.log.firstChild);
        }
        // ★ 命令 / 系统反馈行也要重画（render 会把 log 清空 ✓）
        for (const notice of this.notices) {
            this.log.insertBefore(this.noticeRow(notice), this.log.firstChild);
        }
        if (this.streaming && !this.live) {
            const cursor = document.createElement('span');
            cursor.className = 'desk-pi-cursor';
            cursor.textContent = '▍';
            this.log.insertBefore(cursor, this.log.firstChild);
        }
        this.renderMeter();
        this.scheduleNav();
        this._updateScrollbar();
    }

    /**
     * 流式更新（**节流**）：一帧最多画一次，且结构没变时只改文字 ✓
     *
     * 用户 2026-11：「大模型在执行命令时整个界面卡着不动」—— 以前每个 delta
     * 都 `paintRound()` 整轮重建（含超长工具输出的 `<pre>` + 整段 markdown）
     * → 渲染进程打满。现在 delta 只登记，到点再画一次 ✓
     */
    private refreshLive(): void {
        const now = Date.now();
        const wait = Math.max(0, this.streamPaintMs - (now - this.liveAt));
        if (wait <= 0) {
            if (this.liveTimer !== undefined) {
                window.clearTimeout(this.liveTimer);
                this.liveTimer = undefined;
            }
            this.paintLive();
            return;
        }
        if (this.liveTimer !== undefined) return;      // 已经排上了 ✓
        this.liveTimer = window.setTimeout(() => {
            this.liveTimer = undefined;
            this.paintLive();
        }, wait);
    }

    /** 真画一次 live 轮（**结构没变就只改正文 / 统计** ✓） */
    private paintLive(): void {
        this.liveAt = Date.now();
        const round = this.live;
        const el = this.liveEl;
        if (!round || !el || !el.isConnected) {
            this.render();
            this.scrollToEnd();
            return;
        }
        // ★ 增量更新：不再整轮重建 row / 工具卡（结构变化也只补节点）✓
        this.patchRound(el, round);
        // ★ 流式期间不再每 80ms 读 scrollHeight / 改 scrollTop / 重排导航：
        //   column-reverse 会自动贴在底部；强制布局 + 变动 DOM 在 QtWebEngine
        //   里每条滚动/布局都会泄漏数百 KB（用户长任务 3.5GB 实测）✗
        this.jump.style.display = this.follow ? 'none' : '';
    }

    /**
     * 增量更新 live 行：结构变化（思考 / 工具卡 / 正文 / 页脚）只补对应节点，
     * 绝不整行清空重建；流式正文用 Text 节点原地改 data（不再每 80ms 跑
     * markdown innerHTML —— QtWebEngine 反复销毁 DOM 也会累积内存）✓
     */
    private patchRound(el: HTMLElement, message: PiMessage): void {
        const blocks = el.querySelector('.desk-pi-blocks') as HTMLElement | null;
        if (!blocks) {
            this.paintRound(el, message);
            return;
        }
        const isLive = message === this.live;
        const streamingNow = isLive && this.streaming;
        const content = String(message.content || '');

        // 1) 思考折叠卡：没有才创建，有就只更新正文 / 预览 ✓
        const think = String(message.thinking || '');
        if (think) {
            let box = blocks.querySelector('.desk-pi-fold.think') as
                HTMLElement | null;
            if (!box) {
                box = this.fold({
                    title: '思考', seconds: message.seconds,
                    text: think, kind: 'think', open: false,
                    limit: this.thinkingMaxChars,
                });
                blocks.insertBefore(box, blocks.firstChild);
            }
            const pre = box.querySelector('.desk-pi-fold-body') as
                HTMLElement | null;
            if (pre) {
                const nextThink = think.slice(0, this.thinkingMaxChars);
                const node = pre.firstChild;
                if (node && node.nodeType === 3) {
                    const textNode = node as Text;
                    if (textNode.data !== nextThink) textNode.data = nextThink;
                } else if (pre.textContent !== nextThink) {
                    pre.textContent = nextThink;
                }
            }
            const preview = box.querySelector('.desk-pi-fold-preview') as
                HTMLElement | null;
            if (preview) {
                const text = think.replace(/\s+/g, ' ').slice(0, 160);
                if (preview.textContent !== text) preview.textContent = text;
            }
        }

        // 2) 工具卡：新工具才建卡；结果回来只在原卡上改文字 / 状态 ✓
        const footer = el.querySelector('.desk-pi-usage') as
            HTMLElement | null;
        for (const tool of message.tools || []) {
            let card = this.toolNodes.get(tool);
            if (!card) {
                card = this.toolCard(tool);
                this.toolNodes.set(tool, card);
                const bodyBefore = blocks.querySelector('.desk-pi-msg-body');
                blocks.insertBefore(card, bodyBefore || null);
            }
            this._refreshToolCard(card, tool);
        }

        // 3) 正文：流式用单个 Text 节点更新；收尾 / 历史才走 markdown ✓
        let body = blocks.querySelector('.desk-pi-msg-body') as
            HTMLElement | null;
        if (content) {
            if (!body) {
                body = document.createElement('div');
                body.className = 'desk-pi-msg-body';
                if (footer) el.insertBefore(body, footer);
                else blocks.appendChild(body);
                if (streamingNow) {
                    body.classList.add('streaming');
                    body.textContent = content;
                    body.dataset.md = '';
                } else if (content.length > 40000) {
                    body.textContent = content;
                    body.dataset.md = '';
                } else {
                    body.innerHTML = this.markdown(content);
                    body.dataset.md = '1';
                }
                this.liveBodyContent = content;
            } else if (content !== this.liveBodyContent
                    || body.classList.contains('streaming') !== streamingNow
                    // ★ 用户 2026-12-25：收尾时必须**已经**是 markdown ——
                    //   还停在流式纯文本（`dataset.md !== '1'`）就一定要重渲染 ✓
                    || (!streamingNow && body.dataset.md !== '1')) {
                if (streamingNow) {
                    body.classList.add('streaming');
                    body.dataset.md = '';
                    if (body.childNodes.length === 1
                            && body.firstChild?.nodeType === 3) {
                        const textNode = body.firstChild as Text;
                        if (textNode.data !== content) textNode.data = content;
                    } else {
                        body.textContent = content;
                    }
                } else {
                    body.classList.remove('streaming');
                    if (content.length > 40000) {
                        body.textContent = content;
                        body.dataset.md = '';
                    } else {
                        body.innerHTML = this.markdown(content);
                        body.dataset.md = '1';
                    }
                }
                this.liveBodyContent = content;
            }
        } else if (isLive) {
            this.liveBodyContent = '';
        }

        // 4) 页脚（用量 + 复制）：只建一次；用量文本原地更新 ✓
        const usage = usageText(message.usage);
        if (usage || content) {
            if (!footer) {
                const foot = document.createElement('div');
                foot.className = 'desk-pi-usage';
                if (usage) {
                    const text = document.createElement('span');
                    text.textContent = usage;
                    foot.appendChild(text);
                }
                if (content) {
                    const copy = document.createElement('button');
                    copy.className = 'desk-pi-link desk-pi-copy-answer';
                    copy.textContent = '复制';
                    copy.title = '复制这条回答';
                    copy.addEventListener('click', () => {
                        copyText(message.content, this._send).then(() => {
                            copy.textContent = '已复制';
                            window.setTimeout(() => {
                                copy.textContent = '复制';
                            }, 1500);
                        });
                    });
                    foot.appendChild(copy);
                }
                el.appendChild(foot);
            } else if (usage) {
                const textSpan = footer.querySelector('span');
                if (textSpan && textSpan.textContent !== usage) {
                    textSpan.textContent = usage;
                } else if (!textSpan) {
                    const text = document.createElement('span');
                    text.textContent = usage;
                    footer.insertBefore(text, footer.firstChild);
                }
            }
        }

        // 5) 「N 个文件已更改」卡片：增量重绘时**补画**（paintRound 才画 →
        //    以前一次增量重绘就把卡片丢了 / 干脆没画 ✗ 用户 2026-12-18）
        this._ensureFilesCard(el, message);
        this.patchStats(el, message);
    }

    /** 这一行缺「N 个文件已更改」卡片就补上（已有就按需更新）✓ */
    private _ensureFilesCard(el: HTMLElement, message: PiMessage): void {
        const files = message.files || [];
        const blocks = el.querySelector('.desk-pi-blocks') as
            HTMLElement | null;
        const existing = el.querySelector('.desk-pi-files-changed') as
            HTMLElement | null;
        if (!files.length) {
            if (existing) existing.remove();
            return;
        }
        if (!blocks) {
            this.paintRound(el, message);
            return;
        }
        if (existing) return;       // 已经有了（内容按 files 签名变才重建）
        const card = this.fileChangesCard(files);
        const footer = blocks.querySelector('.desk-pi-usage');
        if (footer) blocks.insertBefore(card, footer);
        else blocks.appendChild(card);
    }

    /** 只更新「↓token / t/s」小节点（原地改文字，不 replaceWith 创建新节点）✓ */
    private patchStats(el: HTMLElement, message: PiMessage): void {
        const old = el.querySelector('.desk-pi-stream-stats') as
            HTMLElement | null;
        if (!old) return;
        const chars = (message.content || '').length
            + (message.thinking || '').length;
        const est = Math.round(chars / 4);
        const seconds = (Date.now() - this.startedAt) / 1000;
        const tps = seconds >= 1 ? (chars / 4) / seconds : 0;
        const text = est > 0 ? `↓${est}` : '';
        const badge = old.querySelector('.desk-pi-tps') as HTMLElement | null;
        if (!badge && tps > 0) {
            old.textContent = text;
            const node = document.createElement('i');
            node.className = 'desk-pi-tps';
            node.textContent = `${tps.toFixed(1)} t/s`;
            node.dataset.tier = tps >= 50 ? 'fast'
                : (tps >= 30 ? 'ok' : (tps >= 15 ? 'meh' : 'slow'));
            old.appendChild(node);
            return;
        }
        if (badge) {
            const first = old.firstChild;
            if (first && first.nodeType === 3) {
                const data = first as Text;
                if (data.data !== text) data.data = text;
            } else {
                old.insertBefore(document.createTextNode(text), badge);
            }
            const nextTps = tps > 0 ? `${tps.toFixed(1)} t/s` : '';
            if (badge.textContent !== nextTps) badge.textContent = nextTps;
            badge.dataset.tier = tps >= 50 ? 'fast'
                : (tps >= 30 ? 'ok' : (tps >= 15 ? 'meh' : 'slow'));
        } else if (old.textContent !== text) {
            old.textContent = text;
        }
    }

    /** 原地刷新一张工具卡（执行中 → 完成 / 时间 / 预览 / 错误样式）✓ */
    private _refreshToolCard(card: HTMLElement, tool: PiTool): void {
        const running = tool.content === undefined;
        const startedAt = Number(tool.startedAt || 0);
        const runningSec = running && startedAt > 0
            ? Math.max(0, Math.floor((Date.now() - startedAt) / 1000)) : 0;
        const text = running
            ? (runningSec > 0 ? `（执行中… 已用 ${runningSec}s）`
                              : '（执行中…）')
            : (String(tool.content || '').slice(0, this.toolResultMaxChars)
               || '（无输出）');
        const boxBody = card.querySelector('.desk-pi-fold-body') as
            HTMLElement | null;
        if (boxBody) {
            let textNode: Text | null = null;
            for (const node of Array.from(boxBody.childNodes)) {
                if (node.nodeType === 3) { textNode = node as Text; break; }
            }
            if (!textNode) {
                textNode = document.createTextNode(text);
                boxBody.appendChild(textNode);
            } else if (textNode.data !== text) {
                textNode.data = text;
            }
        }
        const failed = !running
            && (/^错误[：:]/.test(text.trim())
                || text.includes('Traceback (most recent call last)'));
        card.classList.toggle('running', running);
        card.classList.toggle('error', failed);
        card.dataset.pending = running ? '1' : '0';
        const preview = card.querySelector('.desk-pi-fold-preview') as
            HTMLElement | null;
        if (preview) {
            const next = toolPreview(tool);
            if (preview.textContent !== next) preview.textContent = next;
        }
        // ★ 所有工具卡都带时间：完成用后端实测 elapsed（即使很快也至少
        //   0.001s）；执行中先用 startedAt 计时，完成时再换实测值 ✓
        const resolved = tool.elapsed !== undefined && tool.elapsed !== null
            && Number.isFinite(Number(tool.elapsed));
        const seconds = resolved
            ? Number(tool.elapsed)
            : (running && startedAt > 0
                ? Math.max(0, (Date.now() - startedAt) / 1000) : NaN);
        if (Number.isFinite(seconds)) {
            let sec = card.querySelector('.desk-pi-fold-seconds') as
                HTMLElement | null;
            if (!sec) {
                sec = document.createElement('span');
                sec.className = 'desk-pi-fold-seconds';
                const head = card.querySelector('.desk-pi-fold-head');
                const arrow = head?.querySelector('.desk-pi-fold-arrow') || null;
                head?.insertBefore(sec, arrow);
            }
            const stamp = fmtSeconds(seconds);
            if (sec.textContent !== stamp) sec.textContent = stamp;
        }
    }

    /** 停止执行中计时器 ✓ */
    private _stopToolTimer(): void {
        if (this.toolTimer !== undefined) {
            window.clearInterval(this.toolTimer);
            this.toolTimer = undefined;
        }
    }

    /** 是否有工具正在执行（content === undefined）✓ */
    private _hasRunningTool(): boolean {
        return !!(this.live && (this.live.tools || []).some(
            (tool) => tool.content === undefined));
    }

    /** 按需启动 / 停止每秒刷新的执行中计时器 ✓ */
    private _syncToolTimer(): void {
        if (!this._hasRunningTool()) {
            this._stopToolTimer();
            return;
        }
        if (this.toolTimer !== undefined) return;
        this.toolTimer = window.setInterval(() => {
            if (!this._hasRunningTool()) {
                this._stopToolTimer();
                return;
            }
            for (const tool of this.live?.tools || []) {
                if (tool.content !== undefined) continue;
                const card = this.toolNodes.get(tool);
                if (card && card.isConnected) this._refreshToolCard(card, tool);
            }
        }, 1000);
    }

    /** 流式统计节点（↓输出 token 数 + 速度）✓ */
    private streamStats(message: PiMessage): HTMLElement {
        const stats = document.createElement('span');
        stats.className = 'desk-pi-stream-stats';
        const chars = (message.content || '').length
            + (message.thinking || '').length;
        const est = Math.round(chars / 4);
        const seconds = (Date.now() - this.startedAt) / 1000;
        const tps = seconds >= 1 ? (chars / 4) / seconds : 0;
        stats.textContent = est > 0 ? `↓${est}` : '';
        if (tps > 0) {
            const badge = document.createElement('i');
            badge.className = 'desk-pi-tps';
            badge.textContent = `${tps.toFixed(1)} t/s`;
            badge.dataset.tier = tps >= 50 ? 'fast'
                : (tps >= 30 ? 'ok' : (tps >= 15 ? 'meh' : 'slow'));
            stats.appendChild(badge);
        }
        return stats;
    }

    private userRow(message: PiMessage): HTMLElement {
        const row = document.createElement('div');
        row.className = 'desk-pi-msg user';
        row.dataset.role = 'user';
        const bubble = document.createElement('div');
        bubble.className = 'desk-pi-bubble';
        bubble.textContent = message.content;
        row.appendChild(bubble);
        // ★ 附件：图片缩略图（点一下新窗口看大图）/ 文本文件名 ✓
        if (message.attachments && message.attachments.length) {
            const box = document.createElement('div');
            box.className = 'desk-pi-attach-list';
            const messageImages = imageEntriesOf(message.attachments);
            message.attachments.forEach((item, index) => {
                const node = document.createElement('div');
                node.className = `desk-pi-attach-item ${item.kind}`;
                if (item.kind === 'image' && item.data) {
                    const img = document.createElement('img');
                    // ★ 历史图片 `data` 是裸 base64 → attachmentImage 补 dataURL ✓
                    img.src = this.attachmentImage(item);
                    img.alt = item.name;
                    img.title = `${item.name} · 点击看大图`;
                    img.addEventListener('click', () => {
                        const start = imageIndexOf(message.attachments, index);
                        openImageViewer(messageImages, start < 0 ? 0 : start, {});
                    });
                    node.appendChild(img);
                }
                const name = document.createElement('span');
                name.textContent = item.name;
                node.appendChild(name);
                box.appendChild(node);
            });
            row.appendChild(box);
        }
        // 悬浮「复制」（对齐 pi ✓）
        const tools = document.createElement('div');
        tools.className = 'desk-pi-row-actions';
        const copy = document.createElement('button');
        copy.className = 'desk-pi-link';
        copy.textContent = '复制';
        copy.addEventListener('click', () => {
            copyText(message.content, this._send).then(() => {
                copy.textContent = '已复制';
                window.setTimeout(() => {
                    copy.textContent = '复制';
                }, 1500);
            });
        });
        tools.appendChild(copy);
        row.appendChild(tools);
        return row;
    }

    private assistantRow(message: PiMessage): HTMLElement {
        const row = document.createElement('div');
        row.className = 'desk-pi-round'
            + (message === this.live ? ' live' : '');
        row.dataset.role = 'assistant';
        this.paintRound(row, message);
        return row;
    }

    /** 画一轮：模型标签 → 思考卡 → 工具卡 → 正文 → 用量 + 复制 ✓ */
    private paintRound(row: HTMLElement, message: PiMessage): void {
        row.textContent = '';

        const meta = document.createElement('div');
        meta.className = 'desk-pi-msg-meta';
        const label = document.createElement('span');
        label.textContent = String(message.model || this.model || 'PI');
        meta.appendChild(label);
        if (message === this.live && this.streaming) {
            meta.appendChild(this.streamStats(message));
        }
        meta.appendChild(this.roundActions(message));
        row.appendChild(meta);

        const blocks = document.createElement('div');
        blocks.className = 'desk-pi-blocks';
        row.appendChild(blocks);

        if (message.thinking) {
            blocks.appendChild(this.fold({
                title: '思考',
                seconds: message.seconds,
                text: message.thinking,
                kind: 'think',
                open: false,
                limit: this.thinkingMaxChars,
            }));
        }
        // ★ 顺序（用户 2026-11-12 要求）：**思考 → 工具卡 → 结论在最后**
        //   以前是「思考 → 结论 → 工具卡」，看起来结论跑到了动作前面 ✗
        for (const tool of message.tools || []) {
            let card = this.toolNodes.get(tool);
            if (!card) {
                card = this.toolCard(tool);
                this.toolNodes.set(tool, card);
            }
            blocks.appendChild(card);
        }
        if (message.content) {
            const body = document.createElement('div');
            body.className = 'desk-pi-msg-body';
            const streamingNow = message === this.live && this.streaming;
            if (streamingNow) {
                body.classList.add('streaming');
                body.textContent = message.content;
                body.dataset.md = '';
            } else if (String(message.content).length > 40000) {
                body.textContent = message.content;
                body.dataset.md = '';
            } else {
                body.innerHTML = this.markdown(message.content);
                body.dataset.md = '1';
            }
            blocks.appendChild(body);
            if (message === this.live) {
                this.liveBodyContent = String(message.content || '');
            }
        } else if (message === this.live) {
            this.liveBodyContent = '';
        }
        if (message.files && message.files.length) {
            blocks.appendChild(this.fileChangesCard(message.files));
        }

        const usage = usageText(message.usage);
        if (usage || message.content) {
            const foot = document.createElement('div');
            foot.className = 'desk-pi-usage';
            if (usage) {
                const text = document.createElement('span');
                text.textContent = usage;
                foot.appendChild(text);
            }
            // ★ 结论下方**始终**有「复制」（用户 2026-11-08 要求 ✓）
            if (message.content) {
                const copy = document.createElement('button');
                copy.className = 'desk-pi-link desk-pi-copy-answer';
                copy.textContent = '复制';
                copy.title = '复制这条回答';
                copy.addEventListener('click', () => {
                    copyText(message.content, this._send).then(() => {
                        copy.textContent = '已复制';
                        window.setTimeout(() => {
                            copy.textContent = '复制';
                        }, 1500);
                    });
                });
                foot.appendChild(copy);
            }
            row.appendChild(foot);
        }
    }

    /**
     * 回答完成：把「N 个文件已更改」卡片挂到**这条回答**上（并重画该行）✓
     *
     * ★ 用户 2026-12-18：答完了却没有那个控件 ✗。所以这里做了三层兜底：
     *   1. 目标 = **最后一条有正文**的 assistant 消息（不是「最后一条有工具的」
     *      —— 一轮回答会有很多「只有工具调用」的轮次）；
     *   2. 没有正文就退回「最后一条有工具的」；再没有就用最后一条消息；
     *   3. 目标那一行不在 DOM 上（被裁剪 / 换过）→ 退回**最后一个还在的行**，
     *      并在 `patchRound` 里也会补画卡片（增量重绘不会丢 ✓）。
     */
    private _attachFileSummary(files: PiFileChange[]): void {
        if (!files || !files.length) return;
        let withText: PiMessage | null = null;
        let withTools: PiMessage | null = null;
        let anyAssistant: PiMessage | null = null;
        for (let index = this.messages.length - 1; index >= 0; index -= 1) {
            const message = this.messages[index];
            if (!message || message.role !== 'assistant') continue;
            if (!anyAssistant) anyAssistant = message;
            const hasText = !!String(message.content || '').trim();
            const hasTools = !!(message.tools && message.tools.length);
            if (hasText) {
                withText = message;
                break;                 // ★ 优先「有正文」的那条 ✓
            }
            if (hasTools && !withTools) withTools = message;
        }
        const target = withText || withTools || anyAssistant;
        if (!target) return;
        target.files = normalizeFileChanges([
            ...(target.files || []), ...files,
        ]);
        let row = this.rowNodes.get(target) as HTMLElement | undefined;
        if ((!row || !row.isConnected) && this.live
                && this.rowNodes.get(this.live)?.isConnected) {
            // 目标行没了 → 至少把统计挂到当前 live 行上 ✓
            this.live.files = target.files;
            row = this.rowNodes.get(this.live);
        }
        if (row && row.isConnected) {
            this.paintRound(row, target === this.live ? target : target);
            return;
        }
        // 实在没有行 → 用最后一个还在 DOM 上的 assistant 行重建（卡片一定要出现 ✓）
        const fallback = this.lastAttachedRow();
        if (fallback) this.paintRound(fallback, target);
    }

    /** 最后一个还连在 DOM 上的 assistant 行（`_attachFileSummary` 兜底用 ✓） */
    private lastAttachedRow(): HTMLElement | null {
        for (let index = this.messages.length - 1; index >= 0; index -= 1) {
            const row = this.rowNodes.get(this.messages[index]);
            if (row && row.isConnected) return row as HTMLElement;
        }
        return null;
    }

    private _openPiFile(path: string, line = 0): void {
        const target = String(path || '');
        if (!target) return;
        if (this.options.onOpenFile) {
            this.options.onOpenFile(target, Math.max(0, Number(line) || 0));
            return;
        }
        this.options.onCommand('editor_open', {path: target});
    }

    /** Trae 风格「N 个文件已更改」卡片：收起只看汇总，展开列出文件，点路径打开编辑器 ✓ */
    private fileChangesCard(raw: PiFileChange[]): HTMLElement {
        const files = normalizeFileChanges(raw);
        const totals = fileChangeTotals(files);
        const box = document.createElement('div');
        box.className = 'desk-pi-files-changed';
        const head = document.createElement('div');
        head.className = 'desk-pi-files-head';
        head.setAttribute('role', 'button');
        head.tabIndex = 0;
        const icon = document.createElement('span');
        icon.className = 'desk-pi-files-icon';
        icon.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" stroke-width="1.7"
            stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M6 3h8l4 4v14H6z"/><path d="M14 3v4h4"/>
            <path d="M9 12h6M9 15h4"/></svg>`;
        const title = document.createElement('span');
        title.className = 'desk-pi-files-title';
        title.textContent = `${totals.count} 个文件已更改`;
        const chevron = document.createElement('span');
        chevron.className = 'desk-pi-files-chevron';
        chevron.textContent = '›';
        const delta = document.createElement('span');
        delta.className = 'desk-pi-files-delta';
        const add = document.createElement('b');
        add.className = 'add';
        add.textContent = `+${totals.added}`;
        const del = document.createElement('b');
        del.className = 'del';
        del.textContent = `-${totals.removed}`;
        delta.append(add, del);
        const divider = document.createElement('span');
        divider.className = 'desk-pi-files-divider';
        const openAll = document.createElement('button');
        openAll.type = 'button';
        openAll.className = 'desk-pi-files-openall';
        openAll.title = '在编辑器中打开第一个更改的文件';
        openAll.innerHTML = `<svg width="13" height="13" viewBox="0 0 24 24"
            fill="none" stroke="currentColor" stroke-width="1.8"
            stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M7 17L17 7"/><path d="M9 7h8v8"/></svg>`;
        openAll.addEventListener('click', (event) => {
            event.stopPropagation();
            const first = files[0];
            if (first) this._openPiFile(first.path, first.line);
        });
        head.append(icon, title, chevron, delta, divider, openAll);
        const body = document.createElement('div');
        body.className = 'desk-pi-files-body';
        for (const file of files) {
            const row = document.createElement('button');
            row.type = 'button';
            row.className = 'desk-pi-file-row';
            row.title = `在编辑器中打开：${file.path}`;
            const fico = document.createElement('span');
            fico.className = 'desk-pi-file-icon';
            fico.innerHTML = `<svg width="14" height="14" viewBox="0 0 24 24"
                fill="none" stroke="currentColor" stroke-width="1.7"
                stroke-linecap="round" stroke-linejoin="round"
                aria-hidden="true"><path d="M6 3h8l4 4v14H6z"/>
                <path d="M14 3v4h4"/><path d="M9 13h6M9 16h4"/></svg>`;
            const name = document.createElement('span');
            name.className = 'desk-pi-file-name';
            name.textContent = file.name;
            const path = document.createElement('span');
            path.className = 'desk-pi-file-path';
            path.textContent = file.relative;
            const fdelta = document.createElement('span');
            fdelta.className = 'desk-pi-file-delta';
            const fadd = document.createElement('b');
            fadd.className = 'add';
            fadd.textContent = `+${file.added}`;
            const fdel = document.createElement('b');
            fdel.className = 'del';
            fdel.textContent = `-${file.removed}`;
            fdelta.append(fadd, fdel);
            row.append(fico, name, path, fdelta);
            row.addEventListener('click', () =>
                this._openPiFile(file.path, file.line));
            body.appendChild(row);
        }
        const toggle = (): boolean => {
            const open = box.classList.toggle('open');
            chevron.textContent = open ? '⌄' : '›';
            head.setAttribute('aria-expanded', open ? 'true' : 'false');
            return open;
        };
        head.addEventListener('click', (event) => {
            if ((event.target as HTMLElement | null)?.closest?.(
                    '.desk-pi-files-openall')) return;
            toggle();
        });
        head.addEventListener('keydown', (event) => {
            if (event.key === 'Enter' || event.key === ' ') {
                event.preventDefault();
                toggle();
            }
        });
        box.append(head, body);
        return box;
    }

    /** 这一行右侧的悬浮操作：从这里分支 / 重新生成（只在鼠标进入时出现 ✓） */
    private roundActions(message: PiMessage): HTMLElement {
        const box = document.createElement('div');
        box.className = 'desk-pi-row-actions';
        const add = (label: string, tip: string, run: () => void) => {
            const button = document.createElement('button');
            button.className = 'desk-pi-link';
            button.textContent = label;
            button.title = tip;
            button.addEventListener('click', (event) => {
                event.stopPropagation();
                run();
            });
            box.appendChild(button);
        };
        if (typeof message.index === 'number' && this.sessionId) {
            add('分支', '从这条消息分叉出一个新会话（原会话不动）', () => {
                this.options.onCommand('pi_branch', {
                    id: this.sessionId, index: message.index,
                });
            });
        }
        if (message.role === 'user' && typeof message.index === 'number'
                && this.sessionId) {
            add('改写', '修改这条消息并重新发送（可选撤销之后的文件修改）', () => {
                const next = window.prompt(p8T('修改后重新发送：'),
                    String(message.content || ''));
                if (!next || !next.trim()) return;
                const undo = window.confirm(p8T(
                    '同时撤销这条消息之后由 PI 产生的文件修改？\n'
                    + '（取消 = 保留文件修改）'));
                this.options.onCommand('pi_rewrite', {
                    id: this.sessionId, index: message.index,
                    text: next.trim(), undo,
                });
            });
        }
        if (message.role === 'assistant' && this.sessionId) {
            const files = message.files || [];
            if (files.length && typeof message.index === 'number') {
                add('撤销本轮', '撤销这一轮产生的文件修改（基于检查点）', () => {
                    this.options.onCommand('pi_undo', {
                        id: this.sessionId, action: 'undo',
                        index: message.index,
                    });
                });
            }
            if (this.lastUndo && this.lastUndo.sessionId === this.sessionId
                    && this.lastUndo.redo.length) {
                add('重做撤销', '重做刚才撤销的文件修改', () => {
                    this.options.onCommand('pi_undo', {
                        id: this.sessionId, action: 'redo',
                        checkpoints: this.lastUndo?.redo || [],
                    });
                });
            }
        }
        const last = (this.messages || [])[this.messages.length - 1];
        if (message === last && message.role === 'assistant'
                && !this.streaming && this.sessionId) {
            add('重新生成', '丢掉这条回答，按最后一句再跑一次', () => {
                this.options.onCommand('pi_regenerate', { id: this.sessionId });
            });
        }
        return box;
    }

    /** 思考 / 工具 共用的折叠块（默认收起，点标题展开 ✓） */
    private fold(options: { title: string; seconds?: number; text: string;
                            kind: string; open: boolean;
                            preview?: string; error?: boolean;
                            empty?: boolean; note?: string;
                            limit?: number }): HTMLElement {
        const box = document.createElement('div');
        box.className = `desk-pi-fold ${options.kind}`
            + (options.open ? ' open' : '')
            + (options.error ? ' error' : '');
        const head = document.createElement('button');
        head.className = 'desk-pi-fold-head';
        const name = document.createElement('span');
        name.className = 'desk-pi-fold-name';
        name.textContent = options.title;
        head.appendChild(name);
        if (options.note) {
            const note = document.createElement('span');
            note.className = 'desk-pi-fold-note';
            note.textContent = options.note;
            head.appendChild(note);
        }
        if (options.preview) {
            const preview = document.createElement('span');
            preview.className = 'desk-pi-fold-preview';
            preview.textContent = options.preview;
            head.appendChild(preview);
        }
        if (options.seconds !== undefined && options.seconds !== null
                && Number.isFinite(Number(options.seconds))) {
            const seconds = document.createElement('span');
            seconds.className = 'desk-pi-fold-seconds';
            seconds.textContent = fmtSeconds(Number(options.seconds));
            head.appendChild(seconds);
        }
        const arrow = document.createElement('span');
        arrow.className = 'desk-pi-fold-arrow';
        arrow.textContent = '▸';
        head.appendChild(arrow);
        const body = document.createElement('pre');
        body.className = 'desk-pi-fold-body';
        // 「工具输出 = 无限制」时也要能看全 → 显示上限放到 20 万字符 ✓
        body.textContent = options.empty ? '（无输出）'
            : (options.text || '（执行中…）').slice(
                0, options.limit || this.toolResultMaxChars);
        box.append(head, body);
        return box;
    }

    /** 把工具结果填进上一轮里同名、还没结果的卡片（历史上两者分开存 ✓） */
    private fillToolCard(blocks: HTMLElement | null,
                         tool: PiTool): boolean {
        if (!blocks) return false;
        const cards = Array.from(blocks.querySelectorAll('.desk-pi-fold.tool'));
        for (const card of cards) {
            if (card.getAttribute('data-pending') !== '1') continue;
            const name = card.getAttribute('data-tool') || '';
            if (name && tool.name && name !== tool.name) continue;
            card.replaceWith(this.toolCard(tool));
            return true;
        }
        return false;
    }

    private toolCard(tool: PiTool): HTMLElement {
        const running = tool.content === undefined;
        const text = String(tool.content || '');
        // 后端工具出错时返回「错误：…」/ traceback → 红卡 ✓
        const failed = !running && (/^错误[：:]/.test(text.trim())
            || text.includes('Traceback (most recent call last)'));
        const box = this.fold({
            title: String(tool.name || 'tool'),
            preview: toolPreview(tool),
            seconds: tool.elapsed,
            text: running ? '（执行中…）' : String(tool.content || ''),
            kind: 'tool',
            open: false,
            empty: !running && !text.trim(),
            error: failed,
            // ★ 被「工具输出」上限截断过 → 标一句（可以让用户改成「无限制」✓）
            note: tool.truncated
                ? `已截断（上限 ${tool.limit || 8000} 字符）`
                : '',
            limit: this.toolResultMaxChars,
        });
        box.classList.toggle('running', running);
        box.dataset.tool = String(tool.name || '');
        box.dataset.pending = running ? '1' : '0';
        // 参数也给它看一眼（开了「参数」→ 结果下面 ✓）
        if (tool.args) {
            const body = box.querySelector('.desk-pi-fold-body');
            if (body) {
                const args = document.createElement('div');
                args.className = 'desk-pi-tool-args';
                const rawArgs = String(tool.args);
                args.textContent = `参数：${rawArgs.slice(0, this.toolArgsMaxChars)}`
                    + (rawArgs.length > this.toolArgsMaxChars ? '…' : '');
                body.insertBefore(args, body.firstChild);
            }
        }
        const head = box.querySelector('.desk-pi-fold-head');
        // D3：大工具输出落盘 → 一键打开落盘文件（可按路径读回）✓
        const spilledMatch = /【工具输出已保存到文件】\s*([^\s（）(\n]+)/.exec(text);
        const spilledPath = String(tool.spilled ||
            (spilledMatch ? spilledMatch[1] : '') || '');
        if (spilledPath) {
            const openOut = document.createElement('button');
            openOut.type = 'button';
            openOut.className = 'desk-pi-link desk-pi-tool-out';
            openOut.textContent = '打开输出';
            openOut.title = `在编辑器中打开落盘输出：${spilledPath}`;
            openOut.addEventListener('click', (event) => {
                event.stopPropagation();
                this._openPiFile(spilledPath);
            });
            head?.appendChild(openOut);
        }
        // D3：工具参数里的文件路径可点击打开（引用溯源）✓
        let argPath = '';
        try {
            const parsed = JSON.parse(String(tool.args || '{}'));
            if (parsed && typeof parsed === 'object') {
                const row = parsed as Record<string, unknown>;
                argPath = String(row.path || row.file_path || row.file || '');
            }
        } catch { /* 参数不是 JSON 时不显示链接 */ }
        if (argPath && ['read_file', 'write_file', 'desk_screenshot']
                .includes(String(tool.name || ''))) {
            const openFile = document.createElement('button');
            openFile.type = 'button';
            openFile.className = 'desk-pi-link desk-pi-tool-file';
            openFile.textContent = '打开文件';
            openFile.title = `打开引用文件：${argPath}`;
            openFile.addEventListener('click', (event) => {
                event.stopPropagation();
                this._openPiFile(argPath);
            });
            head?.appendChild(openFile);
        }
        const copy = document.createElement('button');
        copy.className = 'desk-pi-link desk-pi-tool-copy';
        copy.dataset.piCopy = '1';
        copy.textContent = '复制';
        head?.appendChild(copy);
        return box;
    }

    /** 输入框 / 输出区之间的分隔线（拖动改输入框高度 ✓） */
    private splitter: HTMLDivElement | null = null;

    /**
     * **排队中**的消息（后端 `queue` 事件推来的摘要 ✓ 用户 2026-12-23）
     *
     * 当前任务跑完后，后端按顺序把队首那条发出去 → 再推一次 `queue`
     * （那条从列表里消失，剩下的继续显示）✓
     */
    private queueItems: Array<{
        text: string;
        mode: string;
        attachments: Array<{ name: string; kind: string }>;
    }> = [];
    private queueBar: HTMLDivElement | null = null;
    /** 排队消息栏展开 / 收起（默认展开 ✓） */
    private queueOpen = true;
    /** 正在内联编辑的排队消息下标（-1 = 不在编辑） */
    private queueEditing = -1;

    /** 记住用户拖出来的输入框高度（0 = 用 CSS 默认 ✓） */
    private rememberComposer(px: number): void {
        try {
            if (px > 0) {
                window.localStorage.setItem('desk_pi_input_h', String(px));
            } else {
                window.localStorage.removeItem('desk_pi_input_h');
            }
        } catch { /* file:// 下 localStorage 可能不可用，忽略 ✓ */ }
    }

    private restoreComposer(): void {
        // ★ 最优先：**比例**（`pi_input_ratio`）—— 换窗口大小也还是那个比例 ✓
        const fromRatio = Number(this.options.composerRatio || 0);
        if (fromRatio > 0.05 && fromRatio < 0.9) {
            this.setComposerRatio(fromRatio);
            this.bindResizeRatio();
            return;
        }
        // 其次：后端设置里的绝对高度（`pi_input_height`，老版本存的 ✓）
        const fromSettings = Number(this.options.composerHeight || 0);
        if (fromSettings >= MIN_COMPOSER_HEIGHT) {
            this.setComposerHeight(fromSettings);
            return;
        }
        try {
            const saved = Number(
                window.localStorage.getItem('desk_pi_input_h') || 0);
            if (saved > 40) {
                const height = Math.min(this.composerMaxHeight, saved);
                this.input.style.height = `${height}px`;
                this.input.style.maxHeight = 'none';
            }
        } catch { /* ignore */ }
    }

    /** 输入框当前高度（px；上层用来存布局 ✓） */
    composerHeight(): number {
        try {
            return Math.round(this.input.getBoundingClientRect().height) || 0;
        } catch { return 0; }
    }

    /**
     * **输入框 : 整个对话区** 的当前比例（0 = 量不到 ✓）
     *
     * 用户 2026-11 要求：「输入框与输出区这个比例，关闭 PI 助手 / 关闭程序时
     * 也保存，下次打开恢复到上一次的比例」—— 存比例而不是像素：窗口大小变了
     * 也还是「上次那个比例」✓
     */
    composerRatioValue(): number {
        try {
            const total = this.element.clientHeight || 0;
            const box = this.composer?.offsetHeight || 0;
            if (total < 80 || box < 20) return 0;
            return Math.round((box / total) * 1000) / 1000;
        } catch { return 0; }
    }

    /** 按比例设置输入框高度（0 / 越界 → 忽略 ✓） */
    setComposerRatio(ratio: number): void {
        const value = Number(ratio) || 0;
        if (!(value > 0.05 && value < 0.9)) return;
        this.composerRatio = value;
        this.applyComposerRatio();
        // 会话页之后才显示（clientHeight 还是 0）→ 靠 observer 再套一次 ✓
        this.bindResizeRatio();
    }

    /** 把记住的比例套上去（窗口大小变了也重新算 ✓） */
    private applyComposerRatio(): void {
        if (!(this.composerRatio > 0)) return;
        const total = this.element.clientHeight || 0;
        const box = this.composer;
        if (total < 80 || !box) return;
        const target = this.composerRatio * total;
        // 目标高度 − 现在整块的高度 = 输入框要增减的量（padding 之类代进去 ✓）
        const delta = target - box.offsetHeight;
        const currentHeight = Math.round(
            this.input.getBoundingClientRect().height);
        const next = Math.max(MIN_COMPOSER_HEIGHT, Math.min(
            this.composerMaxHeight, Math.round(currentHeight + delta)));
        if (next === currentHeight) return;
        this.setComposerHeight(next);
    }

    /** 恢复「上次拖出来的输入框高度」（0 / 太小 → 用 CSS 默认 ✓） */
    setComposerHeight(px: number): void {
        const value = Number(px) || 0;
        if (value < MIN_COMPOSER_HEIGHT) return;
        this.input.style.height = `${Math.min(this.composerMaxHeight, value)}px`;
        this.input.style.maxHeight = 'none';
        if (this.slashAt >= 0) this.positionSlash();
        if (this.filesOpen) this.positionFiles();
    }

    /** 窗口大小变了 → 按记住的比例重算输入框高度（只绑一次 ✓）
     *
     * ⚠ 只响应**高度**变化：拖图表 ↔ 右侧栏宽度时 `this.element` 宽度每帧都变，
     *   以前每次都进 `applyComposerRatio()` 读 `clientHeight / getBoundingClientRect`
     *   → 长对话 DOM 被强制重排 → QtWebEngine 拖几秒闪退 ✗（2026-12-27 实测）
     *   纯宽度变化最多只重排悬浮层，且一帧最多一次。
     */
    private resizeBound = false;
    private ratioSyncFrame = 0;
    private ratioHeightDirty = false;
    private ratioWidthDirty = false;
    private lastRatioHeight = -1;
    private lastRatioWidth = -1;

    private scheduleRatioSync(heightChanged: boolean,
                              widthChanged: boolean): void {
        if (this.draggingComposer) return;
        if (heightChanged) this.ratioHeightDirty = true;
        if (widthChanged) this.ratioWidthDirty = true;
        if (this.ratioSyncFrame) return;
        const run = (): void => {
            this.ratioSyncFrame = 0;
            const heightDirty = this.ratioHeightDirty;
            const widthDirty = this.ratioWidthDirty;
            this.ratioHeightDirty = false;
            this.ratioWidthDirty = false;
            if (this.draggingComposer) return;
            if (heightDirty) this.applyComposerRatio();
            if (widthDirty) {
                if (this.slashAt >= 0) this.positionSlash();
                if (this.filesOpen) this.positionFiles();
            }
        };
        const host = (typeof window !== 'undefined' ? window : globalThis) as {
            requestAnimationFrame?: (cb: () => void) => number;
        };
        if (typeof host.requestAnimationFrame === 'function') {
            this.ratioSyncFrame = host.requestAnimationFrame(run) || 1;
        } else {
            run();
        }
    }

    private bindResizeRatio(): void {
        if (this.resizeBound) return;
        this.resizeBound = true;
        this.resizeHandler = () => {
            const height = Number(window.innerHeight || 0);
            const width = Number(window.innerWidth || 0);
            const heightChanged = height !== this.lastRatioHeight;
            const widthChanged = width !== this.lastRatioWidth;
            if (!heightChanged && !widthChanged) return;
            this.lastRatioHeight = height;
            this.lastRatioWidth = width;
            this.scheduleRatioSync(heightChanged, widthChanged);
        };
        window.addEventListener('resize', this.resizeHandler);
        // ★ 会话页「先隐藏、后显示」时 clientHeight 才出现 → 用 ResizeObserver
        //   再套一次比例（不然第一次恢复会白算 ✓）
        try {
            if (typeof ResizeObserver === 'undefined') return;
            this.ratioObserver = new ResizeObserver((entries) => {
                if (this.draggingComposer) return;
                const rect = entries && entries[0]
                    ? entries[0].contentRect : null;
                const height = Math.round(Number(
                    rect ? rect.height : (this.element.clientHeight || 0)));
                const width = Math.round(Number(
                    rect ? rect.width : (this.element.clientWidth || 0)));
                const heightChanged = height !== this.lastRatioHeight;
                const widthChanged = width !== this.lastRatioWidth;
                if (!heightChanged && !widthChanged) return;
                this.lastRatioHeight = height;
                this.lastRatioWidth = width;
                this.scheduleRatioSync(heightChanged, widthChanged);
            });
            this.ratioObserver.observe(this.element);
        } catch { /* ignore */ }
    }

    /** 正在拖分隔线（ResizeObserver 别插手 ✓） */
    private draggingComposer = false;
    private ratioObserver: ResizeObserver | null = null;

    /**
     * 拖动分隔线：往上拖 = 输入框变高（输出区变矮）✓
     *
     * ⚠ **不能**在 mousemove 里读 scrollHeight / 调 scrollToEnd：
     *   那会让 600 条消息的聊天 DOM 每次鼠标移动都强制重排一遍 →
     *   QtWebEngine 内存累积 → **拖几秒 desk 就闪退**（用户 2026-12-23 实测）✗
     *   现在：PointerEvent + requestAnimationFrame 节流，一帧只改一次样式；
     *   拖动期间**只写不读**，松手后才 `scrollToEnd()` 一次 ✓
     */
    private startDragComposer(event: MouseEvent): void {
        if (event.button !== 0) return;
        event.preventDefault();
        const startY = event.clientY;
        const startH = this.input.getBoundingClientRect().height || 60;
        // ★ 用户 2026-11 要求：输入框**最高 600px**（内层再留 44px ✓）
        const limit = Math.max(MIN_COMPOSER_HEIGHT + 40,
            Math.min(this.composerMaxHeight,
                Math.round(window.innerHeight * 0.7)));
        const box = this.splitter;
        this.draggingComposer = true;
        box?.classList.add('dragging');
        document.body.classList.add('desk-pi-dragging');
        // 一次性样式（每帧不用再改 ✓）
        this.input.style.maxHeight = 'none';
        let pending = -1;        // 这一帧要套的高度（-1 = 没有）
        let frame = 0;
        let finished = false;

        /** 一帧只改一次 DOM；**只写不读**（不碰 scrollHeight）✓ */
        const flush = (): void => {
            frame = 0;
            if (pending < 0 || finished) return;
            const next = pending;
            pending = -1;
            this.input.style.height = `${next}px`;
            if (this.slashAt >= 0) this.positionSlash();
            if (this.filesOpen) this.positionFiles();
            // 跟到底部：**纯写 scrollTop=0**（不读布局 ✓）
            if (this.follow && this.log.scrollTop !== 0) this.log.scrollTop = 0;
        };
        const onMove = (move: MouseEvent): void => {
            if (finished) return;
            pending = Math.min(limit, Math.max(MIN_COMPOSER_HEIGHT,
                Math.round(startH + (startY - move.clientY))));
            this.composerRatio = 0;          // 手拖过 → 比例以拖完的为准 ✓
            if (frame) return;               // 这一帧已经排了 → 只更新 pending ✓
            frame = window.requestAnimationFrame(flush);
        };
        const onUp = (): void => {
            if (finished) return;
            finished = true;
            if (frame) {
                window.cancelAnimationFrame(frame);
                frame = 0;
            }
            if (pending >= 0) {
                this.input.style.height = `${pending}px`;
                pending = -1;
            }
            this.draggingComposer = false;
            box?.classList.remove('dragging');
            document.body.classList.remove('desk-pi-dragging');
            document.removeEventListener('pointermove', onMove);
            document.removeEventListener('pointerup', onUp);
            document.removeEventListener('pointercancel', onUp);
            window.removeEventListener('blur', onUp);
            const height = Math.round(
                this.input.getBoundingClientRect().height);
            this.rememberComposer(height);
            this.options.onComposerHeight?.(height);
            // ★ 用户 2026-11：**比例**也要存（关掉 PI 助手 / 关程序再开要还原 ✓）
            const ratio = this.composerRatioValue();
            if (ratio > 0) {
                this.composerRatio = ratio;
                this.options.onComposerRatio?.(ratio);
            }
            // 松手后才读一次布局（滚动条 / 节点高亮）✓
            this.scrollToEnd();
        };
        document.addEventListener('pointermove', onMove);
        document.addEventListener('pointerup', onUp);
        document.addEventListener('pointercancel', onUp);
        // 拖到窗口外失焦 / 切窗口 → 也当作松手（不然监听器会一直挂着 ✗）
        window.addEventListener('blur', onUp);
        // 有 pointer capture 就抓（老引擎没有也不影响 ✓）
        try {
            (event as PointerEvent).pointerId !== undefined
                ? box?.setPointerCapture((event as PointerEvent).pointerId)
                : undefined;
        } catch { /* ignore */ }
    }

    /**
     * 上下文 >= 95% → **右上角提醒一次**（用户 2026-11 要求 ✓）
     *
     * 只有真的超过阈值才弹；压缩 / 掉回 85% 以下会把标记清掉，
     * 以后再涨上来会再提醒（不是一辈子只提醒一次 ✓）。
     */
    private checkContextWarn(): void {
        const windowTokens = Number(this.windowTokens) || 0;
        if (!windowTokens) return;
        // ★ 没有模型真值（estimate）不告警 ✓
        if (this.contextSource !== 'model') return;
        const percent = Math.min(100,
            (100 * (Number(this.contextTokens) || 0)) / windowTokens);
        if (percent < 85) {
            this.contextWarned = false;
            return;
        }
        if (percent < CONTEXT_WARN_PERCENT || this.contextWarned) return;
        this.contextWarned = true;
        const text = `上下文已用 ${percent.toFixed(0)}%`
            + '（接近上限）—— 输入 /compress 或点「压缩」按钮压缩一下';
        // 右上角（placement='top'）推一条提醒 ✓
        this.options.onToast?.('warning', text, undefined, undefined, 'top');
        this.status.textContent = text;
    }

    /** 顶栏右侧：`↑2.1M  ↓11k  $0.012  上下文 35%（45k/128k）` ✓
     *
     * ★ 用户 2026-11 截图反馈（原来是 `↑2077k ↓11k $0 35% / 128k`）：
     *   · `2077k` 读不出来 → 上 1000k 就换成 `2.1M`；
     *   · `↑↓` 是**整个会话的累计**，跟旁边「上下文占比」不是一个量纲 →
     *     文案写清「累计」，并把「已用 / 窗口」写成 `(45k/128k)`；
     *   · `35% / 128k` 以前读成「35% 除以 128k」✗；
     *   · 模型没配单价时 `$0` 像在说免费 → 显示 `—`（tooltip 说明去哪填）；
     *   · 百分比**夹在 0..100**（以前 168k/128k 显示 167% ✗）。
     */
    private renderMeter(): void {
        const fmt = (value: number) => {
            const number = Math.max(0, Number(value) || 0);
            if (number >= 1000000) {
                return `${(number / 1000000).toFixed(
                    number >= 10000000 ? 0 : 1)}M`;
            }
            if (number >= 1000) {
                return `${(number / 1000).toFixed(number >= 10000 ? 0 : 1)}k`;
            }
            return String(Math.round(number));
        };
        const prompt = Number(this.usage.prompt || 0);
        const completion = Number(this.usage.completion || 0);
        const cost = Number(this.usage.cost || 0);
        const windowTokens = Math.max(0, Number(this.windowTokens) || 0);
        const rawContext = Math.max(0, Number(this.contextTokens) || 0);
        // ★ 用户 2026-12-19：这个数**只显示大模型报回来的真值**
        //   （prompt + completion，prompt 已含缓存命中 ✓）；
        //   没有真值（新会话 / 刚压缩裁剪）→ 显示「—」，
        //   **不报一个算出来的假数** ✓
        const known = this.contextSource === 'model' && rawContext > 0;
        const contextTokens = known
            ? (windowTokens ? Math.min(rawContext, windowTokens) : rawContext)
            : 0;
        const percent = windowTokens
            ? Math.min(100, (100 * contextTokens) / windowTokens) : 0;
        this.meter.textContent = [
            // ★ 带上「累计」两个字：`↑25M` 是**整个会话累计**的输入，
            //   跟右边「上下文 66%」不是一个量纲 → 不加容易被当成上下文 ✗
            `累计 ↑${fmt(prompt)} ↓${fmt(completion)}`,
            cost > 0 ? fmtCost(cost) : '—',
            known ? `上下文 ${percent.toFixed(0)}%` : '上下文 —',
            known && windowTokens
                ? `(${fmt(contextTokens)}/${fmt(windowTokens)})` : '',
        ].filter(Boolean).join('  ');
        this.meter.title = [
            `本会话累计：输入 ${fmtNum(prompt)} tokens · `
            + `输出 ${fmtNum(completion)} tokens`,
            cost > 0 ? `累计花费约 ${fmtCost(cost)}（估算）`
                : '模型没配单价 → 不算钱（「模型」对话框里可填单价）',
            windowTokens
                ? (known
                    ? `当前上下文：${fmtNum(contextTokens)} / `
                      + `${fmtNum(windowTokens)} tokens = ${percent.toFixed(0)}%`
                      + '（模型报回来的真实用量 ✓）'
                    : '当前上下文：—— 模型还没报（发下一句后显示'
                      + '真实用量；压缩 / 裁剪 后也以下一轮报的为准）')
                : '当前上下文：窗口未知',
        ].join('\n');
        const bar = document.createElement('div');
        bar.className = 'desk-pi-meter-bar';
        const fill = document.createElement('i');
        fill.style.width = `${Math.min(100, Math.max(0, percent))}%`;
        bar.appendChild(fill);
        this.meter.appendChild(bar);
    }

    // ------------------------------------------------------- 节点导航（右侧）
    /** 节点 = 用户提问 + 有内容的回答（对齐 pi 的 `ChatMinimap` ✓） */
    private scheduleNav(): void {
        if (this.navTimer !== undefined) window.clearTimeout(this.navTimer);
        this.navTimer = window.setTimeout(() => {
            this.navTimer = undefined;
            this.buildNav();
        }, 120);
    }

    /** 大纲快照：与右侧圆点导航同源（问题 / 回答节点 + 当前选中）✓ */
    outlineSnapshot(): { items: PiOutlineItem[]; active: number } {
        return {
            items: this.navMeta.map((item, index) => ({
                ...item, active: index === this.activeNavIndex,
            })),
            active: this.activeNavIndex,
        };
    }

    /** 大纲点击 → 滚动到对应节点（与圆点导航点击同一套逻辑 ✓） */
    jumpToOutline(index: number): void {
        this.jumpToNav(index);
    }

    private _notifyOutline(): void {
        try { this.options.onOutlineChange?.(); } catch { /* ignore */ }
    }

    private _applyActiveNode(index: number): void {
        const nodes = Array.from(this.nav.children) as HTMLElement[];
        if (!nodes.length || !this.navRows.length) return;
        const bounded = Math.max(0, Math.min(this.navRows.length - 1,
                                             Math.round(index)));
        const changed = bounded !== this.activeNavIndex;
        this.activeNavIndex = bounded;
        nodes.forEach((node, i) => node.classList.toggle('on', i === bounded));
        if (changed) this._notifyOutline();
    }

    private buildNav(): void {
        const rows = (Array.from(this.log.children) as HTMLElement[])
            .filter((row) => {
                const role = row.dataset.role;
                return role === 'user' || role === 'assistant';
            });
        if (rows.length <= 1) {
            for (const old of this.navRows) {
                this.navButtonOf.get(old)?.remove();
                this.navKeyOf.delete(old);
            }
            this.nav.textContent = '';
            this.navRows = [];
            this.navMeta = [];
            this.activeNavIndex = -1;
            this._notifyOutline();
            return;
        }
        // DOM 是 newest→oldest（column-reverse）；导航从上(旧)到下(新) ✓
        const ordered = rows.slice().reverse();
        const present = new Set<HTMLElement>(rows);
        // 已裁剪 / 被移除的旧行 → 只移除它对应的按钮 ✓
        for (const old of this.navRows) {
            if (present.has(old)) continue;
            this.navButtonOf.get(old)?.remove();
            this.navKeyOf.delete(old);
        }
        this.navRows = [];
        this.navMeta = [];
        const QUESTION_CHARS = 90;
        const ANSWER_CHARS = 140;
        let question = '';
        let buttonIndex = 0;
        ordered.forEach((row, rowIndex) => {
            const role = String(row.dataset.role || '');
            const text = role === 'user'
                ? (row.querySelector('.desk-pi-bubble')?.textContent || '')
                : (row.querySelector('.desk-pi-msg-body')?.textContent || '');
            const clean = text.replace(/\s+/g, ' ').trim();
            if (!clean) return;
            if (role === 'user') question = clean;
            const navIndex = this.navRows.length;
            const preview = role === 'user'
                ? `问：${clean.slice(0, QUESTION_CHARS)}`
                : `问：${question.slice(0, QUESTION_CHARS)}` + ' ' +
                  `答：${clean.slice(0, ANSWER_CHARS)}`;
            const labelText = role === 'user'
                ? preview : `问：${question.slice(0, QUESTION_CHARS)}`
                    + ` 答：${clean.slice(0, ANSWER_CHARS)}`;
            const key = `${role}\u0000${labelText}`;
            let node = this.navButtonOf.get(row);
            if (!node || this.navKeyOf.get(row) !== key) {
                if (node) node.remove();
                node = document.createElement('button');
                node.className = `desk-pi-nav-node ${role}`;
                node.removeAttribute('title');
                node.setAttribute('aria-label', preview.slice(0, 260));
                const dot = document.createElement('i');
                const label = document.createElement('span');
                label.className = 'desk-pi-nav-label';
                if (role === 'user') {
                    label.textContent = preview;
                } else {
                    const ask = document.createElement('span');
                    ask.className = 'q';
                    ask.textContent = `问：${question.slice(0, QUESTION_CHARS)}`;
                    const answer = document.createElement('span');
                    answer.className = 'a';
                    answer.textContent = `答：${clean.slice(0, ANSWER_CHARS)}`;
                    label.append(ask, answer);
                }
                node.append(dot, label);
                node.addEventListener('click', () => {
                    const at = this.navRows.indexOf(row);
                    if (at >= 0) this.jumpToNav(at);
                });
                this.navButtonOf.set(row, node);
                this.navKeyOf.set(row, key);
            }
            node.style.top = `${(rowIndex / Math.max(1, ordered.length - 1)) * 100}%`;
            // 顺序没变就不移动 DOM（避免每轮重排整列）；新节点 / 换位才 insertBefore ✓
            const want = this.nav.children[buttonIndex] || null;
            if (node.parentElement !== this.nav || want !== node) {
                this.nav.insertBefore(node, want);
            }
            buttonIndex += 1;
            this.navRows.push(row);
            this.navMeta.push({
                role,
                label: role === 'user'
                    ? clean.slice(0, QUESTION_CHARS)
                    : clean.slice(0, ANSWER_CHARS),
                preview,
            });
            void navIndex;
        });
        // 去掉可能残留的多余节点（例如 key 更新后替换掉的旧节点）✓
        while (this.nav.children.length > buttonIndex) {
            this.nav.lastElementChild?.remove();
        }
        this.activeNavIndex = -1;
        this._notifyOutline();
        this.syncActiveNode();
    }

    /** 点击圆点 / 大纲节点 → 滚到对应消息并同步两侧选中 ✓ */
    private jumpToNav(index: number): void {
        const row = this.navRows[index];
        if (!row) return;
        this.follow = false;
        this.pendingActive = index;
        this._applyActiveNode(index);
        try {
            row.scrollIntoView({ block: 'center', behavior: 'smooth' });
        } catch {
            try { row.scrollIntoView(); } catch { /* ignore */ }
        }
        this.scheduleNav();
        if (this.navLockTimer !== undefined) {
            window.clearTimeout(this.navLockTimer);
        }
        this.navLockTimer = window.setTimeout(() => {
            this.navLockTimer = undefined;
            this.pendingActive = -1;
            this.syncActiveNode();
        }, 700);
    }

    /** 滚动时高亮「当前读到的节点」✓（不读 offsetTop，避免强制布局） */
    private syncActiveNode(): void {
        if (!this.navRows.length) return;
        // ★ 拖分隔线时跳过（下面要读 scrollHeight = 强制布局 ✗）
        if (this.draggingComposer) return;
        // ★ 流式 / 工具循环中不读 scrollHeight（强制布局在 QtWebEngine 里会累积内存 ✗）
        if (this.streaming) return;
        if (this.pendingActive >= 0) {
            this._applyActiveNode(this.pendingActive);
            return;
        }
        const max = Math.max(0, this.log.scrollHeight - this.log.clientHeight);
        const offset = Math.abs(this.log.scrollTop || 0);
        const ratio = max > 0
            ? Math.min(1, Math.max(0, offset / max)) : 0;
        // scrollTop=0（底部）→ 最新；越往上 ratio 越大 → 越旧
        const active = Math.round(
            (1 - ratio) * Math.max(0, this.navRows.length - 1));
        this._applyActiveNode(active);
    }

    // ------------------------------------------------------------- 滚动
    private scrollToEnd(): void {
        if (!this.follow) return;
        this.pendingActive = -1;
        // column-reverse：scrollTop=0 即底部；不读 scrollHeight（会强制布局）✓
        if (this.log.scrollTop !== 0) this.log.scrollTop = 0;
        this.jump.style.display = 'none';
        this.syncActiveNode();
        this._updateScrollbar();
    }

    // ------------------------------------------------------------- markdown
    /** Markdown → HTML（**含表格**；悬浮窗 / 对话页共用同一套 ✓ v1.3.7-105） */
    private markdown(source: string): string {
        return markdownToHtml(source);
    }

    // ------------------------------------------------------------- 草稿
    /** 草稿（输入框文字 + 附件）—— 关掉 PI 助手 / 关程序时上层会存 ✓ */
    draftValue(): PiDraft {
        return {
            text: this.input.value || '',
            attachments: this.attachments.map((item) => ({ ...item })),
        };
    }

    /** 把上次没发出去的草稿塞回输入框（只在不覆盖用户新输入时 ✓） */
    restoreDraft(): void {
        const draft = this.options.draft;
        if (!draft || typeof draft !== 'object') return;
        const text = String(draft.text || '');
        const files = Array.isArray(draft.attachments)
            ? draft.attachments : [];
        if (!this.input.value && text) {
            this.input.value = text;
            this.onInput();          // 光标 / `@` / 自动高度一起处理 ✓
        }
        if (!this.attachments.length && files.length) {
            this.attachments = files.map((item) => ({ ...item }));
            this.renderAttachBar();
        }
    }

    /**
     * 输入变化 → 上报草稿（**防抖 500ms**：停止输入后才发一次）✓
     *
     * 以前是「节流」：一直打字时每 400ms 就发一次 `set_setting`，后端又把整份
     * settings 推回来，一边流式输出一边打字会反复强制布局 → QtWebEngine 闪退。
     */
    private scheduleDraft(): void {
        if (this.draftTimer !== undefined) {
            window.clearTimeout(this.draftTimer);
        }
        this.draftTimer = window.setTimeout(() => {
            this.draftTimer = undefined;
            this.options.onDraft?.(this.draftValue());
        }, 500);
    }

    /** 立刻上报一次草稿（失焦 / 关闭时调 ✓） */
    flushDraft(): void {
        if (this.draftTimer !== undefined) {
            window.clearTimeout(this.draftTimer);
            this.draftTimer = undefined;
        }
        this.options.onDraft?.(this.draftValue());
    }

    // ------------------------------------------------------------- 附件
    /**
     * 附件图片的 `img.src`（**裸 base64 → dataURL** + 走缓存 ✓）
     *
     * 重启后从 `pi_history` 回填的历史图片以前打不开：后端 `sanitize_attachments`
     * 存的是**裸 base64**（没有 `data:` 前缀）→ `img.src` 直接给一段 base64
     * 不是合法 URL（用户 2026-12-18 实测「图片数据丢失 / 文件不存在」✗）
     */
    private attachmentImage(item: PiAttachment): string {
        const key = attachmentKey(item as never);
        const hit = this.imageCache.get(key);
        if (hit) return hit;
        const url = attachmentSrc(item as never);
        if (url) this.imageCache.set(key, url);
        return url;
    }

    /**
     * 清掉**已经不在界面上**的图片缓存 ✓
     *
     * 界面只显示最近 `maxUiMessages` 条消息，被裁掉的那些消息（以及它们的图）
     * 已经从 `this.messages` 里删了 → 缓存必须跟着删，否则只增不减 ✗
     */
    pruneImageCache(): void {
        const cache = this.imageCache;
        if (!cache || typeof cache.keys !== 'function') return;
        const alive = new Set<string>();
        const messages = Array.isArray(this.messages) ? this.messages : [];
        for (const message of messages) {
            for (const item of ((message || {}).attachments || [])) {
                if (isImageAttachment(item as never)) {
                    alive.add(attachmentKey(item as never));
                }
            }
        }
        // 输入框里还没发出去 / 刚粘贴的附件也算「在界面上」✓
        const pending = Array.isArray(this.attachments) ? this.attachments : [];
        for (const item of pending) {
            if (isImageAttachment(item as never)) {
                alive.add(attachmentKey(item as never));
            }
        }
        for (const key of [...cache.keys()]) {
            if (!alive.has(key)) cache.delete(key);
        }
    }

    /** 图片缓存里现在有几张（测试用 ✓） */
    get imageCacheSize(): number {
        return this.imageCache ? this.imageCache.size : 0;
    }

    /** 资源管理器拖入 / 后端读取完成后 → 加入待发送附件（同附件按钮）✓ */
    addAttachment(item: PiAttachment): boolean {
        if (!item) return false;
        if (this.attachments.length >= MAX_ATTACHMENTS) {
            this.options.onToast?.('warning',
                `最多 ${MAX_ATTACHMENTS} 个附件`);
            return false;
        }
        const next: PiAttachment = { ...item };
        if (next.kind === 'image' && next.data
                && !/^data:/i.test(next.data)) {
            next.data = `data:${next.mime || 'image/png'};base64,${next.data}`;
        }
        this.attachments.push(next);
        this.renderAttachBar();
        this.status.textContent = `已添加附件：${next.name}`;
        this.scheduleDraft();
        return true;
    }

    /**
     * 大图先压缩：超过 `SHRINK_IMAGE_OVER` → 画进 canvas（最长边
     * `SHRINK_IMAGE_SIDE`）导出 JPEG 0.85 ✓
     *
     * 用户 2026-12-19：粘贴截图（2~4MB PNG → base64 ~5MB）发出去**没有任何
     * 反应**，一直停在停止按钮 → 压到几百 KB，桥接 + 后端都稳 ✓
     * 压不了（没有 Image / canvas / 越压越大）→ 原图照发 ✓
     */
    private shrinkImage(file: File, dataUrl: string,
                        apply: (value: string, size: number) => void): void {
        const fallback = (): void => apply(dataUrl, file.size);
        const limit = Number(this.imageCompressSize) > 0
            ? Number(this.imageCompressSize) : SHRINK_IMAGE_OVER;
        if (this.imageCompress === false || file.size <= limit
                || typeof Image === 'undefined') {
            fallback();
            return;
        }
        try {
            const img = new Image();
            img.onload = () => {
                try {
                    const width = Number(img.width) || 0;
                    const height = Number(img.height) || 0;
                    if (!width || !height) {
                        fallback();
                        return;
                    }
                    // 逐级压缩：先 1600px/0.85，不够小再降尺寸 / 质量 ✓
                    const attempts: Array<[number, number]> = [
                        [SHRINK_IMAGE_SIDE, 0.85],
                        [1280, 0.78], [1024, 0.70], [800, 0.62],
                    ];
                    let best: { url: string; size: number } | null = null;
                    for (const [side, quality] of attempts) {
                        const scale = Math.min(1, side / Math.max(width, height));
                        const w = Math.max(1, Math.round(width * scale));
                        const h = Math.max(1, Math.round(height * scale));
                        const canvas = document.createElement('canvas');
                        canvas.width = w;
                        canvas.height = h;
                        const ctx = canvas.getContext('2d');
                        if (!ctx) break;
                        // 透明 PNG → JPEG 时先铺白底，避免透明区变黑 ✓
                        ctx.fillStyle = '#ffffff';
                        ctx.fillRect(0, 0, w, h);
                        ctx.drawImage(img, 0, 0, w, h);
                        const out = String(canvas.toDataURL('image/jpeg', quality));
                        if (!out.startsWith('data:image/')) continue;
                        const size = Math.floor(out.length * 3 / 4);
                        if (!best || size < best.size) best = { url: out, size };
                        if (size <= SHRINK_IMAGE_TARGET) break;
                    }
                    if (!best || best.url.length >= dataUrl.length) {
                        fallback();
                        return;
                    }
                    apply(best.url, best.size);
                } catch {
                    fallback();
                }
            };
            img.onerror = fallback;
            img.src = dataUrl;
        } catch {
            fallback();
        }
    }

    /**
     * 大图片**分片上传**（用户 2026-12-23）
     *
     * 截图 1~4MB → base64 5MB+，整段塞在 `pi_send` 里过不了 Qt 桥
     * （`pythonObject.callback(str)`；后端连日志都没有，会话文件里历史上最大
     *  附件只有 17.9KB）→ 切成 ≤ 18 万字符的小块逐条发，全部能到 ✓
     */
    private uploadAttachment(item: PiAttachment): void {
        const data = String(item.data || '');
        if (!data) return;
        const token = `up${Date.now().toString(36)}`
            + Math.random().toString(36).slice(2, 8);
        item.uploadToken = token;
        item.uploadError = '';
        if (item.uploadTimer !== undefined) {
            window.clearTimeout(item.uploadTimer);
        }
        item.uploadTimer = window.setTimeout(() => {
            item.uploadTimer = undefined;
            if (!item.uploadToken) return;
            item.uploadToken = '';
            item.uploadError = '';
            if (this.attachments.includes(item)) {
                this.status.textContent = `图片上传确认超时：${item.name}`
                    + '（发送时将直接带原图）';
            }
            this.scheduleDraft();
        }, 12000);
        const total = Math.max(1, Math.ceil(data.length / ATTACH_CHUNK));
        for (let index = 0; index < total; index += 1) {
            this.options.onCommand('pi_attach_chunk', {
                id: this.sessionId, token, index, total,
                name: item.name, mime: item.mime, kind: item.kind,
                data: data.slice(index * ATTACH_CHUNK,
                    (index + 1) * ATTACH_CHUNK),
            });
        }
        this.status.textContent = `正在上传图片：${item.name}`
            + `（${total} 块 · ${Math.round(data.length / 1024)} KB）`;
    }

    /** 后端：分片收齐 → 回 `upload_id`（附件以后只发 id，不发 base64 ✓） */
    onAttachUploaded(patch: Record<string, unknown>): void {
        const token = String(patch.token || '');
        if (!token) return;
        const item = this.attachments.find((row) => row.uploadToken === token);
        if (!item) return;
        if (item.uploadTimer !== undefined) {
            window.clearTimeout(item.uploadTimer);
            item.uploadTimer = undefined;
        }
        if (patch.ok === false) {
            item.uploadToken = '';
            item.uploadError = String(patch.error || '图片上传失败');
            this.status.textContent = item.uploadError;
            return;
        }
        item.uploadId = String(patch.upload_id || '');
        item.uploadToken = '';
        item.uploadError = '';
        this.status.textContent = `图片已上传：${item.name}`;
        this.scheduleDraft();
    }

    /** 打开系统选文件框（QtWebEngine 支持原生 file dialog ✓） */
    pickAttachments(): void {
        this.fileInput?.click();
    }

    /** 读文件 → 附件列表（图片 dataURL / 文本内容；超限直接提示 ✓） */
    addFiles(files: File[]): void {
        for (const file of files) {
            if (this.attachments.length >= MAX_ATTACHMENTS) {
                this.options.onToast?.('warning',
                    `最多 ${MAX_ATTACHMENTS} 个附件`);
                break;
            }
            const isImage = /^image\//.test(file.type || '')
                || /\.(png|jpe?g|webp|gif|bmp)$/i.test(file.name);
            // 图片先允许较大原图，后面会自适应压缩 + 分片；文本仍按 4MB
            const limit = isImage ? MAX_IMAGE_PICK_BYTES : MAX_ATTACH_BYTES;
            if (file.size > limit) {
                const mb = Math.round(limit / (1024 * 1024));
                this.options.onToast?.(
                    'warning', `${file.name} 超过 ${mb}MB，已跳过`);
                continue;
            }
            const imageMime = /^image\//.test(file.type || '')
                ? file.type
                : (/\.jpe?g$/i.test(file.name) ? 'image/jpeg'
                    : /\.webp$/i.test(file.name) ? 'image/webp'
                    : /\.gif$/i.test(file.name) ? 'image/gif'
                    : /\.bmp$/i.test(file.name) ? 'image/bmp'
                    : 'image/png');
            const reader = new FileReader();
            reader.onload = () => {
                const value = String(reader.result || '');
                const name = file.name
                    || (isImage ? 'image.png' : 'file.txt');
                const push = (data: string, size: number,
                              mime: string): PiAttachment | null => {
                    if (this.attachments.length >= MAX_ATTACHMENTS) {
                        this.options.onToast?.('warning',
                            `最多 ${MAX_ATTACHMENTS} 个附件`);
                        return null;
                    }
                    const next: PiAttachment = {
                        name,
                        mime,
                        kind: isImage ? 'image' : 'text',
                        data: isImage ? data : undefined,
                        text: isImage ? undefined : value,
                        size: size || file.size,
                    };
                    this.attachments.push(next);
                    this.renderAttachBar();
                    this.scheduleDraft();
                    return next;
                };
                if (!isImage) {
                    push(value, file.size, file.type || 'text/plain');
                    return;
                }
                // ★ 大图先压缩（用户 2026-12-19：粘贴的截图发出去没反应 ✗）
                this.shrinkImage(file, value, (data, size) => {
                    if (size && size < file.size) {
                        this.status.textContent =
                            `图片已压缩：${Math.round(file.size / 1024)} KB`
                            + ` → ${Math.round(size / 1024)} KB`;
                    }
                    const added = push(data, size || file.size,
                        data.startsWith('data:image/jpeg')
                            ? 'image/jpeg' : imageMime);
                    // ★ 关闭压缩 → 所有图片直接内联；开启时仅超大图分片 ✓
                    if (added && this.imageCompress !== false
                            && String(added.data || '').length > INLINE_IMAGE_MAX) {
                        this.uploadAttachment(added);
                    }
                });
            };
            reader.onerror = () => this.options.onToast?.(
                'warning', `读取 ${file.name} 失败`);
            if (isImage) reader.readAsDataURL(file);
            else reader.readAsText(file);
        }
    }

    /**
     * 双击图片标签 → 在 PI 里浏览这张图（多张时可用 ‹ › / 方向键翻页 ✓）
     *
     * 用户 2026-12-17 要求：粘贴的图片标签双击可以看大图，多张能翻页。
     */
    openAttachmentPreview(index: number): void {
        const images = imageEntriesOf(this.attachments);
        if (!images.length) return;
        const start = imageIndexOf(this.attachments, index);
        openImageViewer(images, start < 0 ? 0 : start, {});
    }

    /** 附件条：缩略图 / 文件名 + ✕ ✓ */
    private renderAttachBar(): void {
        if (!this.attachBar) return;
        this.attachBar.textContent = '';
        this.attachBar.style.display = this.attachments.length ? '' : 'none';
        this.attachments.forEach((item, index) => {
            const box = document.createElement('div');
            box.className = `desk-pi-attach ${item.kind}`;
            if (item.kind === 'image' && item.data) {
                const img = document.createElement('img');
                img.src = this.attachmentImage(item);
                img.alt = item.name;
                box.appendChild(img);
                // ★ 双击图片标签 → PI 内置图片浏览器（多张可翻页 ✓）
                box.title = `${item.name} · 双击看大图`;
            }
            const label = document.createElement('span');
            label.className = 'desk-pi-attach-name';
            label.textContent = item.name;
            label.title = `${item.name} · ${Math.max(1, Math.round(
                Number(item.size || 0) / 1024))}KB`;
            box.appendChild(label);
            if (item.kind === 'image' && item.data) {
                box.addEventListener('dblclick', (event) => {
                    (event as { preventDefault?: () => void })
                        ?.preventDefault?.();
                    (event as { stopPropagation?: () => void })
                        ?.stopPropagation?.();
                    this.openAttachmentPreview(index);
                });
            }
            const remove = document.createElement('button');
            remove.className = 'desk-pi-attach-x';
            remove.textContent = '✕';
            remove.title = '移除这个附件';
            remove.addEventListener('click', () => {
                this.attachments.splice(index, 1);
                this.renderAttachBar();
            });
            box.appendChild(remove);
            this.attachBar?.appendChild(box);
        });
        this._syncSendButton();
    }

    /** 发出去之后清空附件（图在消息气泡里继续显示 ✓） */
    private clearAttachments(): void {
        this.attachments = [];
        this.renderAttachBar();
        this.pruneImageCache();
        this.scheduleDraft();
    }

    // ------------------------------------------------------------- 动作
    private _hasDraft(): boolean {
        return !!(this.input.value.trim() || this.attachments.length);
    }

    /** 发送按钮：空闲发送 / 交互中空输入停止 / 交互中有输入弹发送方式 ✓ */
    private _onSendButton(): void {
        if (!this.streaming) {
            this.send();
            return;
        }
        if (!this._hasDraft()) {
            this.stopRun();
            return;
        }
        this._openSendModeMenu();
    }

    private stopRun(): void {
        this.options.onCommand('pi_stop', { id: this.sessionId });
        this.status.textContent = '已请求停止…';
        this._syncSendButton();
    }

    /**
     * 输入框按 Enter（用户 2026-12-24）
     *
     * * 空闲 → 直接发送；
     * * 交互中（大模型在跑）→ 弹「排队发送 / 立即发送 / 追加发送」菜单；
     * * **菜单已经弹着 → 再按一次 Enter 直接选第一项「排队发送」** ✓
     */
    private _onEnterKey(): void {
        if (this.streaming) {
            if (!this._hasDraft()) return;
            if (this._sendModeMenuVisible()) {
                this.sendModeMenu = false;
                closeMenu();
                this._submit('queue');
                return;
            }
            this._openSendModeMenu();
            return;
        }
        this.send();
    }

    /** 「发送方式」菜单是不是我们自己弹出来的、而且现在还开着 ✓ */
    private _sendModeMenuVisible(): boolean {
        return this.sendModeMenu === true && menuOpen();
    }

    private _openSendModeMenu(): void {
        const anchor = this.sendButton;
        if (!anchor) return;
        const hasAttachments = this.attachments.length > 0;
        this.sendModeMenu = true;
        showMenuBelow(anchor, [
            {
                label: '排队发送',
                title: '等当前任务完全结束后再发送这条消息',
                run: () => {
                    this.sendModeMenu = false;
                    this._submit('queue');
                },
            },
            {
                label: '立即发送',
                title: '停止当前任务，然后立即发送这条消息',
                run: () => {
                    this.sendModeMenu = false;
                    this._submit('now');
                },
            },
            {
                label: '追加发送',
                title: '把这条消息并入当前任务，大模型下一轮回答 / '
                    + '执行步骤时一起处理（带附件时不支持）',
                disabled: hasAttachments,
                run: () => {
                    this.sendModeMenu = false;
                    this._submit('append');
                },
            },
        ]);
    }

    /** 按钮状态：发送 / 停止 / 发送方式菜单 + 输入框内容同步 ✓ */
    private _syncSendButton(): void {
        const button = this.sendButton;
        if (!button) return;
        const busy = this.streaming;
        const hasDraft = this._hasDraft();
        button.classList.toggle('stop', busy && !hasDraft);
        button.classList.toggle('menu', busy && hasDraft);
        if (!busy) {
            button.textContent = this.options.iconChips
                ? '→' : p8T('→ 发送');
            button.title = p8T('发送（Enter）');
            button.setAttribute('aria-label', p8T('发送'));
        } else if (!hasDraft) {
            button.textContent = '■';
            button.title = p8T('停止当前对话');
            button.setAttribute('aria-label', p8T('停止'));
        } else {
            button.textContent = '▾';
            button.title = p8T('选择发送方式：排队发送 / 立即发送 / 追加发送');
            button.setAttribute('aria-label', p8T('发送方式'));
        }
    }

    private send(): void {
        this._submit('send');
    }

    private _submit(mode: 'send' | 'queue' | 'now' | 'append'): void {
        this.sendModeMenu = false;          // 发了 → 菜单标记清掉 ✓
        const text = this.input.value.trim();
        let attachments = this.attachments.map((item) => ({ ...item }));
        // ★ 只有附件、没有文字也要能发（后端会用「（请看附件）」占位 ✓）
        if (!text && !attachments.length) return;
        // ★ 小图即使分片确认没回来，也照旧版直接内联发（绝不能再卡死 ✓）
        const compressOn = this.imageCompress !== false;
        const pending = attachments.filter(
            (item) => item.uploadToken && !item.uploadId);
        if (pending.length) {
            const blocked = compressOn && pending.some((item) =>
                !item.data || String(item.data).length > INLINE_IMAGE_MAX);
            if (blocked) {
                this.status.textContent = '超大图还在上传，稍等一下再发…';
                return;
            }
            for (const item of this.attachments) {
                if (item.uploadToken && !item.uploadId) item.uploadToken = '';
            }
            attachments = this.attachments.map((item) => ({ ...item }));
        }
        const failed = this.attachments.find(
            (item) => item.uploadError && !item.uploadId);
        if (failed) {
            if (compressOn) {
                this.status.textContent =
                    `图片上传失败：${failed.uploadError}（请移除后重试）`;
                return;
            }
            // 关闭压缩：所有图片照旧内联发送，不再拦上传失败 ✓
            for (const item of this.attachments) {
                if (item.uploadError && !item.uploadId) item.uploadError = '';
            }
            attachments = this.attachments.map((item) => ({ ...item }));
        }
        this.history.push(text || '（请看附件）');
        this._clipHistory();
        this._persistHistory();
        this.historyAt = -1;
        const refs = [...this.refs].filter((ref) => text.includes(`@${ref}`));
        this.input.value = '';
        this.refs.clear();
        this.clearAttachments();
        if (!this.streaming) this.streaming = true;
        this.follow = true;
        this.clearNotices();
        if (mode === 'queue') {
            this.status.textContent = '正在排队（当前任务结束后发送）…';
        } else if (mode === 'now') {
            this.status.textContent = '正在停止当前任务并立即发送…';
        } else if (mode === 'append') {
            this.status.textContent = '正在追加到当前任务…';
        }
        this._syncSendButton();
        this.options.onCommand('pi_send', {
            id: this.sessionId, text, refs,
            model: this.model, effort: this.effort,
            permission: this.permission, compress: this.compress,
            compress_at: this.compressAt,
            send_mode: mode === 'send' ? '' : mode,
            attachments: attachments.map((item) => ({
                name: item.name, mime: item.mime, kind: item.kind,
                // ★ 已分片上传的 → 只带 upload_id（不带 base64 ✓）
                data: item.uploadId ? undefined : item.data,
                text: item.text, size: item.size,
                ...(item.uploadId ? { upload_id: item.uploadId } : {}),
            })),
        });
        // ★ 后端要是没收到（超大载荷被吞 / 桥接断）→ 20 秒后自己解开 ✓
        this._armSendWatchdog();
    }

    /**
     * 发送看门狗（用户 2026-12-19：文字+图片发出去**没有任何反应**，
     * 输入框下方一直停在停止按钮 ✗）
     *
     * 后端 `_on_pi_send` 在**起模型线程之前**就推 `start` → 20 秒还没收到
     * 说明这条命令根本没送到后端 → 必须解除「交互中」+ 明确报错 ✓
     */
    private _armSendWatchdog(): void {
        this._disarmSendWatchdog();
        this.sendWatchdog = window.setTimeout(() => {
            this.sendWatchdog = undefined;
            if (!this.streaming) return;
            this.streaming = false;
            this._stopToolTimer();
            this._finishLiveRow();
            this.live = null;
            this.liveEl = null;
            this.liveTool = null;
            this.roundClosed = true;
            this._syncSendButton();
            this.sendTimedOut = true;
            this.pushNotice('发送失败：后端没有收到这条消息（图片太大 / '
                + '桥接断开）—— 已解除等待，可以直接重发', 'error');
            this.scheduleNav();
        }, SEND_ACK_TIMEOUT);
    }

    /** 后端回执到了（start / error / done）→ 撤掉看门狗 ✓ */
    private _disarmSendWatchdog(): void {
        if (this.sendWatchdog !== undefined) {
            window.clearTimeout(this.sendWatchdog);
            this.sendWatchdog = undefined;
        }
    }

    /**
     * 迟到的回执（看门狗已经报过「发送失败」）→ 把那行提示**收回去** ✓
     *
     * 用户 2026-12-23 截图：发了张 6KB 的图，会话里附件明明存下来了，
     * 屏幕上却挂着「发送失败：后端没有收到这条消息」→ 误报 ✗
     */
    private _clearSendTimeoutNotice(): void {
        if (!this.sendTimedOut) return;
        this.sendTimedOut = false;
        const index = this.notices.findIndex(
            (item) => String(item.text || '').indexOf('发送失败：后端没有收到')
                >= 0);
        if (index < 0) return;
        const text = String(this.notices[index].text || '');
        this.notices.splice(index, 1);
        this.log.querySelectorAll('.desk-pi-note').forEach((node) => {
            const body = node.querySelector('.desk-pi-note-text');
            if (body && String(body.textContent || '') === text) node.remove();
        });
        this.status.textContent = '';
        this.scheduleNav();
        this._updateScrollbar();
    }

    /** 应用设置页「PI 助手」的限制（记录数 / 刷新间隔 / 字号 / 工具显示等）✓ */
    private _assignPiSettings(settings: PiAssistantSettings): void {
        this.maxUiMessages = settings.maxUiMessages;
        this.pruneUiMessages = settings.pruneUiMessages;
        this.streamPaintMs = settings.streamPaintMs;
        this.composerMaxHeight = settings.inputMaxHeight;
        this.fontSize = settings.fontSize;
        this.toolArgsMaxChars = settings.toolArgsMaxChars;
        this.toolResultMaxChars = settings.toolResultMaxChars;
        this.thinkingMaxChars = settings.thinkingMaxChars;
        this.historyLimit = settings.historyLimit || 10;
        this.imageCompress = settings.imageCompress !== false;
        this.imageCompressSize = Number(settings.imageCompressSize) > 0
            ? Number(settings.imageCompressSize) : SHRINK_IMAGE_OVER;
    }

    /** 按当前上限裁剪输入历史并持久化 ✓ */
    private _clipHistory(): void {
        const clipped = normalizeInputHistory(this.history, this.historyLimit);
        if (clipped.length === this.history.length) return;
        this.history.length = 0;
        for (const row of clipped) this.history.push(row);
    }

    private _persistHistory(): void {
        try {
            this.options.onHistoryChange?.(this.history.slice());
        } catch { /* ignore */ }
    }

    private appliedPiSettings = '';

    applyPiSettings(values: PiAssistantSettings | Record<string, unknown>):
    void {
        const clean = normalizePiAssistantSettings(values as never);
        // ★ 设置补丁可能因其它设置项反复到达 —— 内容没变就别重复改字号 / 样式 ✓
        const key = JSON.stringify(clean);
        if (this.appliedPiSettings === key) return;
        this.appliedPiSettings = key;
        this._assignPiSettings(clean);
        // 历史上限调小 → 立即裁掉当前会话旧记录并存盘 ✓
        const beforeHistory = this.history.length;
        this._clipHistory();
        if (this.history.length !== beforeHistory) this._persistHistory();
        if (this.log) this.log.style.fontSize = `${this.fontSize}px`;
        if (this.input) this.input.style.fontSize = `${this.fontSize}px`;
        if (this.input) {
            const current = parseFloat(this.input.style.height || '0') || 0;
            if (current > clean.inputMaxHeight) {
                this.setComposerHeight(clean.inputMaxHeight);
            }
        }
        if (this.messages.length > clean.maxUiMessages) {
            const dropped = this._pruneMessages(clean.pruneUiMessages);
            if (dropped > 0 && !this.streaming
                    && this.log && this.log.isConnected) {
                this.scheduleNav();
            }
        }
    }

    /** 统一的命令通道（复制 / 粘贴都走它 ✓） */
    private readonly _send = (cmd: string, payload?: unknown): void => {
        this.options.onCommand(cmd, payload);
    };

    /** 切到这个会话页时调用：滚到最新一条（用户 2026-11-08 要求 ✓） */
    /** 设置 / 同步「跟随 PI 助手」开关（按钮只在 PI 页面存在）✓ */
    setFollowAgent(enabled: boolean): void {
        this.followAgent = !!enabled;
        const button = this.followBtn;
        if (!button) return;
        button.classList.toggle('on', this.followAgent);
        button.setAttribute('aria-pressed', this.followAgent ? 'true' : 'false');
        button.title = (this.followAgent ? '跟随 PI 助手（已开启）' : '跟随 PI 助手（已关闭）')
            + String.fromCharCode(10)
            + '在智能体读取和编辑文件时跟踪其位置。';
    }

    get followAgentEnabled(): boolean {
        return this.followAgent;
    }

    scrollToBottom(): void {
        this.follow = true;
        this.pendingActive = -1;
        this.jump.style.display = 'none';
        // column-reverse：scrollTop=0 即底部（不读 scrollHeight ✓）
        this.log.scrollTop = 0;
        this.syncActiveNode();
    }

    /** 程序化发一句话（初始化页 / 外部调用；不走输入框 ✓） */
    sendText(text: string): void {
        const value = String(text || '').trim();
        if (!value) return;
        this.input.value = value;
        this.send();
    }

    // ------------------------------------------------ 右键菜单（复制/剪切/粘贴）
    /**
     * 右键菜单（用户 2026-12-26）：
     *   * 默认三个：**复制 / 剪切 / 粘贴**（图标 + 文本 + 快捷键 ✓）
     *   * 复制 / 剪切：**只有选中了文本**才可用（剪切还要求是输入框 ——
     *     对话内容是只读的，剪不掉 ✓）
     *   * 粘贴：**只有剪贴板里有内容**才可用（QtWebEngine 读不到剪贴板 →
     *     让后端读，`clipboard_read` → `clipboard_state`）✓
     */
    private openEditMenu(event: MouseEvent,
                         editable: HTMLTextAreaElement | null): void {
        event.preventDefault();
        event.stopPropagation();
        const selection = editable
            ? String(editable.value || '').slice(
                editable.selectionStart ?? 0, editable.selectionEnd ?? 0)
            : String(window.getSelection?.()?.toString() || '');
        const x = Number(event.clientX) || 0;
        const y = Number(event.clientY) || 0;
        this.probeClipboard((hasText) => {
            this.showEditMenu(x, y, selection, editable, hasText);
        });
    }

    /** 问一下剪贴板有没有内容（后端读系统剪贴板；200ms 没回用浏览器 API 兜底）✓ */
    private probeClipboard(done: (hasText: boolean) => void): void {
        const token = `clip-${Date.now()}-${Math.floor(Math.random() * 1e6)}`;
        let finished = false;
        const finish = (hasText: boolean): void => {
            if (finished) return;
            finished = true;
            const probe = this.clipboardProbe;
            if (probe && probe.token === token) {
                window.clearTimeout(probe.timer);
                this.clipboardProbe = null;
            }
            done(hasText);
        };
        const timer = window.setTimeout(() => {
            // 后端没回（浏览器壳 / 没有 Qt）→ 试浏览器 API
            // ⚠ 必须再兜一层超时：QtWebEngine（file://）里 `readText()` 可能
            //   **永远不 resolve 也不 reject** → 菜单就再也弹不出来 ✗
            //   （用户 2026-12-26：右键没反应）
            const clipboard = navigator.clipboard;
            if (clipboard && typeof clipboard.readText === 'function') {
                window.setTimeout(() => finish(false), 150);
                clipboard.readText()
                    .then((value) => finish(!!String(value || '').trim()))
                    .catch(() => finish(false));
                return;
            }
            finish(false);
        }, 200);
        this.clipboardProbe = { token, finish, timer };
        try {
            this.options.onCommand('clipboard_read', { token });
        } catch { /* ignore */ }
    }

    /** 后端回了 `clipboard_state` → 把菜单弹出来 ✓（`editor-panel` 路由过来） */
    applyClipboardState(patch: Record<string, unknown>): void {
        const probe = this.clipboardProbe;
        if (!probe) return;
        if (String(patch?.token || '') !== probe.token) return;   // 过期的那次 ✓
        probe.finish(patch?.has_text === true && patch?.ok !== false);
    }

    private showEditMenu(x: number, y: number, selection: string,
                         editable: HTMLTextAreaElement | null,
                         hasClipboard: boolean): void {
        const text = String(selection || '');
        const hasSelection = text.length > 0;
        const items: MenuItem[] = [
            {
                label: '复制',
                icon: ICON_COPY,
                shortcut: 'Ctrl+C',
                disabled: !hasSelection,
                title: hasSelection ? '复制选中的文字'
                    : '先选中文字才能复制',
                run: () => { void copyText(text, this._send); },
            },
            {
                label: '剪切',
                icon: ICON_CUT,
                shortcut: 'Ctrl+X',
                disabled: !hasSelection || !editable,
                title: !hasSelection ? '先选中文字才能剪切'
                    : (editable ? '剪切选中的文字'
                        : '对话内容是只读的，不能剪切'),
                run: () => this.cutSelection(editable as HTMLTextAreaElement),
            },
            {
                label: '粘贴',
                icon: ICON_PASTE,
                shortcut: 'Ctrl+V',
                disabled: !hasClipboard || !editable,
                title: !editable ? '对话区只读，请到输入框里粘贴'
                    : (hasClipboard ? '粘贴剪贴板里的文字'
                        : '剪贴板里没有文字'),
                run: () => this.requestPaste(),
            },
        ];
        showMenu(x, y, items);
    }

    /** 剪切：复制到剪贴板 + 把输入框里那段删掉 ✓ */
    private cutSelection(area: HTMLTextAreaElement): void {
        if (!area) return;
        const start = area.selectionStart ?? 0;
        const end = area.selectionEnd ?? 0;
        const text = String(area.value || '').slice(start, end);
        if (!text) return;
        void copyText(text, this._send);
        area.value = String(area.value || '').slice(0, start)
            + String(area.value || '').slice(end);
        area.selectionStart = start;
        area.selectionEnd = start;
        area.focus();
        this.onInput();
    }

    /** 现在「正在翻历史」那一条的文本（没在翻 → ''）✓ */
    private _historyText(): string {
        if (this.historyAt < 0) return '';
        const index = this.history.length - 1 - this.historyAt;
        return String(this.history[index] ?? '');
    }

    /**
     * ↑↓ 翻历史（用户 2026-12-26 改，方案 A + 存草稿 + `Alt+↑↓`）✓
     *
     * * 默认：**光标在第一逻辑行** → ↑ 取上一条；**光标在最后一行且正在翻历史**
     *   → ↓ 下一条；其它情况**不拦**，让 textarea 自己移光标 ✓
     *   （多行编辑 / 长文本要移光标时不再被历史吃掉 ✗）
     * * `Alt+↑ / Alt+↓`：不管光标在哪都翻（想快速取上一条时不用先挪光标）✓
     * * 有选区时不拦 → 先让 ↑↓ 折叠选区 ✓
     * * 进历史前把正在写的内容存进 `historyDraft`，↓ 回到最后**还原它** ✓
     *   （以前是清成空串，手写的内容就没了 ✗）
     *
     * @returns 吃掉了这个按键 → true（不拦时返回 false，走默认光标移动）
     */
    private _historyStep(event: KeyboardEvent, step: -1 | 1): boolean {
        const el = this.input;
        if (!this.history.length) return false;
        const value = String(el.value || '');
        // ★ 翻历史后又改过内容（含程序插入 @文件 / 代码块 / 附件）→ 退出历史浏览，
        //   改过的内容当草稿（否则按 ↓ 会把改的东西覆盖掉 ✗）
        if (this.historyAt >= 0 && value !== this._historyText()) {
            this.historyAt = -1;
            this.historyDraft = value;
        }
        const alt = !!event.altKey;
        const hasSelection = (el.selectionStart ?? 0) !== (el.selectionEnd ?? 0);
        if (!alt && hasSelection) return false;
        const caret = Number(el.selectionStart ?? value.length) || 0;
        if (!alt) {
            if (step === -1) {
                // 上面还有一行 → 让光标上移 ✓
                if (value.lastIndexOf('\n', caret - 1) >= 0) return false;
            } else {
                // 下面还有一行 → 让光标下移 ✓
                if (value.indexOf('\n', caret) >= 0) return false;
                if (this.historyAt < 0) return false;   // 没在翻历史 → 不拦
            }
        } else if (step === 1 && this.historyAt < 0) {
            return false;
        }
        if (step === -1) {
            // ★ 第一次往上翻 → 先把当前内容记成草稿 ✓
            if (this.historyAt < 0) this.historyDraft = value;
            this.historyAt = Math.min(this.history.length - 1,
                this.historyAt + 1);
        } else {
            this.historyAt = Math.max(-1, this.historyAt - 1);
        }
        event.preventDefault();
        this.input.value = this.historyAt < 0
            ? this.historyDraft
            : this._historyText();
        const end = this.input.value.length;
        this.input.selectionStart = end;
        this.input.selectionEnd = end;
        return true;
    }

    /** 右键粘贴第一步：记住光标位置 + 让后端把剪贴板读回来 ✓ */
    private requestPaste(): void {
        this.pasteAt = {
            start: this.input.selectionStart ?? this.input.value.length,
            end: this.input.selectionEnd ?? this.input.value.length,
        };
        this.status.textContent = '正在读取剪贴板…';
        this.options.onCommand('pi_paste', { id: this.sessionId });
        window.setTimeout(() => {
            if (this.pasteAt) this.status.textContent = '';
        }, 1500);
    }

    /** 右键粘贴第二步：后端回了剪贴板内容 → 插到刚才的光标处 ✓ */
    applyPaste(text: string, ok = true): void {
        this.pasteAt = null;
        this.status.textContent = '';
        if (!ok || !text) {
            // 后端也读不到（浏览器壳 / 剪贴板空）→ 再试浏览器 API
            const clipboard = navigator.clipboard;
            if (ok === false && clipboard
                && typeof clipboard.readText === 'function') {
                clipboard.readText().then((value) => {
                    if (value) this.insertText(value);
                    else this.options.onToast?.('warning',
                        '剪贴板是空的');
                }).catch(() => this.options.onToast?.('warning',
                    '读不到剪贴板：请用 Ctrl+V 粘贴'));
                return;
            }
            this.options.onToast?.('warning', '读不到剪贴板：请用 Ctrl+V 粘贴');
            return;
        }
        this.insertText(text);
    }

    /** 插到光标处（保留选区替换语义 ✓） */
    private insertText(text: string): void {
        const caret = this.pasteAt || {
            start: this.input.selectionStart ?? this.input.value.length,
            end: this.input.selectionEnd ?? this.input.value.length,
        };
        const value = this.input.value;
        this.input.value = value.slice(0, caret.start) + text
            + value.slice(caret.end);
        const next = caret.start + text.length;
        this.input.selectionStart = next;
        this.input.selectionEnd = next;
        this.input.focus();
        this.onInput();
    }

    private attachFile(): void {
        const context = this.options.context?.() || {};
        if (!context.path) {
            this.options.onToast?.('info', '编辑器里还没有打开的文件');
            return;
        }
        const name = String(context.path).split(/[\\/]/).pop() || 'file.py';
        this.refs.add(name);
        this.input.value += (this.input.value ? ' ' : '') + `@${name}`;
        this.options.onCommand('pi_attach', { path: context.path });
        this.input.focus();
    }

    // ------------------------------------------------------- `/` 命令面板
    /** 输入 `/xxx` → 过滤命令（`/` 后不能有空格）✓ */
    private filterSlash(value: string): PiSlashCommand[] {
        const matched = /^\/([\w-]*)$/.exec(String(value || '').trim());
        if (!matched) return [];
        const needle = matched[1].toLowerCase();
        return PI_COMMANDS.filter((item) =>
            !needle || item.name.toLowerCase().startsWith(needle)
            || item.hint.toLowerCase().includes(needle));
    }

    /**
     * `/` 命令**悬浮窗**定位：贴着输入框上沿（浮起来，不占布局 ✓）
     *
     * 用户 2026-11 反馈：以前命令面板是布局里的一块 flex 子项 → 被压成很矮，
     * 看不到命令 ✗。现在 `position: absolute`，高度按**内容**给、上限 = 对话区
     * 的 60%，并且跟着输入框高度走（拖分隔线时也跟 ✓）。
     */
    private positionSlash(): void {
        const box = this.cmds;
        if (!box) return;
        const height = this.composer?.offsetHeight || 0;
        box.style.bottom = `${Math.round(height) + 6}px`;
        const total = this.element.clientHeight || window.innerHeight;
        if (total > 0) {
            box.style.maxHeight = `${Math.max(180, Math.round(total * 0.6))}px`;
        }
    }

    /** 把命令悬浮窗画出来（`slashAt = -1` 时不画 ✓） */
    private renderSlash(): void {
        const box = this.cmds;
        if (!box) return;
        box.textContent = '';
        if (this.slashAt < 0 || !this.slashRows.length) {
            box.style.display = 'none';
            return;
        }
        // 顶部提示条：怎么用 + 两类命令的区分 ✓
        const head = document.createElement('div');
        head.className = 'desk-pi-cmds-head';
        const title = document.createElement('span');
        title.textContent = 'PI 命令';
        const keysHint = document.createElement('span');
        keysHint.className = 'desk-pi-cmds-keys';
        keysHint.textContent = '↑↓ 选择 · Enter 执行 · Esc 关闭';
        head.append(title, keysHint);
        box.appendChild(head);

        const list = document.createElement('div');
        list.className = 'desk-pi-cmds-list';
        let lastKind = '';
        this.slashRows.forEach((item, index) => {
            // 分组标题（本地命令 / 提示词）→ 一眼看出哪些**不跟模型交互** ✓
            if (item.kind !== lastKind) {
                lastKind = item.kind;
                const label = SLASH_KIND_LABEL[item.kind]
                    || SLASH_KIND_LABEL.local;
                const sec = document.createElement('div');
                sec.className = 'desk-pi-cmds-sec';
                sec.textContent = label.title;
                sec.title = label.tip;
                list.appendChild(sec);
            }
            const label = SLASH_KIND_LABEL[item.kind] || SLASH_KIND_LABEL.local;
            const button = document.createElement('button');
            button.className = 'desk-pi-cmd ' + item.kind
                + (index === this.slashAt ? ' on' : '');
            button.title = `${label.tip}`;
            const name = document.createElement('span');
            name.className = 'desk-pi-cmd-name';
            name.textContent = `/${item.name}`;
            const tag = document.createElement('span');
            tag.className = 'desk-pi-cmd-tag ' + item.kind;
            tag.textContent = label.tag;
            const hint = document.createElement('span');
            hint.className = 'desk-pi-cmd-hint';
            hint.textContent = item.hint;
            button.append(name, tag, hint);
            // mousedown：别让输入框失焦（失焦后 selectionStart 会丢 ✓）
            button.addEventListener('mousedown', (event) => {
                event.preventDefault();
                this.applySlash(item);
            });
            list.appendChild(button);
        });
        box.appendChild(list);
        // 选中项滚进可视区（命令多的时候 ✓）
        const on = list.querySelector('.desk-pi-cmd.on') as HTMLElement | null;
        if (on && on.scrollIntoView) {
            try { on.scrollIntoView({ block: 'nearest' }); } catch { /* */ }
        }
        box.style.display = '';
        this.positionSlash();
    }

    private closeSlash(): void {
        this.slashAt = -1;
        this.slashRows = [];
        if (this.cmds) this.cmds.style.display = 'none';
    }

    /** 选了一个命令：本地动作 / 展开成 prompt 直接发出去 ✓ */
    private applySlash(item: PiSlashCommand): void {
        this.closeSlash();
        this.input.value = '';
        this.onInput();
        if (item.kind === 'prompt') {
            // ★ 「能把命令发送出去」：展开成提示词直接发 ✓
            this.input.value = String(item.text || '');
            this.send();
            this.input.focus();
            return;
        }
        const action = String(item.action || item.name);
        if (action === 'help') {
            this.pushHelp();
        } else if (action === 'stop') {
            this.options.onCommand('pi_stop', { id: this.sessionId });
            this.pushNotice(SLASH_NOTICE.stop);
        } else {
            // ★ 先把「已执行什么命令」写到对话里（以前只有状态栏小字）
            this.pushNotice(SLASH_NOTICE[action] || `/${item.name} · 已执行`);
            this.options.onLocal?.(action, this.sessionId);
        }
        this.input.focus();
    }

    /** `/help`：把命令表贴到对话里（本地消息，不发给模型 ✓） */
    private pushHelp(): void {
        const NL = String.fromCharCode(10);
        const block = (kind: 'local' | 'prompt') => {
            const label = SLASH_KIND_LABEL[kind];
            const rows = PI_COMMANDS.filter((item) => item.kind === kind)
                .map((item) => `- \`/${item.name}\` — ${p8T(item.hint)}`);
            return [`**${p8T(label.title)}**（${p8T(label.tip)}）`,
                ...rows].join(NL);
        };
        this._pushMessageRow({
            role: 'assistant',
            content: p8T('在输入框打 `/` 会浮出命令窗（↑↓ 选 / Enter 执行 / Esc 关闭）。')
                + NL + NL + block('local') + NL + NL + block('prompt'),
            model: '', tools: [],
        });
    }

    private onInput(): void {
        this._syncSendButton();
        const value = this.input.value;
        const caret = this.input.selectionStart ?? value.length;
        const head = value.slice(0, caret);
        // ★ `/` 命令（只在整段就是 `/xxx` 时弹 ✓）
        const slash = this.filterSlash(value);
        if (slash.length) {
            const same = this.slashRows.length === slash.length
                && this.slashRows.every((item, i) => item === slash[i]);
            this.slashRows = slash;
            if (!same || this.slashAt < 0) this.slashAt = 0;
            else if (this.slashAt >= slash.length) this.slashAt = 0;
            this.renderSlash();
            this.hideFiles();
            return;
        }
        if (this.slashAt >= 0) this.closeSlash();
        const matched = /(^|\s)@([\w./-]*)$/.exec(head);
        if (!matched) {
            this.hideFiles();
            return;
        }
        if (this.fileTimer !== undefined) window.clearTimeout(this.fileTimer);
        this.fileTimer = window.setTimeout(() => {
            this.options.onCommand('ai_files', { query: matched[2] || '' });
        }, 180);
    }

    private _anchor(): HTMLElement {
        const anchor = document.createElement('span');
        const box = this.element.getBoundingClientRect();
        anchor.style.cssText = `position:fixed;left:${box.left + 120}px;`
            + `top:${box.bottom - 120}px;width:0;height:0;`;
        document.body.appendChild(anchor);
        window.setTimeout(() => anchor.remove(), 0);
        return anchor;
    }
}
