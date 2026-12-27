/**
 * TerminalView —— **真终端**（xterm.js）的封装 ✓
 *
 * 用户 2026-12-17：编辑器里的终端换成真 PowerShell / CMD（Tab 补全 / 颜色 /
 * vim / top / 全屏 TUI）。后端给的是**真 PTY**（`PtyTerminalSession`）：
 *
 * ```
 * 后端 PtyTerminalSession ── terminal_data(base64) ──► xterm.write(bytes)
 *        ▲                                              │
 *        └──────── terminal_input(原始按键) ◄──── xterm.onData
 * ```
 *
 * 懒加载：第一次点开「终端」页签才插 `<script src="./desk-xterm.js">`
 * （同 `code-editor.ts` 加载 CodeMirror 的做法 ✓ 首屏体积不变）
 */
import { showMenuBelow } from './menu';
import { themeTokens } from './theme';
import { assetVersion } from './lazy-page';

export interface XtermBundle {
    Terminal: any;
    FitAddon: any;
    WebLinksAddon: any;
}

declare global {
    interface Window {
        DeskXterm?: XtermBundle;
        __deskXtermLoading?: Promise<XtermBundle>;
    }
}

/** 动态插 `<script>` 加载 `desk-xterm.js`（只加载一次 ✓） */
export function loadXtermBundle(): Promise<XtermBundle> {
    if (window.DeskXterm?.Terminal) return Promise.resolve(window.DeskXterm);
    if (window.__deskXtermLoading) return window.__deskXtermLoading;
    // xterm 样式也按需加载（不再放 desk.html <head>，减少首屏阻塞）✓
    try {
        if (!document.getElementById('desk-xterm-css')) {
            const link = document.createElement('link');
            link.id = 'desk-xterm-css';
            link.rel = 'stylesheet';
            link.href = `./desk-xterm.css?v=${assetVersion()}`;
            document.head.appendChild(link);
        }
    } catch { /* ignore */ }
    const promise = new Promise<XtermBundle>((resolve, reject) => {
        const script = document.createElement('script');
        script.src = `./desk-xterm.js?v=${assetVersion()}`;
        script.async = true;
        script.onload = () => {
            const bundle = window.DeskXterm;
            if (bundle?.Terminal) resolve(bundle);
            else reject(new Error('desk-xterm.js 加载了但没有挂上全局对象'));
        };
        script.onerror = () => reject(new Error('desk-xterm.js 加载失败'));
        document.head.appendChild(script);
    });
    window.__deskXtermLoading = promise;
    return promise;
}

export interface TerminalViewOptions {
    theme: string;
    fontSize?: number;
    /** 键盘输入（xterm 的 onData）→ 后端 terminal_input ✓ */
    onData?: (data: string) => void;
    /** 终端尺寸变了（fit）→ 后端 terminal_resize ✓ */
    onResize?: (cols: number, rows: number) => void;
    /** 复制（Ctrl+C 有选区 / 右键复制）✓ */
    onCopy?: (text: string) => void;
    /** 粘贴请求（Ctrl+V）：后端读剪贴板 → terminal_paste 回来 ✓ */
    onPasteRequest?: () => void;
    /** 重启终端 ✓ */
    onRestart?: () => void;
    /** 切 shell（菜单交给 editor-panel 画 ✓） */
    onShellMenu?: (anchor: { x: number; y: number }) => void;
    /** 用系统终端打开当前目录 ✓ */
    onSystem?: () => void;
    /** 清屏（只清前端 ✓） */
    onClear?: () => void;
}

/** 主题配色（直接读主题 token：graphite / dark / light / nord / solarized-light ✓） */
function themeOf(theme: string): Record<string, unknown> {
    const t = themeTokens(theme);
    const names = ['black', 'red', 'green', 'yellow', 'blue', 'magenta',
        'cyan', 'white', 'brightBlack', 'brightRed', 'brightGreen',
        'brightYellow', 'brightBlue', 'brightMagenta', 'brightCyan',
        'brightWhite'];
    const ansi: Record<string, string> = {};
    names.forEach((name, index) => {
        ansi[name] = t.terminalAnsi[index] || t.terminalFg;
    });
    return {
        background: t.terminalBg,
        foreground: t.terminalFg,
        cursor: t.terminalCursor,
        cursorAccent: t.terminalCursorAccent,
        selectionBackground: t.terminalSelection,
        // ★ 终端滚动条滑块（xterm 6 自带的自定义滚动条）：以前不给就按前景色
        //   20% 透明算 → 浅色 / 暖色主题下滑块发白、看不清 ?；
        //   这里直接用主题里的滚动条色（和 desk.css 里的
        //   `--desk-scrollbar` 同一个源）→ 五套主题都跟随 ?
        scrollbarSliderBackground: t.scrollbar,
        scrollbarSliderHoverBackground: t.muted,
        scrollbarSliderActiveBackground: t.accent,
        ...ansi,
    };
}

