/**
 * CodeEditor —— CodeMirror 6 的薄封装（**懒加载** ✓）
 *
 * `desk.js` 是 IIFE，没法在内部做代码分割 → 编辑器单独打成 `desk-editor.js`
 * （也是 IIFE，全局 `DeskCodeEditor`）。这里只做：
 *
 * 1. 第一次 `mount()` 时插 `<script src="./desk-editor.js?...">` 并等它 ready；
 * 2. 把 `mount / setValue / focus / destroy` 转发过去。
 *
 * 结果：首屏 `desk.js` 体积不变，没点开「代码」页签就**永远不下载**编辑器 ✓
 */

import { assetVersion } from './lazy-page';

export interface CodeEditorOptions {
    parent: HTMLElement;
    value?: string;
    theme?: 'light' | 'dark';
    onChange?: (value: string) => void;
    onSave?: () => void;
    /** 文件绝对路径（LSP 的 documentUri ✓） */
    path?: string;
    /** LSP 服务地址（后端 `minibt/desk/lsp.py` 起在 127.0.0.1 随机端口）✓ */
    lsp?: { url: string; root: string };
    /** LSP 状态（编辑器状态栏显示 ✓） */
    onLspStatus?: (text: string, level?: 'ok' | 'error' | 'off') => void;
    /** 跨文件跳转（F12 / Ctrl+点击 命中别的文件 ✓） */
    onOpenLocation?: (path: string, line: number) => void;
    /** 光标位置（状态栏 行/列 ✓） */
    onCursor?: (line: number, column: number) => void;
    /** 只读（指标源码预览 ✓） */
    readOnly?: boolean;
    /** 行号左侧断点栏点击（0 基行号；v1.3.7 断点调试 ✓） */
    onGutterClick?: (line: number) => void;
    // ★ 外观 / 行为选项（设置 → 编辑器 ✓ 2026-12-24）
    wordWrap?: boolean;
    lineNumbers?: boolean;
    highlightLine?: boolean;
    autoCloseBrackets?: boolean;
    tabSize?: number;
    minimap?: boolean;
    /** 键位方案（default / vscode / vim ✓） */
    keymap?: 'default' | 'vscode' | 'vim';
    /** 诊断数量变化（状态栏问题徽标 ✓） */
    onDiagnostics?: (count: number) => void;
    /** 编辑器内操作提示（快速修复等 ✓） */
    onNotify?: (text: string) => void;
}

interface EditorHandle {
    getValue(): string;
    setValue(text: string): void;
    focus(): void;
    destroy(): void;
    getSelection(): string;
    insert(text: string): void;
    selectAll(): void;
    /** v1.3.7：断点 / 字号 / 选区 / 重命名 / 引用（desk-editor.js 提供 ✓） */
    setBreakpoints?: (lines: number[]) => void;
    setFontSize?: (px: number) => void;
    getSelectionRange?: () => { from: number; to: number; text: string };
    replaceSelection?: (text: string) => void;
    renameSymbol?: (newName: string) => Promise<{
        ok: boolean; changed: number; others: string[]; error?: string }>;
    findReferences?: () => Promise<Array<{
        path: string; line: number; name: string }>>;
    jumpToLine?: (line: number) => void;
    revealLocation?: (opts: {
        line: number; column?: number; endLine?: number;
        endColumn?: number; action?: string;
    }) => void;
    showDiff?: (original: string, interactive?: boolean) => void;
    clearDiff?: () => void;
    format?: () => void;
    getDiagnostics?: () => Array<{
        line: number; column: number; severity: string; message: string;
    }>;
    setKeymapPreset?: (preset: 'default' | 'vscode' | 'vim') => void;
    quickFix?: () => Promise<boolean>;
    renameSymbolPreview?: (newName: string) => Promise<{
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
    applyEdits?: (edits: Array<Record<string, unknown>>) => number;
}

interface EditorBundle {
    ready?: boolean;
    mount: (spec: CodeEditorOptions) => EditorHandle;
}

declare global {
    interface Window {
        DeskCodeEditor?: EditorBundle;
        __deskEditorLoading?: Promise<EditorBundle>;
    }
}

/** 提前 preload 编辑器按需 chunk（和主编辑器包并行下载 ✓） */
function preloadAsset(file: string, marker: string): void {
    try {
        if (document.querySelector(`link[data-desk-preload="${marker}"]`)) {
            return;
        }
        const link = document.createElement('link');
        link.rel = 'prefetch';
        link.as = 'script';
        link.href = `./${file}?v=${assetVersion()}`;
        link.dataset.deskPreload = marker;
        document.head.appendChild(link);
    } catch { /* ignore */ }
}

function needsLangs(path?: string): boolean {
    const name = String(path || '').toLowerCase();
    return name.endsWith('.md') || name.endsWith('.markdown')
        || name.endsWith('.json');
}

function needsPython(path?: string): boolean {
    const name = String(path || '').toLowerCase();
    return !name || name.endsWith('.py') || name.endsWith('.pyi');
}

/** 动态插 `<script>` 加载 `desk-editor.js`（只加载一次 ✓） */
function loadBundle(path?: string, hasLsp = false): Promise<EditorBundle> {
    if (window.DeskCodeEditor?.mount) {
        return Promise.resolve(window.DeskCodeEditor);
    }
    if (window.__deskEditorLoading) return window.__deskEditorLoading;
    if (needsLangs(path)) preloadAsset('desk-editor-langs.js', 'langs');
    if (hasLsp && needsPython(path)) preloadAsset('desk-editor-lsp.js', 'lsp');
    const promise = new Promise<EditorBundle>((resolve, reject) => {
        const script = document.createElement('script');
        script.src = `./desk-editor.js?v=${assetVersion()}`;
        script.async = true;
        script.onload = () => {
            const bundle = window.DeskCodeEditor;
            if (bundle?.mount) resolve(bundle);
            else reject(new Error('desk-editor.js 加载了但没有挂上全局对象'));
        };
        script.onerror = () => reject(new Error('desk-editor.js 加载失败'));
        document.head.appendChild(script);
    });
    window.__deskEditorLoading = promise;
    return promise;
}

export class CodeEditor {
    /** 底层句柄（大纲 / 跳行 / 格式化要用 ✓，未 mount 时为 null） */
    public handle: EditorHandle | null = null;
    private loading: Promise<void> | null = null;
    private buffer: string;
    readonly options: CodeEditorOptions;

