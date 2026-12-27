/**
 * ChartSidePi —— 图表右侧栏里的 **PI 会话页**（独立于 PI 助手页 / 编辑器 / 悬浮球）
 *
 * 只支持 PI 会话：
 *   - 顶部工具栏：会话下拉切换 + 新建 / 刷新 / 更多（默认会话 / 弹出入口）；
 *   - 主体复用完整 `PiChat`（历史 / 流式 / 工具卡 / 附件 / 模型 / 强度 / 权限 / 压缩）；
 *   - 输入框下方按钮只保留「模型 / 强度 / 权限 / 压缩 / 用量」（隐藏无用的 @ / 语音）；
 *   - 会话里点文件链接 → 后端 `editor_open` 读文件 → 在本页内部以
 *     「指标和策略」同款**只读原始码**预览显示（不打开编辑器 / 其它文件页）。
 */
import { CodeEditor } from './code-editor';
import { createLazyPiChat } from './pi-chat-loader';
import type { PiChat, PiChatOptions, PiDraft } from './pi-chat';
import { showMenuBelow, type MenuItem } from './menu';
import { ct, ctf } from './chart-text-i18n';

export interface ChartSidePiOptions {
    onCommand: (cmd: string, payload?: unknown) => void;
    onToast?: (level: string, text: string) => void;
    onOpenPiAssistant?: (path?: string, line?: number) => void;
    onOpenEditorPi?: (path?: string, line?: number) => void;
    onOpenPiFloat?: () => void;
    /** 设置页（PI 助手 / 编辑器 / 主题）—— 新会话建出来时读取 ✓ */
    getSettings?: () => Record<string, unknown>;
    getTheme?: () => 'light' | 'dark';
}

interface PiSessionRow {
    id?: string;
    title?: string;
    name?: string;
    pinned?: boolean;
    default?: boolean;
    [key: string]: unknown;
}

interface PendingPreview {
    line: number;
    timer: number;
}

function previewKey(path: string): string {
    const text = String(path || '').trim().replace(/\\/g, '/');
    return /^[A-Za-z]:/.test(text) ? text.toLowerCase() : text;
}

function baseName(path: string): string {
    const text = String(path || '').replace(/\\/g, '/');
    const at = text.lastIndexOf('/');
    return at >= 0 ? text.slice(at + 1) : text;
}

export class ChartSidePi {
    readonly element: HTMLDivElement;
    private readonly options: ChartSidePiOptions;
    private readonly select: HTMLSelectElement;
    private readonly stage: HTMLDivElement;
    private readonly empty: HTMLDivElement;
    private readonly emptyText: HTMLSpanElement;
    private readonly chats = new Map<string, PiChat>();
    private readonly chatWraps = new Map<string, HTMLDivElement>();
    private rows: PiSessionRow[] = [];
    private defaultSession = '';
    private currentSessionId = '';
    private piDir = '';
    private sessionsLoaded = false;
    private started = false;
    private openDefaultPending = false;
    private pendingNewSession = false;
    private modelsPatch: Record<string, unknown> | null = null;
    private readonly drafts: Record<string, PiDraft> = {};
    private readonly histories: Record<string, string[]> = {};
    private readonly pendingPreview = new Map<string, PendingPreview>();
    private sourceView: HTMLDivElement | null = null;
    private sourceEditor: CodeEditor | null = null;
    private sourceLine = 0;
    private sourceKeyHandler: ((event: KeyboardEvent) => void) | null = null;

