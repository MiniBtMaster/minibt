/**
 * PiPanel —— 编辑器左栏的「PI 会话」列表（v1.3.7-9）
 *
 * 对齐 `Pi-Agent-Web-main` 的 `SessionSidebar`（去掉「文件」区 —— 文件用
 * desk 自己的资源管理器 ✓）：
 *
 *   ┌ 项目路径  ＋ ⟳（导入 pi 会话）┐
 *   │ 搜索…                        │
 *   │ 会话标题                      │
 *   │ 时间 · N 条 · 首行预览         │
 *   │ …                            │
 *   └ [模型] [技能]                 ┘
 */
import { showMenuBelow, type MenuItem } from './menu';
import { ICON_MERGE, ICON_PENCIL, ICON_REFRESH, ICON_TRASH } from './icons';
import { shortPath, whenText } from './pi-util';
import { p8T } from './i18n/phase8-i18n';

export interface PiSessionRow {
    id: string;
    title?: string;
    name?: string;
    cwd?: string;
    created?: number;
    updated?: number;
    count?: number;
    preview?: string;
    source?: string;
    piPath?: string;
    /** 置顶（写在后端 `pi_pins` ✓） */
    pinned?: boolean;
    /** 默认会话（AI 悬浮窗打开时用它；后端 `pi_sessions.defaultSession` ✓） */
    default?: boolean;
}

export interface PiPanelOptions {
    onCommand: (cmd: string, payload?: unknown) => void;
    onToast?: (level: string, text: string) => void;
    onOpen: (id: string) => void;
    onModels: () => void;
    onSkills: () => void;
    onNew: () => void;
    /** 切换目录（和资源管理器**双向同步** ✓） */
    onDir?: (path: string) => void;
    /** 选择文件夹（系统对话框） */
    onPickDir?: () => void;
    /** 置顶 / 取消置顶（写 `pi_pins` ✓） */
    onPin?: (id: string, on: boolean) => void;
}

export class PiPanel {
    readonly element: HTMLDivElement;
    private readonly options: PiPanelOptions;
    private readonly head: HTMLDivElement;
    private readonly project: HTMLButtonElement;
    private readonly search: HTMLInputElement;
    private readonly scopeSelect: HTMLSelectElement;
    private readonly list: HTMLDivElement;
    private readonly footer: HTMLDivElement;
    private rows: PiSessionRow[] = [];
    private active = '';
    /** 当前目录（= 资源管理器根目录 ✓） */
    private dir = '';
    /** 默认目录（个人指标 / 策略的根）与「最近打开过」的目录 */
    private defaultDir = '';
    private recent: string[] = [];
    /** 会话范围：当前目录 / 全部会话 / pi 默认路径 ✓ */
    private scope: 'dir' | 'all' | 'pi' = 'dir';
    private piDir = '';
    private piScopeImported = false;

    constructor(options: PiPanelOptions) {
        this.options = options;
        this.element = document.createElement('div');
        this.element.className = 'desk-pi-side';

        this.head = document.createElement('div');
        this.head.className = 'desk-pi-side-head';
        this.project = document.createElement('button');
        this.project.className = 'desk-pi-project';
        this.project.title = '切换目录（与资源管理器同步）';
        this.project.addEventListener('click', () => this._dirMenu());
        const add = document.createElement('button');
        add.className = 'desk-editor-btn';
        add.textContent = '＋';
        add.title = '新建会话';
        add.addEventListener('click', () => options.onNew());
        const refresh = document.createElement('button');
        refresh.className = 'desk-editor-btn';
        refresh.innerHTML = ICON_REFRESH;
        refresh.title = p8T('刷新 / 导入导出 PI 会话');
        refresh.addEventListener('click', () => this._refreshMenu(refresh));
        this.head.append(this.project, add, refresh);

        this.search = document.createElement('input');
        this.search.className = 'desk-pi-search';
        this.search.placeholder = '搜索会话…';
        this.search.addEventListener('input', () => this.render());
        this.scopeSelect = document.createElement('select');
        this.scopeSelect.className = 'desk-pi-scope';
        this.scopeSelect.title = '会话范围：当前目录 / 全部会话 / pi 默认路径';
        for (const [value, label] of [
            ['dir', '当前目录'], ['all', '全部会话'], ['pi', 'pi 默认路径'],
        ] as Array<[typeof this.scope, string]>) {
            const option = document.createElement('option');
            option.value = value;
            option.textContent = label;
            this.scopeSelect.appendChild(option);
        }
        this.scopeSelect.addEventListener('change', () => {
            this.scope = this.scopeSelect.value as 'dir' | 'all' | 'pi';
            if (this.scope === 'pi' && !this.piScopeImported) {
                // 首次切到 pi 默认路径 → 自动把 ~/.pi/agent/sessions 导入 ✓
                this.piScopeImported = true;
                this.options.onCommand('pi_import', {});
            }
            this.render();
        });

        this.list = document.createElement('div');
        this.list.className = 'desk-pi-list';

        this.footer = document.createElement('div');
        this.footer.className = 'desk-pi-footer';
        const models = document.createElement('button');
        models.className = 'desk-pi-footer-btn';
        models.textContent = '模型';
        models.title = '供应商 / API Key / 模型';
        models.addEventListener('click', () => options.onModels());
        const skills = document.createElement('button');
        skills.className = 'desk-pi-footer-btn';
        skills.textContent = '技能';
        skills.title = '技能（SKILL.md）安装与启用';
        skills.addEventListener('click', () => options.onSkills());
        this.footer.append(models, skills);

        const filter = document.createElement('div');
        filter.className = 'desk-pi-filter';
        filter.append(this.search, this.scopeSelect);
        this.element.append(this.head, filter, this.list, this.footer);
    }

