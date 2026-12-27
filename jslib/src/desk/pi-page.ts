/**
 * PiPage —— **PI 独立界面**（v1.3.7-38）
 *
 * 需求：只想「跟 AI 对话 + 编辑代码」时，不必先开本地图表 / 实时图表。
 * 所以这里就是**一个编辑器实例**（同一套 `EditorPanel`），只是：
 *
 * | 差异 | 做法 |
 * | --- | --- |
 * | 工具栏「加到图表 / 只读叠加 / 策略管理 / 策略回测 / 参数优化 / 策略实盘 / 停止实盘 / 帮助」 | 隐藏（`variant: 'pi'`） |
 * | 编辑器 / 资源管理器右键里的「加到图表」 | 隐藏 |
 * | 左栏默认 | 打开 **PI 会话**（不是资源管理器） |
 * | 右侧没有会话时 | 显示**初始化页**（不是页签；一发送就新建会话 ✓） |
 *
 * 入口：首页工作区（预警中心下面）+ 顶栏「＋ → PI 助手」。
 */
import { EditorPanel } from './editor-panel-loader';

export interface PiPageOptions {
    theme: 'light' | 'dark';
    version?: string;
    onCommand: (cmd: string, payload?: unknown) => void;
    onToast?: (level: string, text: string, actions?: unknown[],
               detail?: string, placement?: 'bottom' | 'top') => void;
    lsp?: () => {
        url: string; root: string;
        minibtPath?: string; sysPathCount?: number;
    } | undefined;
    formatOnSave?: boolean;
    keymap?: string;
    editorOptions?: {
        wordWrap?: boolean; lineNumbers?: boolean; highlightLine?: boolean;
        autoCloseBrackets?: boolean; tabSize?: number; minimap?: boolean;
    };
    /** pi（命令行）版本，`pi --version`（和 minibt 版本不是一回事 ✓） */
    piVersion?: string;
    /** 上次用的目录（`settings.pi_root`；空 = 用后端默认 ✓） */
    rootHint?: string;
}

export class PiPage {
    readonly element: HTMLDivElement;
    readonly editorPanel: EditorPanel;
    private readonly options: PiPageOptions;
    private readonly observer: ResizeObserver | null = null;
    private resizeHandler: (() => void) | null = null;

    constructor(options: PiPageOptions) {
        this.options = options;
        this.element = document.createElement('div');
        this.element.className = 'desk-pi-page';
        this.editorPanel = new EditorPanel({
            theme: options.theme,
            variant: 'pi',
            piEnabled: true,
            onCommand: (cmd, payload) => options.onCommand(cmd, payload),
            onToast: (level, text, _actions, _detail, placement) => {
                options.onToast?.(level, text, undefined, undefined,
                                  placement === 'top' ? 'top' : 'bottom');
            },
            lsp: () => options.lsp?.(),
            formatOnSave: options.formatOnSave,
            keymap: options.keymap,
            editorOptions: options.editorOptions,
            // ★ 初始化页右上角版本号：desk = minibt、pi = pi CLI（1.5.1 ✓）
            version: options.version,
            piVersion: options.piVersion,
            allowLive: false,
            // ★ 目录独立：PI 页有自己的 `pi_root`（和资源管理器分开 ✓）
            piRoot: true,
            rootHint: options.rootHint || '',
        });
        this.element.appendChild(this.editorPanel.element);
        // ★ 最大化 / 缩放时页面根容器尺寸变化 → 主动让编辑器 / 对话重排 ✓
        //   （用户实测：PI 输出流式刷新期间最大化，右侧 / 下方会留白，
        //    输出结束后才恢复。ResizeObserver 不依赖 window resize 事件，稳 ✓）
        try {
            if (typeof ResizeObserver !== 'undefined') {
                this.observer = new ResizeObserver(() => this.resize());
                this.observer.observe(this.element);
            }
        } catch { /* 老内核 / 测试 stub */ }
        try {
            this.resizeHandler = () => this.resize();
            window.addEventListener('resize', this.resizeHandler);
        } catch { /* ignore */ }
        // ★ 程序退出前把 PI 布局（左栏宽度 / 输入框高度 / 上次的会话）存下来 ✓
        try {
            window.addEventListener('beforeunload', () => {
                this.editorPanel.flushPiLayout();
            });
        } catch { /* ignore */ }
    }

    show(): void {
        this.element.style.display = 'flex';
        this.editorPanel.show();
        this.resize();
    }

    /** 窗口最大化 / 缩放后强制编辑器铺满（streaming 时也生效 ✓） */
    resize(): void {
        this.element.style.width = '100%';
        this.element.style.height = '100%';
        this.editorPanel.resize?.();
    }

    hide(): void {
        // ★ 关掉 PI 页 → 存一次布局 + 上次打开的会话 / 文件 ✓
        try { this.editorPanel.hide(); } catch { /* ignore */ }
        this.element.style.display = 'none';
    }

    destroy(): void {
        try { this.editorPanel.flushPiLayout(); } catch { /* ignore */ }
        try { this.observer?.disconnect(); } catch { /* ignore */ }
        if (this.resizeHandler) {
            window.removeEventListener('resize', this.resizeHandler);
            this.resizeHandler = null;
        }
        try {
            (this.editorPanel as unknown as { destroy?: () => void })
                .destroy?.();
        } catch { /* ignore */ }
        this.element.remove();
    }

    applyTheme(theme: 'light' | 'dark'): void {
        this.options.theme = theme;
        this.editorPanel.setTheme(theme);
    }

    /** 兼容图表页的接口（app.ts 里统一调 `setSettings` ✓） */
    setSettings(values: Record<string, unknown>): void {
        const font = Number(values.editor_font_size || 0);
        if (font) this.editorPanel.setFontSize(font);
        this.editorPanel.applyEditorSettings?.(values);
        // ★ 用户 2026-11 要求：PI 布局（左栏宽度 / 输入框高度 / 上次的会话或文件）✓
        this.editorPanel.applyPiLayout(values);
        // ★ 设置 → PI 助手：记录上限 / 刷新间隔 / 字号 / 输入框高度等 ✓
        (this.editorPanel as unknown as {
            setPiSettings?: (vals: Record<string, unknown>) => void;
        }).setPiSettings?.(values);
    }

    /** 兼容：图表页用 `openEditor()` 切到编辑器 ✓ */
    openEditor(): void { this.show(); }
}