    constructor(options: ChartSidePiOptions) {
        this.options = options;
        this.element = document.createElement('div');
        this.element.className = 'desk-side-pi';

        const toolbar = document.createElement('div');
        toolbar.className = 'desk-side-pi-toolbar';
        this.select = document.createElement('select');
        this.select.className = 'desk-side-pi-sessions';
        this.select.title = ct('切换会话');
        this.select.setAttribute('aria-label', ct('切换会话'));
        this.select.addEventListener('change', () => {
            const id = String(this.select.value || '');
            if (id) this.openSession(id);
        });
        const newButton = this._button('＋', ct('新建会话'), () => this.newSession());
        newButton.className = 'desk-side-pi-btn desk-side-pi-new';
        const refreshButton = this._button('↻', ct('刷新会话列表'),
            () => this.requestSessions());
        const moreButton = this._button('⋯', ct('更多操作'),
            () => this._openMoreMenu(moreButton));
        toolbar.append(this.select, newButton, refreshButton, moreButton);

        this.stage = document.createElement('div');
        this.stage.className = 'desk-side-pi-stage';
        this.empty = document.createElement('div');
        this.empty.className = 'desk-side-pi-empty';
        this.empty.style.display = 'none';
        this.emptyText = document.createElement('span');
        this.emptyText.className = 'desk-side-pi-empty-text';
        const emptyNew = document.createElement('button');
        emptyNew.type = 'button';
        emptyNew.className = 'desk-side-pi-new-btn';
        emptyNew.textContent = ct('新建会话');
        emptyNew.addEventListener('click', () => this.newSession());
        this.empty.append(this.emptyText, emptyNew);
        this.stage.appendChild(this.empty);

        this.element.append(toolbar, this.stage);
        this.renderSessions();
    }

    private _button(label: string, title: string,
                    run: () => void): HTMLButtonElement {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'desk-side-pi-btn';
        button.textContent = label;
        button.title = title;
        button.setAttribute('aria-label', title);
        button.addEventListener('click', run);
        return button;
    }

    // ------------------------------------------------------------- 生命周期
    start(): void {
        if (this.started) return;
        this.started = true;
        this.options.onCommand('pi_status', {});
        this.options.onCommand('pi_models', {});
        this.requestSessions();
    }

    requestSessions(): void {
        this.options.onCommand('pi_sessions', { pi: true });
    }

    /** 外部（工具栏 / 右侧栏菜单「侧栏打开」/ 恢复侧栏页）→ 打开默认会话 ✓ */
    openDefaultSession(): void {
        this.start();
        const id = this._resolveDefaultId();
        if (id) {
            this.openDefaultPending = false;
            this.openSession(id);
            return;
        }
        this.openDefaultPending = true;
        if (!this.sessionsLoaded || !this.rows.length) {
            this.showEmpty('正在读取 PI 会话…');
        }
        this.requestSessions();
    }

    private _resolveDefaultId(): string {
        const ids = this.rows.map((row) => String(row.id || '')).filter(Boolean);
        if (this.defaultSession && ids.includes(this.defaultSession)) {
            return this.defaultSession;
        }
        const flagged = this.rows.find((row) => row.default === true);
        if (flagged && flagged.id) return String(flagged.id);
        return ids[0] || '';
    }

    newSession(): void {
        this.start();
        this.pendingNewSession = true;
        this.options.onCommand('pi_new_session', {
            cwd: this.piDir || '',
            title: '',
        });
    }

    openSession(id: string, session?: Record<string, unknown>): void {
        const key = String(id || '');
        if (!key) return;
        this.currentSessionId = key;
        this.openDefaultPending = false;
        let chat = this.chats.get(key);
        if (!chat) {
            chat = this._createChat(key);
            this.chats.set(key, chat);
            const wrap = document.createElement('div');
            wrap.className = 'desk-side-pi-chat-wrap';
            wrap.appendChild(chat.element);
            this.chatWraps.set(key, wrap);
            this.stage.appendChild(wrap);
            if (!session) this.options.onCommand('pi_history', { id: key });
        }
        for (const [sid, wrap] of this.chatWraps) {
            wrap.style.display = sid === key ? '' : 'none';
        }
        if (session) chat.bind(session);
        this.empty.style.display = 'none';
        this.renderSessions();
    }