    /** 项目路径（= 资源管理器根目录 ✓）；目录变了要重新过滤会话 */
    setProject(path: string): void {
        const value = String(path || '');
        // ★ 第一次拿到目录也要重画（以前 `this.dir` 为空时只赋值不 render ✗）
        const changed = this._norm(value) !== this._norm(this.dir);
        if (value) this.dir = value;
        this.project.textContent = (value
            ? shortPath(value, 2, 26) : '（未打开目录）') + ' ▾';
        this.project.title = value || '（未打开目录）';
        if (changed) this.render();
    }

    /** 路径归一化（Windows 大小写 / 反斜杠 / 尾部分隔符 ✓） */
    private _norm(path: unknown): string {
        return String(path || '').trim()
            .replace(/\\/g, '/').replace(/\/+$/, '').toLowerCase();
    }

    /** 默认目录（「使用默认目录」菜单项 ✓） */
    setDefaultDir(path: string): void {
        this.defaultDir = String(path || '');
    }

    /** pi 默认会话目录（`~/.pi/agent/sessions`，显示在 tooltip / 空状态 ✓） */
    setPiDir(path: string): void {
        this.piDir = String(path || '');
        if (this.scopeSelect) {
            this.scopeSelect.title = '会话范围：当前目录 / 全部会话 / '
                + 'pi 默认路径' + (this.piDir ? `（${this.piDir}）` : '');
        }
    }

    /** 最近打开过的目录（菜单里列出来 ✓） */
    setRecent(rows: string[]): void {
        this.recent = (rows || []).filter(Boolean);
    }

    /** ⟳ 菜单：刷新（当前会话 / 列表）+ 导出（单文件 / 全部）+ 导入 ✓ */
    private _refreshMenu(anchor: HTMLElement): void {
        const hasActive = Boolean(this.active);
        showMenuBelow(anchor, [
            {
                label: p8T('刷新当前会话（重新读磁盘）'),
                disabled: !hasActive,
                run: () => {
                    if (!this.active) return;
                    this.options.onCommand('pi_history', { id: this.active });
                    this.options.onToast?.('info', p8T('已重新读取当前会话'));
                },
            },
            {
                label: p8T('刷新会话列表'),
                run: () => this.options.onCommand('pi_sessions',
                    { dir: this.dir, notify: true }),
            },
            { label: '', separator: true },
            {
                label: p8T('保存当前会话（单文件）…'),
                disabled: !hasActive,
                run: () => this.options.onCommand('pi_export_session',
                    { id: this.active }),
            },
            {
                label: p8T('保存当前目录的会话（一个目录）…'),
                run: () => this.options.onCommand('pi_export_all',
                    { dir: this.dir }),
            },
            {
                label: p8T('保存全部会话（一个目录）…'),
                run: () => this.options.onCommand('pi_export_all', {}),
            },
            { label: '', separator: true },
            {
                label: p8T('导入会话（单个文件）…'),
                run: () => this.options.onCommand('pi_import_session', {}),
            },
            {
                label: p8T('导入会话（整个目录）…'),
                run: () => this.options.onCommand('pi_import_dir', {}),
            },
            {
                label: p8T('导入 pi 的会话（~/.pi/agent/sessions）'),
                run: () => this.options.onCommand('pi_import', {}),
            },
        ]);
    }