export class TerminalView {
    readonly element: HTMLDivElement;
    private readonly options: TerminalViewOptions;
    private readonly bundle: XtermBundle;
    private term: any = null;
    private fitAddon: any = null;
    private observer: ResizeObserver | null = null;
    private disposed = false;
    /** 还没写完的（构造后立刻来的输出）先攒着，等 xterm 建好 ✓ */
    private queue: Array<string | Uint8Array> = [];
    private lastSize = '';

    constructor(bundle: XtermBundle, options: TerminalViewOptions) {
        this.bundle = bundle;
        this.options = options;
        this.element = document.createElement('div');
        this.element.className = 'desk-editor-xterm';
        this.mount();
    }

    private mount(): void {
        const { Terminal, FitAddon, WebLinksAddon } = this.bundle;
        const width = this.element.clientWidth || 0;
        const fontSize = Math.max(9, Math.min(28,
            Number(this.options.fontSize) || 12.5));
        // 容器还没尺寸时给个保守的 cols（fit 之后会再改 ✓）
        const cols = width ? Math.max(20, Math.floor(width / (fontSize * 0.62)))
            : 80;
        this.term = new Terminal({
            fontFamily: 'Consolas, "Cascadia Mono", Menlo, monospace',
            fontSize,
            lineHeight: 1.15,
            cursorBlink: true,
            scrollback: 4000,
            convertEol: false,
            allowProposedApi: true,
            theme: themeOf(this.options.theme || 'graphite'),
            cols, rows: 20,
        });
        try {
            this.fitAddon = new FitAddon();
            this.term.loadAddon(this.fitAddon);
        } catch { /* 没有 fit 插件也能用（只是不自动改尺寸）✓ */ }
        try {
            this.term.loadAddon(new WebLinksAddon());
        } catch { /* 同上 */ }
        this.term.open(this.element);
        // 键盘输入（含 \r / \x03 / 方向键序列）→ 后端 ✓
        this.term.onData((data: string) => this.options.onData?.(data));
        // 复制 / 粘贴：Ctrl+C 有选区 → 复制；Ctrl+V → 后端剪贴板 ✓
        if (typeof this.term.attachCustomKeyEventHandler === 'function') {
            this.term.attachCustomKeyEventHandler((event: KeyboardEvent) =>
                this.handleKey(event));
        }
        // 右键菜单（复制 / 粘贴 / 清屏 / 重启 / 切 Shell / 系统终端 ✓）
        this.element.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            this.openMenu(event);
        });
        this.flush();
        // 尺寸：容器变了就重新 fit（拖面板 / 窗口 resize ✓）
        try {
            if (typeof ResizeObserver !== 'undefined') {
                this.observer = new ResizeObserver(() => this.fit());
                this.observer.observe(this.element);
            }
        } catch { /* ignore */ }
        window.setTimeout(() => this.fit(), 30);
    }

    /** Ctrl+C 有选区 → 复制；Ctrl+V → 后端剪贴板 ✓（返回 false 表示别交给 xterm） */
    private handleKey(event: KeyboardEvent): boolean {
        if (event.type !== 'keydown') return true;
        const key = String(event.key || '').toLowerCase();
        const ctrl = event.ctrlKey || event.metaKey;
        if (!ctrl) return true;
        if (key === 'c') {
            const selected = String(this.term?.getSelection?.() || '');
            if (event.shiftKey || selected) {
                if (selected) {
                    this.options.onCopy?.(selected);
                    try { this.term.clearSelection(); } catch { /* ignore */ }
                }
                return false;                 // 别让 xterm 发 \x03 ✓
            }
            return true;                      // 没选区 → 当真 Ctrl+C（\x03）✓
        }
        if (key === 'v') {
            this.options.onPasteRequest?.();
            return false;
        }
        return true;
    }

    private openMenu(event: MouseEvent): void {
        const selected = String(this.term?.getSelection?.() || '');
        const anchor = document.createElement('span');
        anchor.style.cssText = `position:fixed;left:${event.clientX}px;`
            + `top:${event.clientY}px;width:0;height:0;`;
        document.body.appendChild(anchor);
        const item = (label: string, run: () => void) => ({
            label, run: () => { anchor.remove(); run(); },
        });
        const rows: Array<Record<string, unknown>> = [
            {
                label: '复制',
                run: () => {
                    if (selected) this.options.onCopy?.(selected);
                    anchor.remove();
                },
            },
            item('粘贴', () => this.options.onPasteRequest?.()),
            { separator: true, label: '', run: () => { /* separator */ } },
            item('清屏', () => {
                this.clear();
                this.options.onClear?.();
            }),
            item('重启终端', () => this.options.onRestart?.()),
            item('切换 Shell…', () => this.options.onShellMenu?.(
                { x: event.clientX, y: event.clientY })),
            item('在系统终端打开', () => this.options.onSystem?.()),
        ];
        showMenuBelow(anchor, rows as never);
        window.setTimeout(() => anchor.remove(), 0);
    }

    /** 写文本（管道模式 / 提示信息 ✓） */
    write(text: string): void {
        const value = String(text ?? '');
        if (!value) return;
        if (!this.term) {
            this.queue.push(value);
            return;
        }
        this.term.write(value);
    }

    /** 写 **base64 的原始字节**（PTY 输出 ✓ — xterm 自己按 UTF-8 解） */
    writeBase64(b64: string): void {
        const raw = String(b64 || '');
        if (!raw) return;
        let bytes: Uint8Array;
        try {
            const binary = atob(raw);
            bytes = new Uint8Array(binary.length);
            for (let index = 0; index < binary.length; index += 1) {
                bytes[index] = binary.charCodeAt(index);
            }
        } catch { return; }
        if (!this.term) {
            this.queue.push(bytes);
            return;
        }
        this.term.write(bytes);
    }

    /** 粘贴一段文本（后端剪贴板 / 右键粘贴 ✓） */
    paste(text: string): void {
        const value = String(text ?? '');
        if (!value) return;
        this.options.onData?.(value);
    }

    private flush(): void {
        const pending = this.queue;
        this.queue = [];
        for (const item of pending) {
            if (typeof item === 'string') this.term.write(item);
            else this.term.write(item);
        }
    }

    /** 按容器尺寸重排（同时把 cols/rows 报给后端 ✓） */
    fit(): void {
        if (this.disposed || !this.term) return;
        try {
            if (this.element.clientWidth < 4 || this.element.clientHeight < 4) {
                return;
            }
            this.fitAddon?.fit?.();
        } catch { /* ignore */ }
        const cols = Number(this.term.cols) || 0;
        const rows = Number(this.term.rows) || 0;
        if (!cols || !rows) return;
        const key = `${cols}x${rows}`;
        if (key === this.lastSize) return;
        this.lastSize = key;
        this.options.onResize?.(cols, rows);
    }

    clear(): void {
        try { this.term?.clear?.(); } catch { /* ignore */ }
    }

    focus(): void {
        try { this.term?.focus?.(); } catch { /* ignore */ }
    }

    setTheme(theme: string): void {
        if (!this.term) return;
        try {
            this.term.options.theme = themeOf(theme || 'graphite');
        } catch { /* ignore */ }
    }

    setFontSize(px: number): void {
        const size = Math.max(9, Math.min(28, Number(px) || 12.5));
        if (!this.term) return;
        try {
            this.term.options.fontSize = size;
            this.fit();
        } catch { /* ignore */ }
    }

    get cols(): number {
        return Number(this.term?.cols) || 0;
    }

    get rows(): number {
        return Number(this.term?.rows) || 0;
    }

    dispose(): void {
        this.disposed = true;
        try { this.observer?.disconnect(); } catch { /* ignore */ }
        this.observer = null;
        try { this.term?.dispose?.(); } catch { /* ignore */ }
        this.term = null;
        try { this.element.remove(); } catch { /* ignore */ }
    }
}

/**
 * 建一个 xterm 终端视图（**加载失败返回 null** → 调用方用老的行输入 UI ✓）
 */
export async function createTerminalView(
        options: TerminalViewOptions): Promise<TerminalView | null> {
    let bundle: XtermBundle;
    try {
        bundle = await loadXtermBundle();
    } catch {
        return null;
    }
    try {
        return new TerminalView(bundle, options);
    } catch {
        return null;
    }
}