    private _createChat(id: string): PiChat {
        const settings = (this.options.getSettings?.() || {}) as
            Record<string, unknown>;
        const draft = this.drafts[id]
            || ((settings.pi_drafts as Record<string, PiDraft> | undefined)?.[id]);
        const storedHistory = this.histories[id]
            || ((settings.pi_input_history as
                Record<string, string[]> | undefined)?.[id]);
        const chatOptions: PiChatOptions = {
            settings: settings as never,
            chips: ['model', 'effort', 'permission', 'compress', 'usage'],
            iconChips: true,
            onCommand: (cmd, payload) => this.options.onCommand(cmd, payload),
            onToast: (level, text) => this.options.onToast?.(level, text),
            onOpenFile: (path, line) => this.openFile(path, line || 0),
            onLocal: (action, sid) => this.localAction(action, sid),
            draft: draft as never,
            onDraft: (value) => { this.drafts[id] = value; },
            history: Array.isArray(storedHistory) ? storedHistory.slice() : [],
            onHistoryChange: (items) => { this.histories[id] = items.slice(); },
            composerHeight: Number(settings.pi_input_height || 0) || 0,
            composerRatio: Number(settings.pi_input_ratio || 0) || 0,
            context: () => ({}),
        };
        const chat = createLazyPiChat(id, chatOptions);
        if (this.modelsPatch) {
            chat.setModels(this.modelsPatch as never);
        }
        return chat;
    }

    private localAction(action: string, sessionId = ''): void {
        const key = String(sessionId || this.currentSessionId || '');
        if (action === 'new') {
            this.newSession();
            return;
        }
        if (action === 'compress') {
            if (key) this.options.onCommand('pi_compress', { id: key });
            return;
        }
        if (action === 'models' || action === 'skills') {
            this.options.onToast?.('info', ct(action === 'models'
                ? '模型管理请在 PI 助手中配置'
                : '技能管理请在 PI 助手中配置'));
        }
    }

    setPiSettings(values: Record<string, unknown>): void {
        for (const chat of this.chats.values()) {
            try {
                (chat as unknown as {
                    applyPiSettings?: (vals: Record<string, unknown>) => void;
                }).applyPiSettings?.(values);
            } catch { /* ignore */ }
        }
    }

    private renderSessions(): void {
        this.select.textContent = '';
        if (!this.rows.length) {
            const option = document.createElement('option');
            option.value = '';
            option.textContent = this.sessionsLoaded
                ? ct('（没有会话）') : ct('正在读取 PI 会话…');
            option.disabled = true;
            this.select.appendChild(option);
            this.select.value = '';
            return;
        }
        const defaultId = this.defaultSession
            || String((this.rows.find((row) => row.default === true) || {}).id
                || '');
        for (const row of this.rows) {
            const id = String(row.id || '');
            if (!id) continue;
            const option = document.createElement('option');
            option.value = id;
            const title = String(row.title || row.name || id || 'PI');
            const mark = id === defaultId ? '◎ ' : '';
            option.textContent = (row.pinned === true ? '📌 ' : '') + mark + title;
            option.title = row.default === true || id === defaultId
                ? `${title} · ${ct('默认会话')}` : title;
            this.select.appendChild(option);
        }
        const ids = this.rows.map((row) => String(row.id || ''));
        const active = ids.includes(this.currentSessionId)
            ? this.currentSessionId
            : (ids.includes(defaultId) ? defaultId : (ids[0] || ''));
        this.select.value = active;
    }

    private showEmpty(message = '还没有 PI 会话'): void {
        this.emptyText.textContent = ct(message);
        this.empty.style.display = '';
    }

    /** 本页专用：只读原始码预览（不打开编辑器 / 不跳其它文件页）✓ */
    openFile(path: string, line = 0): void {
        const target = String(path || '').trim();
        if (!target) return;
        const key = previewKey(target);
        const old = this.pendingPreview.get(key);
        if (old) window.clearTimeout(old.timer);
        const timer = window.setTimeout(() => {
            const current = this.pendingPreview.get(key);
            if (current && current.timer === timer) this.pendingPreview.delete(key);
        }, 10000);
        this.pendingPreview.set(key, {
            line: Math.max(0, Number(line) || 0), timer,
        });
        this.options.onCommand('editor_open', { path: target });
    }

    /** app.ts 收到 `editor_file` 补丁时调用：命中本页待打开的路径才消费 ✓ */
    previewEditorFile(file: Record<string, unknown>): boolean {
        const path = String((file || {}).path || '');
        if (!path) return false;
        const key = previewKey(path);
        const pending = this.pendingPreview.get(key);
        if (!pending) return false;
        window.clearTimeout(pending.timer);
        this.pendingPreview.delete(key);
        this.showSourcePreview(file || {}, pending.line);
        return true;
    }