    /** 目录下拉菜单：使用默认目录 / 最近 / 选择文件夹 ✓ */
    private _dirMenu(): void {
        const items: MenuItem[] = [];
        const short = (path: string) => shortPath(path, 2, 30);
        if (this.defaultDir) {
            items.push({
                label: `使用默认目录（${short(this.defaultDir)}）`,
                run: () => this.options.onDir?.(this.defaultDir),
            });
        }
        const others = this.recent.filter(
            (path) => path.toLowerCase() !== this.dir.toLowerCase());
        if (others.length) {
            items.push({ label: '最近打开过', disabled: true });
            for (const path of others.slice(0, 8)) {
                items.push({ label: `　${short(path)}`,
                             run: () => this.options.onDir?.(path) });
            }
        }
        items.push({ label: '', separator: true });
        items.push({
            label: '选择文件夹…',
            run: () => this.options.onPickDir?.(),
        });
        const box = this.project.getBoundingClientRect();
        showMenuBelow(this._anchor(box.left, box.bottom + 2), items);
    }

    setActive(id: string): void {
        this.active = String(id || '');
        this.render();
    }

    setSessions(rows: PiSessionRow[]): void {
        this.rows = Array.isArray(rows) ? rows.slice() : [];
        this.render();
    }

    private render(): void {
        const needle = this.search.value.trim().toLowerCase();
        this.list.textContent = '';
        const current = this._norm(this.dir);
        const rows = this.rows.filter((row) => {
            if (this.scope === 'dir') {
                // ★ 默认只显示**当前目录**下的会话（用户 2026-11-08 要求 ✓）
                //   cwd 必须**相等**才算当前目录：以前写成 `if (cwd && …)` →
                //   没写 cwd 的会话（pi 导入 / 旧数据）会漏到**每个**目录里，
                //   切回当前目录时「别的会话也不消失」（用户 2026-12-25 ✗）
                if (current && this._norm(row.cwd) !== current) return false;
            } else if (this.scope === 'pi') {
                if (row.source !== 'pi' && !row.piPath) return false;
            }
            if (!needle) return true;
            const name = String(row.title || row.name || '');
            return name.toLowerCase().includes(needle)
                || String(row.preview || '').toLowerCase().includes(needle);
        });
        if (!rows.length) {
            const empty = document.createElement('div');
            empty.className = 'desk-pi-empty';
            if (needle) {
                empty.textContent = '（没有匹配的会话）';
            } else if (this.scope === 'pi') {
                empty.textContent = '（还没有 pi 默认路径的会话：点右上角 ⟳ → '
                    + '导入 pi 的会话，路径 '
                    + (this.piDir || '~/.pi/agent/sessions') + '）';
            } else if (this.scope === 'all') {
                empty.textContent = '（还没有会话：点「＋」新建，'
                    + '或点 ⟳ 导入 pi 会话）';
            } else {
                empty.textContent = '（这个目录下还没有会话：点「＋」新建，'
                    + '或点目录名切换 / 切换会话范围到「全部会话」/ ⟳ 导入 pi 会话）';
            }
            this.list.appendChild(empty);
            return;
        }
        for (const row of rows) {
            const current = String(row.id) === this.active;
            const item = document.createElement('div');
            item.className = 'desk-pi-item' + (current ? ' on' : '');
            // 标题行：标题 + 悬浮按钮（和 pi-agent-web 一样靠右排列 ✓）
            const top = document.createElement('div');
            top.className = 'desk-pi-item-top';
            const title = document.createElement('div');
            title.className = 'desk-pi-item-title';
            // ★ 置顶的会话前面加 📌，并且排在最前面（后端已排序 ✓）
            const pinned = row.pinned === true;
            const isDefault = row.default === true;
            title.textContent = (pinned ? '📌 ' : '')
                + (isDefault ? '◎ ' : '')
                + String(row.title || row.name || '新会话');
            if (pinned) item.classList.add('pinned');
            if (isDefault) item.classList.add('default');
            const actions = document.createElement('div');
            actions.className = 'desk-pi-item-actions';
            const iconButton = (icon: string, tip: string,
                                run: () => void) => {
                const button = document.createElement('button');
                button.className = 'desk-pi-item-btn';
                button.innerHTML = icon;
                button.title = tip;
                button.addEventListener('click', (event) => {
                    event.stopPropagation();
                    run();
                });
                actions.appendChild(button);
                return button;
            };
            // 当前会话：重命名 / 删除；其它会话：合并摘要 / 重命名 / 删除 ✓
            if (!current && this.active) {
                iconButton(ICON_MERGE, '把它的摘要合并到当前会话', () =>
                    this.mergeIntoCurrent(row));
            }
            iconButton(pinned ? '★' : '☆',
                       pinned ? '取消置顶' : '置顶（排最前）',
                       () => this.options.onPin?.(String(row.id), !pinned));
            iconButton(ICON_PENCIL, '重命名', () => this.rename(row));
            iconButton(ICON_TRASH, '删除', () => this.drop(row));
            top.append(title, actions);
            const info = document.createElement('div');
            info.className = 'desk-pi-item-info';
            const when = this._when(row.updated || row.created);
            const count = Number(row.count || 0);
            info.textContent = `${when} · ${count} 条 messages`
                + (row.source === 'pi' ? ' · 来自 pi' : '')
                + (isDefault ? ' · 默认（悬浮窗用）' : '');
            const preview = document.createElement('div');
            preview.className = 'desk-pi-item-preview';
            preview.textContent = String(row.preview || '');
            item.append(top, info, preview);
            item.addEventListener('click', () => {
                this.active = String(row.id);
                this.render();
                this.options.onOpen(String(row.id));
            });
            item.addEventListener('contextmenu', (event) => {
                event.preventDefault();
                const items: MenuItem[] = [
                    { label: '在标签页打开', run: () =>
                        this.options.onOpen(String(row.id)) },
                    {
                        label: '保存为单文件…',
                        run: () => this.options.onCommand(
                            'pi_export_session', { id: String(row.id) }),
                    },
                ];
                if (String(row.id) !== this.active && this.active) {
                    items.push({ label: '合并摘要到当前会话',
                                 run: () => this.mergeIntoCurrent(row) });
                }
                items.push({
                    label: pinned ? '取消置顶' : '置顶',
                    run: () => this.options.onPin?.(String(row.id), !pinned),
                });
                // ★ 默认会话（AI 悬浮窗打开时用它；有且只有一个 ✓ 用户 2026-12-24）
                items.push({
                    label: isDefault ? '取消默认会话' : '设置为默认会话',
                    run: () => this.options.onCommand('pi_default_session',
                        { id: String(row.id), on: !isDefault }),
                });
                items.push(
                    { label: '重命名…', run: () => this.rename(row) },
                    { label: '', separator: true },
                    { label: '删除会话', run: () => this.drop(row) },
                );
                showMenuBelow(this._anchor(event.clientX, event.clientY), items);
            });
            this.list.appendChild(item);
        }
    }