    constructor(options: CodeEditorOptions) {
        this.options = options;
        this.buffer = options.value || '';
    }

    /** 第一次调用才真正下载 / 初始化 CodeMirror ✓ */
    async mount(): Promise<void> {
        if (this.handle) return;
        if (this.loading) return this.loading;
        this.loading = (async () => {
            const bundle = await loadBundle(this.options.path,
                !!this.options.lsp?.url);
            this.handle = bundle.mount({
                ...this.options,
                value: this.buffer,
            });
            this.buffer = '';
        })();
        return this.loading;
    }

    get value(): string {
        return this.handle ? this.handle.getValue() : this.buffer;
    }

    setValue(text: string): void {
        this.buffer = text;
        this.handle?.setValue(text);
    }

    focus(): void {
        this.handle?.focus();
    }

    /** 跟随 PI 智能体位置：滚动 + 高亮，不抢输入焦点 ✓ */
    revealLocation(opts: {
        line: number; column?: number; endLine?: number;
        endColumn?: number; action?: string;
    }): void {
        this.handle?.revealLocation?.(opts);
    }

    /** 显示 unified diff（只读；原文档 vs 当前文档）✓ */
    showDiff(original: string, interactive = false): void {
        this.handle?.showDiff?.(original, interactive);
    }

    /** 关闭 diff 视图 ✓ */
    clearDiff(): void {
        this.handle?.clearDiff?.();
    }

    /** 选中文本（右键剪切 / 复制 ✓） */
    getSelection(): string {
        return this.handle?.getSelection() || '';
    }

    /** 替换选区 / 插入（粘贴 ✓） */
    insert(text: string): void {
        this.handle?.insert(text);
    }

    selectAll(): void {
        this.handle?.selectAll();
    }

    /** 建这个编辑器时有没有连上 LSP（没有 → 后端 LSP 起来后可以补连 ✓） */
    get hasLsp(): boolean {
        return !!this.options.lsp?.url;
    }

    /**
     * 后端 LSP 晚到 / 重连：**带上 LSP 重建**同一个编辑器（内容 / 路径不变 ✓）
     *
     * ★ 用户实测 2026-11-18：状态栏一直「LSP 未启用」，补全 / 悬停全都没了 ——
     *   因为编辑器是在 `lsp` 补丁到达**之前**建的，`spec.lsp` 是空的，
     *   之后也不会自己重连 ✗
     */
    attachLsp(lsp: { url: string; root: string }, force = false): boolean {
        if (!lsp?.url) return false;
        // 已经连着同一个地址 → 不用动；地址变了（服务重启）/ force → 重连 ✓
        if (this.hasLsp && !force && this.options.lsp?.url === lsp.url) {
            return false;
        }
        const text = this.value;
        this.destroy();
        this.options.lsp = lsp;
        this.buffer = text;
        void this.mount();
        return true;
    }

    /** 主题变了：内容保留，重建一个（CodeMirror 主题是编译进 extensions 的） */
    setTheme(theme: 'light' | 'dark'): void {
        if (this.options.theme === theme) return;
        const text = this.value;
        this.destroy();
        this.options.theme = theme;
        this.buffer = text;
        void this.mount();
    }

    destroy(): void {
        try {
            this.handle?.destroy();
        } catch {
            /* ignore */
        }
        this.handle = null;
        this.loading = null;
    }
}