    private showSourcePreview(file: Record<string, unknown>, line: number): void {
        this.closeSourcePreview();
        this.sourceLine = Math.max(0, Number(line) || 0);
        const path = String(file.path || '');
        const name = String(file.name || baseName(path) || '指标');
        const text = String(file.text ?? '（没有源码）');
        const box = document.createElement('div');
        box.className = 'desk-tv-source desk-side-pi-source';
        const head = document.createElement('div');
        head.className = 'desk-tv-source-head';
        const title = document.createElement('span');
        title.className = 'desk-tv-source-title';
        title.textContent = ctf('{v1} · 原始码（只读）', { v1: name });
        const edit = document.createElement('button');
        edit.className = 'desk-tv-source-copy desk-side-pi-source-open';
        edit.textContent = ct('编辑');
        edit.title = ct('在编辑器中打开');
        edit.setAttribute('aria-label', ct('在编辑器中打开'));
        edit.addEventListener('click', () =>
            this.options.onOpenEditorPi?.(path, this.sourceLine));
        const assistant = document.createElement('button');
        assistant.className = 'desk-tv-source-copy desk-side-pi-source-open';
        assistant.textContent = 'PI';
        assistant.title = ct('在 PI 助手中打开');
        assistant.setAttribute('aria-label', ct('在 PI 助手中打开'));
        assistant.addEventListener('click', () =>
            this.options.onOpenPiAssistant?.(path, this.sourceLine));
        const copy = document.createElement('button');
        copy.className = 'desk-tv-source-copy';
        copy.textContent = ct('⧉ 复制');
        copy.title = ct('复制当前代码');
        copy.addEventListener('click', () => { void this.copyText(text); });
        const close = document.createElement('button');
        close.className = 'desk-tv-source-close';
        close.textContent = '✕';
        close.title = ct('关闭（Esc）');
        close.addEventListener('click', () => this.closeSourcePreview());
        head.append(title, edit, assistant, copy, close);
        const body = document.createElement('div');
        body.className = 'desk-tv-source-body';
        box.append(head, body);
        this.element.appendChild(box);
        this.sourceView = box;
        if (String(file.kind || '') === 'image' && file.data) {
            box.classList.add('image');
            const img = document.createElement('img');
            img.className = 'desk-side-pi-source-img';
            img.src = String(file.data || '');
            img.alt = name;
            body.appendChild(img);
        } else {
            const editor = new CodeEditor({
                parent: body,
                value: text,
                theme: this.options.getTheme?.() || 'dark',
                readOnly: true,
                path,
            });
            void editor.mount().then(() => {
                if (line > 0) editor.handle?.jumpToLine?.(line);
            }).catch(() => undefined);
            this.sourceEditor = editor;
        }
        const onKey = (event: KeyboardEvent): void => {
            if (event.key === 'Escape') this.closeSourcePreview();
        };
        this.sourceKeyHandler = onKey;
        document.addEventListener('keydown', onKey);
        box.addEventListener('keydown', onKey);
    }

    closeSourcePreview(): void {
        if (this.sourceKeyHandler) {
            document.removeEventListener('keydown', this.sourceKeyHandler);
            this.sourceKeyHandler = null;
        }
        try { this.sourceEditor?.destroy(); } catch { /* ignore */ }
        this.sourceEditor = null;
        this.sourceLine = 0;
        if (this.sourceView) {
            this.sourceView.remove();
            this.sourceView = null;
        }
    }

    private async copyText(text: string): Promise<void> {
        const value = String(text || '');
        if (!value.trim()) {
            this.options.onToast?.('warning', ct('没有可复制的代码'));
            return;
        }
        const done = () => this.options.onToast?.('success', ct('已复制代码'));
        try {
            const clipboard = (globalThis as unknown as {
                navigator?: { clipboard?: { writeText?: Function } };
            }).navigator?.clipboard;
            if (clipboard?.writeText) {
                await clipboard.writeText(value);
                done();
                return;
            }
        } catch { /* fallback */ }
        try {
            const area = document.createElement('textarea');
            area.value = value;
            area.setAttribute('readonly', '');
            area.style.position = 'fixed';
            area.style.top = '-1000px';
            area.style.opacity = '0';
            document.body.appendChild(area);
            area.select();
            document.execCommand?.('copy');
            area.remove();
            done();
        } catch {
            this.options.onToast?.('warning',
                ct('复制失败，请手动选中代码复制'));
        }
    }