    /** 把「另一个会话」的摘要合并进**当前打开的**会话 ✓ */
    private mergeIntoCurrent(row: PiSessionRow): void {
        if (!this.active) {
            this.options.onToast?.('info', '先在标签页打开一个会话，再合并');
            return;
        }
        this.options.onCommand('pi_merge', {
            id: String(row.id), into: this.active,
        });
    }

    private rename(row: PiSessionRow): void {
        const current = String(row.title || row.name || '新会话');
        const name = window.prompt(p8T('会话名称'), current);
        if (name === null) return;
        this.options.onCommand('pi_rename', { id: row.id, title: name });
    }

    private drop(row: PiSessionRow): void {
        const name = String(row.title || row.name || '');
        if (!window.confirm(p8T('删除会话「{v1}」？（不会删磁盘上的其他东西）',
                { v1: name }))) {
            return;
        }
        this.options.onCommand('pi_delete', { id: row.id });
    }

    private _when(value?: number): string {
        return whenText(value);
    }

    private _anchor(x: number, y: number): HTMLElement {
        const anchor = document.createElement('span');
        anchor.style.cssText = `position:fixed;left:${x}px;top:${y}px;`
            + 'width:0;height:0;';
        document.body.appendChild(anchor);
        window.setTimeout(() => anchor.remove(), 0);
        return anchor;
    }
}