    private _openMoreMenu(anchor: HTMLElement): void {
        const id = this.currentSessionId;
        const isDefault = !!id
            && id === (this.defaultSession || this._resolveDefaultId());
        const items: MenuItem[] = [
            { label: ct('刷新会话列表'), run: () => this.requestSessions() },
            { label: ct('新建会话'), run: () => this.newSession() },
            { label: '', separator: true },
            {
                label: isDefault ? ct('取消默认会话') : ct('设置为默认会话'),
                disabled: !id,
                run: () => {
                    if (!id) return;
                    this.options.onCommand('pi_default_session', {
                        id, on: !isDefault,
                    });
                },
            },
            { label: '', separator: true },
            {
                label: ct('在 PI 助手中打开'),
                run: () => this.options.onOpenPiAssistant?.(),
            },
            {
                label: ct('打开 PI 悬浮球'),
                run: () => this.options.onOpenPiFloat?.(),
            },
        ];
        showMenuBelow(anchor, items);
    }

    // ------------------------------------------------------------- 后端补丁
    piOnPatch(patch: Record<string, unknown>): void {
        try {
            this._onPatch(patch);
        } catch (error) {
            this.options.onToast?.('error',
                ctf('PI 面板出错：{v1}', {
                    v1: String((error as Error)?.message || error),
                }));
        }
    }

    private _onPatch(patch: Record<string, unknown>): void {
        const kind = String(patch.type || '');
        if (kind === 'pi_status') {
            if (patch.installed === false) {
                this.showEmpty('此功能需要安装 pi');
            }
            return;
        }
        if (kind === 'pi_models') {
            this.modelsPatch = patch;
            for (const chat of this.chats.values()) {
                chat.setModels(patch as never);
            }
            return;
        }
        if (kind === 'pi_sessions') {
            this.sessionsLoaded = true;
            this.rows = (Array.isArray(patch.items) ? patch.items : [])
                .filter((row): row is PiSessionRow =>
                    !!row && typeof row === 'object')
                .map((row) => ({ ...(row as PiSessionRow) }));
            if (patch.dir) this.piDir = String(patch.dir);
            this.defaultSession = String(patch.defaultSession || '')
                || String((this.rows.find((row) => row.default === true) || {})
                    .id || '');
            this.renderSessions();
            if (this.openDefaultPending) {
                this.openDefaultPending = false;
                const id = this._resolveDefaultId();
                if (id) {
                    this.openSession(id);
                } else {
                    this.showEmpty('还没有 PI 会话');
                }
                return;
            }
            if (this.currentSessionId
                    && !this.rows.some((row) =>
                        String(row.id || '') === this.currentSessionId)) {
                this._dropChat(this.currentSessionId);
                this.currentSessionId = '';
                const id = this._resolveDefaultId();
                if (id) this.openSession(id);
                else this.showEmpty('还没有 PI 会话');
            } else if (!this.currentSessionId && this.rows.length
                    && this.element.style.display !== 'none') {
                const id = this._resolveDefaultId();
                if (id) this.openSession(id);
            }
            return;
        }
        if (kind === 'pi_session' || kind === 'pi_history') {
            const session = (patch.session || {}) as Record<string, unknown>;
            const id = String(session.id || '');
            if (!id) return;
            if (kind === 'pi_session' && this.pendingNewSession) {
                this.pendingNewSession = false;
                this.openSession(id, session);
                return;
            }
            const chat = this.chats.get(id);
            if (chat) {
                chat.bind(session);
                if (id === this.currentSessionId) {
                    this.empty.style.display = 'none';
                }
                return;
            }
            if (id === this.currentSessionId) {
                this.openSession(id, session);
            }
            return;
        }
        if (kind === 'pi_event') {
            const id = String(patch.id || '');
            this.chats.get(id)?.event(patch);
            return;
        }
        if (kind === 'pi_usage') {
            const id = String(patch.id || patch.session_id
                || this.currentSessionId || '');
            const chat = this.chats.get(id) || this.chats.get(this.currentSessionId);
            chat?.applyUsageSummary(patch);
            return;
        }
        if (kind === 'pi_undo') {
            const sid = String(patch.session_id || patch.id || '');
            const targets = sid
                ? [this.chats.get(sid)].filter(Boolean) as PiChat[]
                : [...this.chats.values()];
            for (const chat of targets) chat.applyUndo(patch);
            const count = Number(patch.undone || 0) || 0;
            if (count > 0) {
                this.options.onToast?.('success', ctf(
                    String(patch.action || '') === 'redo'
                        ? '已重做 {v1} 个文件修改'
                        : '已撤销 {v1} 个文件修改',
                    { v1: count }));
            }
            return;
        }
        if (kind === 'pi_options') {
            const id = String(patch.id || '');
            const chat = this.chats.get(id) || this.chats.get(this.currentSessionId);
            chat?.applyOptions((patch.options || {}) as Record<string, unknown>);
            return;
        }
        if (kind === 'pi_attach_uploaded') {
            const id = String(patch.id || '');
            this.chats.get(id)?.onAttachUploaded(patch);
            return;
        }
        if (kind === 'pi_attach_result') {
            const id = String(patch.id || '');
            if (patch.ok === false) {
                this.options.onToast?.('warning',
                    String(patch.error || ct('添加附件失败')));
                return;
            }
            const item = patch.attachment as never;
            if (item) this.chats.get(id)?.addAttachment(item);
            return;
        }
        if (kind === 'ai_files') {
            for (const chat of this.chats.values()) {
                chat.setFiles((patch.items || []) as never);
            }
            return;
        }
        if (kind === 'pi_paste') {
            const id = String(patch.id || '');
            this.chats.get(id)?.applyPaste(String(patch.text || ''),
                patch.ok !== false);
            return;
        }
        if (kind === 'clipboard_state') {
            const sid = String(patch.session_id || '');
            const targets = sid
                ? [this.chats.get(sid)].filter(Boolean) as PiChat[]
                : [...this.chats.values()];
            let hit = false;
            for (const chat of targets) {
                chat.applyClipboardState(patch);
                hit = true;
            }
            if (!hit) {
                for (const chat of this.chats.values()) {
                    chat.applyClipboardState(patch);
                }
            }
            return;
        }
        if (kind === 'pi_deleted') {
            const id = String(patch.id || '');
            if (!id) return;
            this._dropChat(id);
            this.rows = this.rows.filter((row) => String(row.id || '') !== id);
            if (this.currentSessionId === id) this.currentSessionId = '';
            this.renderSessions();
            if (!this.rows.length) {
                this.showEmpty('还没有 PI 会话');
            } else if (!this.currentSessionId) {
                const next = this._resolveDefaultId();
                if (next) this.openSession(next);
            }
            return;
        }
        if (kind === 'pi_proposal') {
            this.options.onToast?.('info',
                ct('PI 请求修改文件，请在 PI 助手 / 编辑器中确认'));
            return;
        }
        if (kind === 'pi_imported') {
            this.requestSessions();
        }
    }

    private _dropChat(id: string): void {
        const chat = this.chats.get(id);
        if (!chat) return;
        this.chats.delete(id);
        const wrap = this.chatWraps.get(id);
        this.chatWraps.delete(id);
        try { chat.destroy(); } catch { /* ignore */ }
        try { wrap?.remove(); } catch { /* ignore */ }
    }

    destroy(): void {
        this.closeSourcePreview();
        for (const [, pending] of this.pendingPreview) {
            window.clearTimeout(pending.timer);
        }
        this.pendingPreview.clear();
        for (const [, chat] of this.chats) {
            try { chat.destroy(); } catch { /* ignore */ }
        }
        this.chats.clear();
        for (const [, wrap] of this.chatWraps) {
            try { wrap.remove(); } catch { /* ignore */ }
        }
        this.chatWraps.clear();
        this.element.remove();
    }
}
