/** Home 左侧三个真正的工作区页面：图表工作台 / 回放实验室 / 预警中心。 */
import { showMenuBelow, type MenuItem } from './menu';
import { AlertDialog, type AlertItem as DialogAlertItem } from '../panels/alert-dialog';
import { themeMode, type DeskTheme } from './theme-mode';
import { getLazyEnDict } from './i18n/en-dict-global';
import { getAppLanguage } from './app-language';

// ★ 工作区词典已拆到懒加载包 `desk-aux-en.js`（与 home-dict 合并 ✓）
function workspaceText(source: string): string {
    const raw = String(source ?? '');
    if (getAppLanguage() !== 'en') return raw;
    return getLazyEnDict('workspace')[raw] ?? raw;
}

function esc(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch] as string));
}

export interface WorkspaceTabInfo {
    id: string;
    label: string;
    kind: string;
}

interface WorkspaceOptions {
    theme: DeskTheme;
    getTabs: () => WorkspaceTabInfo[];
    onActivate: (id: string) => void;
    onNewQuote: () => void;
    onNewLocal: () => void;
    /** D5：工作区保存 revision / dirty / 复制 / 回滚 ✓ */
    getDirty?: () => boolean;
    getRevision?: () => number;
    onSave?: () => void;
    onCopy?: () => void;
    onRevert?: () => void;
}

/** 图表工作台：**左侧**列出所有本地图表页，**右侧**是新建入口。
 *
 * 用户 2026-10-30 要求：本地图表支持多开（「本地图表1」「本地图表2」…），
 * 顶栏建好的每个本地图表页都要列在左边（没建过就不列），点一下就能打开；
 * 右边的「新建本地图表」= 再开一个副本 ✓
 */
export class WorkspacePage {
    public readonly element: HTMLDivElement;
    private readonly options: WorkspaceOptions;
    private theme: DeskTheme;

    constructor(options: WorkspaceOptions) {
        this.options = options;
        this.theme = options.theme;
        this.element = document.createElement('div');
        this.element.className = `desk-workspace-page theme-${this.theme}`;
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement;
            const row = target.closest<HTMLElement>('[data-work-tab]');
            if (row) {
                this.options.onActivate(String(row.dataset.workTab || ''));
                return;
            }
            if (target.closest('[data-work-quote]')) {
                this.options.onNewQuote();
            } else if (target.closest('[data-work-save]')) {
                this.options.onSave?.();
            } else if (target.closest('[data-work-copy]')) {
                this.options.onCopy?.();
            } else if (target.closest('[data-work-revert]')) {
                this.options.onRevert?.();
            } else if (target.closest('[data-work-local]')) {
                this.options.onNewLocal();
            }
        });
        this.render();
    }

    show(): void {
        this.element.style.display = 'block';
        this.render();                  // 打开时刷一次（新开的页马上能看到 ✓）
    }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-workspace-page theme-${theme}`;
    }

    /** 顶栏 tab 变化（新建 / 关闭）后刷新列表 ✓ */
    refresh(): void { this.render(); }

    private render(): void {
        const tabs = this.options.getTabs();
        const dirty = this.options.getDirty?.() === true;
        const revision = Number(this.options.getRevision?.() || 0);
        // ★ 左边只列**本地图表页**（没建过就是空提示），右边才是新建入口 ✓
        const locals = tabs.filter((tab) => tab.kind === 'local');
        const charts = tabs.filter((tab) => tab.kind === 'chart');
        const localRows = locals.map((tab) => `
            <button class="desk-workspace-row" data-work-tab="${esc(tab.id)}">
                <span>${esc(tab.label)}</span>
                <span class="desk-workspace-open">打开 ›</span>
            </button>`).join('');
        const chartRows = charts.map((tab) => `
            <button class="desk-workspace-row" data-work-tab="${esc(tab.id)}">
                <span>${esc(tab.label)}</span>
                <span class="desk-workspace-open">打开 ›</span>
            </button>`).join('');
        this.element.innerHTML = `
            <div class="desk-workspace-head">
                <div><h2>图表工作台
                    <span class="desk-muted" data-work-revision>
                        ${revision > 0 ? `已保存 v${revision}` : '尚未保存'}
                    </span>
                    ${dirty ? `<span class="desk-workspace-dirty"
                        data-work-dirty>● 有未保存修改</span>` : ''}
                </h2>
                    <p class="desk-muted">本地图表可以多开：一个页面放一个策略，
                        页面依次叫「本地图表1」「本地图表2」…</p></div>
                <div class="desk-workspace-actions">
                    <button class="desk-tool primary" data-work-save>
                        保存工作区</button>
                    <button class="desk-tool" data-work-copy>
                        复制工作区</button>
                    <button class="desk-tool" data-work-revert
                        ${this.options.onRevert ? '' : 'disabled'}>
                        回滚上次保存</button>
                </div>
            </div>
            <div class="desk-workspace-body">
                <section class="desk-workspace-list">
                    <div class="desk-workspace-title">本地图表
                        <span class="desk-muted" data-local-count>${locals.length}</span></div>
                    ${localRows || `
                        <div class="desk-workspace-empty">
                            还没有新建本地图表。右侧「新建本地图表」或顶栏
                            ＋ → 本地图表都可以新建一个副本。
                        </div>`}
                </section>
                <aside class="desk-workspace-side">
                    <div class="desk-workspace-title">新建</div>
                    <button class="desk-tool primary" data-work-local>
                        ＋ 新建本地图表</button>
                    <button class="desk-tool" data-work-quote>
                        新建行情报价</button>
                    <div class="desk-workspace-title">实时图表
                        <span class="desk-muted">${charts.length}</span></div>
                    ${chartRows || `
                        <div class="desk-workspace-empty desk-muted">
                            还没有打开实时图表。
                        </div>`}
                </aside>
            </div>`;
    }
}

interface ReplayLabOptions {
    theme: DeskTheme;
    /** 当前已创建的本地图表页（「本地图表1」「本地图表2」…）✓ */
    getLocals: () => WorkspaceTabInfo[];
    /** 打开某个本地图表页 ✓ */
    onOpenLocal: (id: string) => void;
    /** 打开某个本地图表页并进入回放 ✓ */
    onStartReplay: (id: string) => void;
    /** 一个本地图表都没建过 → 新建一个并转过去 ✓ */
    onNewLocal: () => void;
}

/** 回放实验室：进入本地图表回放的明确入口。 */
export class ReplayLabPage {
    public readonly element: HTMLDivElement;
    private theme: DeskTheme;

    constructor(options: ReplayLabOptions) {
        this.theme = options.theme;
        this.element = document.createElement('div');
        this.element.className = `desk-replay-lab theme-${this.theme}`;
        this.element.innerHTML = `
            <div class="desk-workspace-head">
                <div><h2>回放实验室</h2>
                    <p class="desk-muted">用本地 CSV 逐根复盘；指标与策略会跟随回放进度。</p></div>
            </div>
            <div class="desk-replay-lab-body">
                <div class="desk-replay-lab-card">
                    <h3>从本地 CSV 开始</h3>
                    <p>打开本地图表，选择 CSV 后点工具栏 ▶▶ 即可进入回放。</p>
                    <p class="desk-muted">点下面的按钮选一个本地图表
                        （「本地图表1」「本地图表2」…）；一个也没建过时会
                        直接新建一个。</p>
                    <div class="desk-workspace-actions">
                        <button class="desk-tool primary" data-replay-start>打开并进入回放</button>
                        <button class="desk-tool" data-replay-open>只打开本地图表</button>
                    </div>
                </div>
                <div class="desk-replay-lab-card">
                    <h3>回放能做什么</h3>
                    <ul class="desk-muted">
                        <li>指标按回放进度切片，不提前显示未来数据</li>
                        <li>带交易逻辑的策略自动成交到本地模拟账户</li>
                        <li>支持多布局 / 配对策略逐格同步</li>
                    </ul>
                </div>
            </div>`;
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement;
            const startButton = target.closest<HTMLElement>(
                '[data-replay-start]');
            const openButton = target.closest<HTMLElement>('[data-replay-open]');
            if (!startButton && !openButton) return;
            const start = !!startButton;
            const locals = options.getLocals();
            if (!locals.length) {
                // ★ 还没建过本地图表 → 两个按钮都是「新建一个并转过去」✓
                options.onNewLocal();
                return;
            }
            // ★ 有本地图表 → 弹菜单选一个（本地图表1 / 2 / 3…）✓
            const anchor = (start ? startButton : openButton) as HTMLElement;
            const items: MenuItem[] = locals.map((tab) => ({
                label: tab.label,
                run: () => (start
                    ? options.onStartReplay(tab.id)
                    : options.onOpenLocal(tab.id)),
            }));
            items.push({
                label: '＋ 新建本地图表…', separator: true,
                run: () => options.onNewLocal(),
            });
            showMenuBelow(anchor, items);
        });
    }

    show(): void { this.element.style.display = 'block'; }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-replay-lab theme-${theme}`;
    }
}

export interface AlertItem {
    id?: number;
    symbol?: string;
    name?: string;
    tag?: string;
    chg_pct?: number;
    price?: number;
    cross?: string;
    action?: string;
    qty?: number;
    message?: string;
    fired?: boolean;
    expired?: boolean;
    paused?: boolean;
    decimals?: number;
    kind?: string;
    key?: string;
    op?: string;
    indicator_label?: string;
    line_label?: string;
    condition_summary?: string;
    conditions?: Array<Record<string, unknown>>;
    cond_logic?: string;
    created_at?: number | string | null;
    triggered_at?: number | string | null;
    last_fired_at?: number | string | null;
}

interface AlertCenterOptions {
    theme: DeskTheme;
    onRefresh: () => void;
    onDrop: (id: number) => void;
    onDropMany?: (ids: number[]) => void;
    onUpdate?: (id: number, payload: Record<string, unknown>) => void;
    onBatchUpdate?: (ids: number[], edit: Record<string, unknown>) => void;
    /** 撤销上一次批量编辑（最多 5 步） ✓ */
    onUndoBatch?: () => void;
    /** 重做上一次被撤销的批量编辑 ✓ */
    onRedoBatch?: () => void;
    onClear: () => void;
    onOpen: (symbol: string) => void;
    onExportCsv?: (filename: string, text: string) => void;
    onToast?: (level: string, text: string) => void;
}

/** 预警中心：全局预警列表 + 删除 / 清空 / 跳转合约。 */
export class AlertCenterPage {
    public readonly element: HTMLDivElement;
    private readonly options: AlertCenterOptions;
    private theme: DeskTheme;
    private items: AlertItem[] = [];
    private filter: 'all' | 'price' | 'heatmap' | 'indicator' | 'drawing'
        = 'all';
    private query = '';
    private status: 'all' | 'fired' | 'pending' | 'expired' = 'all';
    private timeRange: 'all' | 'today' | '1h' | '24h' | '7d' = 'all';
    private selected = new Set<number>();
    private canUndoBatch = false;
    private undoBatchCount = 0;
    private canRedoBatch = false;
    private redoBatchCount = 0;
    private alertDialog: AlertDialog | null = null;
    private editingDialogId: number | null = null;

    constructor(options: AlertCenterOptions) {
        this.options = options;
        this.theme = options.theme;
        this.element = document.createElement('div');
        this.element.className = `desk-alert-center theme-${this.theme}`;
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement;
            if (target.closest('[data-alert-refresh]')) {
                this.options.onRefresh();
                return;
            }
            if (target.closest('[data-alert-clear]')) {
                this.options.onClear();
                return;
            }
            if (target.closest('[data-alert-undo-batch]')) {
                this.options.onUndoBatch?.();
                return;
            }
            if (target.closest('[data-alert-redo-batch]')) {
                this.options.onRedoBatch?.();
                return;
            }
            const drop = target.closest<HTMLElement>('[data-alert-drop]');
            if (drop) {
                this.options.onDrop(Number(drop.dataset.alertDrop));
                return;
            }
            const filterBtn = target.closest<HTMLElement>('[data-alert-filter]');
            if (filterBtn) {
                const next = String(filterBtn.dataset.alertFilter || 'all');
                this.filter = (next === 'price' || next === 'heatmap'
                    || next === 'indicator' || next === 'drawing')
                    ? next : 'all';
                this.render();
                return;
            }
            if (target.closest('[data-alert-reset-adv]')) {
                this.query = '';
                this.status = 'all';
                this.timeRange = 'all';
                this.render();
                return;
            }
            const editBtn = target.closest<HTMLElement>('[data-alert-edit]');
            if (editBtn) {
                this._openEditDialog(Number(editBtn.dataset.alertEdit));
                return;
            }
            const batchEditBtn = target.closest<HTMLElement>(
                '[data-alert-edit-selected]');
            if (batchEditBtn) {
                this._showBatchEditMenu(batchEditBtn);
                return;
            }
            if (target.closest('[data-alert-drop-selected]')) {
                this._dropSelected();
                return;
            }
            if (target.closest('[data-alert-clear-filtered]')) {
                this._clearFiltered();
                return;
            }
            if (target.closest('[data-alert-export]')) {
                this._exportFiltered();
                return;
            }
            const open = target.closest<HTMLElement>('[data-alert-open]');
            if (open) this.options.onOpen(String(open.dataset.alertOpen || ''));
        });
        this.element.addEventListener('input', (event) => {
            const target = event.target as HTMLElement | null;
            const input = target?.closest<HTMLInputElement>(
                '[data-alert-query]');
            if (!input) return;
            this.query = input.value;
            this.render();
            const next = this.element.querySelector<HTMLInputElement>(
                '[data-alert-query]');
            if (next) {
                next.focus();
                const end = next.value.length;
                try {
                    next.setSelectionRange(end, end);
                } catch { /* ignore */ }
            }
        });
        this.element.addEventListener('change', (event) => {
            const target = event.target as HTMLElement | null;
            const check = target?.closest<HTMLInputElement>(
                '[data-alert-check]');
            if (check) {
                const id = Number(check.dataset.alertCheck);
                if (Number.isFinite(id)) {
                    if (check.checked) this.selected.add(id);
                    else this.selected.delete(id);
                }
                this.render();
                return;
            }
            const checkAll = target?.closest<HTMLInputElement>(
                '[data-alert-check-all]');
            if (checkAll) {
                if (checkAll.checked) {
                    for (const item of this._visibleItems()) {
                        const id = Number(item.id);
                        if (Number.isFinite(id)) this.selected.add(id);
                    }
                } else {
                    this.selected.clear();
                }
                this.render();
                return;
            }
            const statusSelect = target?.closest<HTMLSelectElement>(
                '[data-alert-status]');
            if (statusSelect) {
                const value = String(statusSelect.value || 'all');
                this.status = (value === 'fired' || value === 'pending'
                    || value === 'expired') ? value : 'all';
                this.render();
                return;
            }
            const timeSelect = target?.closest<HTMLSelectElement>(
                '[data-alert-time]');
            if (timeSelect) {
                const value = String(timeSelect.value || 'all');
                this.timeRange = (value === 'today' || value === '1h'
                    || value === '24h' || value === '7d') ? value : 'all';
                this.render();
            }
        });
        this.render();
        this.options.onRefresh();
    }

    setAlerts(items: AlertItem[], canUndoBatch?: boolean,
              undoBatchCount = 0, canRedoBatch?: boolean,
              redoBatchCount = 0): void {
        this.items = Array.isArray(items) ? items : [];
        if (typeof canUndoBatch === 'boolean') {
            this.canUndoBatch = canUndoBatch;
        }
        if (typeof canRedoBatch === 'boolean') {
            this.canRedoBatch = canRedoBatch;
        }
        this.undoBatchCount = Math.max(0, Number(undoBatchCount) || 0);
        this.redoBatchCount = Math.max(0, Number(redoBatchCount) || 0);
        const alive = new Set<number>();
        for (const item of this.items) {
            const id = Number(item.id);
            if (Number.isFinite(id)) alive.add(id);
        }
        for (const id of [...this.selected]) {
            if (!alive.has(id)) this.selected.delete(id);
        }
        if (this.editingDialogId !== null
            && !alive.has(this.editingDialogId)) {
            this.editingDialogId = null;
        }
        this.render();
    }

    show(): void { this.element.style.display = 'block'; }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-alert-center theme-${theme}`;
        this.alertDialog?.setTheme(
            themeMode(theme) === 'light' ? 'light' : 'dark');
    }

    private _category(item: AlertItem): 'price' | 'heatmap' | 'indicator' | 'drawing' {
        const kind = String(item.kind || 'price');
        if (kind === 'heatmap') return 'heatmap';
        if (kind === 'signal' || kind === 'indicator_line') return 'indicator';
        if (kind === 'drawing') return 'drawing';
        return 'price';
    }

    private _timeValue(item: AlertItem): number {
        const raw = item.last_fired_at ?? item.triggered_at ?? item.created_at;
        if (raw === null || raw === undefined || raw === '') return 0;
        if (typeof raw === 'number') {
            return Number.isFinite(raw)
                ? (raw > 1e12 ? raw : raw * 1000) : 0;
        }
        const text = String(raw).trim();
        if (!text) return 0;
        const num = Number(text);
        if (Number.isFinite(num)) return num > 1e12 ? num : num * 1000;
        const parsed = Date.parse(text);
        return Number.isFinite(parsed) ? parsed : 0;
    }

    private _stateOf(item: AlertItem): 'fired' | 'pending' | 'expired' {
        if (item.expired) return 'expired';
        if (item.fired) return 'fired';
        return 'pending';
    }

    private _matchesAdvanced(item: AlertItem): boolean {
        const query = this.query.trim().toLowerCase();
        if (query) {
            const hay = [
                item.symbol, item.name, item.message, item.tag,
                item.condition_summary, item.indicator_label,
                item.line_label, item.cross,
            ].filter(Boolean).join(' ').toLowerCase();
            if (!hay.includes(query)) return false;
        }
        if (this.status !== 'all' && this._stateOf(item) !== this.status) {
            return false;
        }
        if (this.timeRange !== 'all') {
            const ts = this._timeValue(item);
            if (!ts) return false;
            const now = Date.now();
            if (this.timeRange === 'today') {
                const start = new Date();
                start.setHours(0, 0, 0, 0);
                if (ts < start.getTime()) return false;
            } else {
                const span = this.timeRange === '1h' ? 3600 * 1000
                    : (this.timeRange === '24h' ? 24 * 3600 * 1000
                        : 7 * 24 * 3600 * 1000);
                if (now - ts > span) return false;
            }
        }
        return true;
    }

    private _advancedActive(): boolean {
        return !!this.query.trim() || this.status !== 'all'
            || this.timeRange !== 'all';
    }

    private _filteredItems(): AlertItem[] {
        return this.items.filter((item) => this._matchesAdvanced(item));
    }

    private _visibleItems(): AlertItem[] {
        const advanced = this._filteredItems();
        return this.filter === 'all'
            ? advanced
            : advanced.filter((item) =>
                this._category(item) === this.filter);
    }

    private _fmtTime(value: unknown): string {
        if (value === null || value === undefined || value === '') return '';
        const text = String(value).trim();
        if (typeof value === 'number' || /^\d+(\.\d+)?$/.test(text)) {
            const num = Number(value);
            if (Number.isFinite(num)) {
                const ms = num > 1e12 ? num : num * 1000;
                return new Date(ms).toLocaleString();
            }
        }
        const parsed = Date.parse(text);
        return Number.isFinite(parsed)
            ? new Date(parsed).toLocaleString() : text;
    }

    private _dropIds(ids: number[]): void {
        if (!ids.length) return;
        if (this.options.onDropMany) {
            this.options.onDropMany(ids);
        } else {
            for (const id of ids) this.options.onDrop(id);
        }
    }

    private _findItem(id: number): AlertItem | null {
        return this.items.find((item) => Number(item.id) === id) || null;
    }

    private _ensureAlertDialog(): AlertDialog {
        if (this.alertDialog) return this.alertDialog;
        const dialog = new AlertDialog({
            theme: themeMode(this.theme) === 'light' ? 'light' : 'dark',
        });
        dialog.onCreateCallback = (payload: Record<string, unknown>) => {
            const editing = this.editingDialogId;
            this.editingDialogId = null;
            if (editing === null) return;
            const item = this._findItem(editing);
            if (!item) return;
            this.options.onUpdate?.(editing, {
                symbol: item.symbol || '',
                ...payload,
            });
            this.options.onToast?.('info', '已更新预警');
        };
        dialog.onDeleteCallback = (id: unknown) => {
            const numeric = Number(id);
            if (Number.isFinite(numeric)) {
                this.options.onDrop(numeric);
                this.selected.delete(numeric);
                this.render();
            }
        };
        this.alertDialog = dialog;
        return dialog;
    }

    private _openEditDialog(id: number): void {
        if (!Number.isFinite(id)) return;
        const item = this._findItem(id);
        if (!item) return;
        const dialog = this._ensureAlertDialog();
        this.editingDialogId = id;
        const dialogItems = this.items
            .filter((entry) => ['price', 'heatmap'].includes(
                String(entry.kind || 'price')))
            .map((entry) => ({
                ...entry,
                cross: ['上穿', '下穿', '穿过'].includes(
                    String(entry.cross || ''))
                    ? entry.cross : '穿过',
            })) as unknown as DialogAlertItem[];
        dialog.setItems(dialogItems);
        const cross = ['上穿', '下穿', '穿过'].includes(
            String(item.cross || '')) ? item.cross : '穿过';
        dialog.setSymbol(String(item.symbol || ''));
        const price = Number(item.price);
        dialog.setPrice(Number.isFinite(price) && price > 0 ? price : 0);
        dialog.setAlert({ ...item, cross } as never);
        dialog.setEditing(true);
        dialog.open();
    }

    private _showBatchEditMenu(anchor: HTMLElement): void {
        const ids = [...this.selected].filter((id) =>
            this.items.some((item) => Number(item.id) === id));
        if (!ids.length) {
            this.options.onToast?.('info', '先勾选要批量修改的预警');
            return;
        }
        const items: MenuItem[] = [
            { label: `已选中 ${ids.length} 条`, disabled: true },
            { label: '', separator: true },
            {
                label: '设置动作',
                submenu: [['none', '无操作'], ['buy', '买'],
                    ['sell', '卖'], ['close', '平']].map(
                    ([value, label]) => ({
                        label,
                        run: () => this._batchEditSelected(
                            ids, { action: value }),
                    })),
            },
            {
                label: '设置手数',
                submenu: [1, 2, 3, 5, 10].map((qty) => ({
                    label: `${qty} 手`,
                    run: () => this._batchEditSelected(ids, { qty }),
                })),
            },
            {
                label: '设置通知通道模板',
                submenu: [
                    ['全部开启', ['sound', 'desktop', 'ops']],
                    ['声音 + 桌面', ['sound', 'desktop']],
                    ['仅声音', ['sound']],
                    ['仅桌面', ['desktop']],
                    ['仅日志', ['ops']],
                    ['全部关闭', []],
                ].map(([label, channels]) => ({
                    label: String(label),
                    run: () => this._batchEditSelected(ids, {
                        notify_channels: channels,
                    }),
                })),
            },
            {
                label: '设置到期时间',
                submenu: [
                    ['1 小时后', 3600], ['1 天后', 86400],
                    ['1 周后', 604800], ['无到期', 0],
                ].map(([label, seconds]) => ({
                    label: String(label),
                    run: () => this._batchEditSelected(ids, {
                        expire_seconds: seconds,
                    }),
                })),
            },
            {
                label: '设置重复触发',
                submenu: [
                    ['仅触发一次', false, 0],
                    ['冷却 1 分钟', true, 60],
                    ['冷却 5 分钟', true, 300],
                    ['冷却 15 分钟', true, 900],
                ].map(([label, repeat, interval]) => ({
                    label: String(label),
                    run: () => this._batchEditSelected(ids, {
                        repeat, repeat_interval: interval,
                    }),
                })),
            },
        ];
        showMenuBelow(anchor, items);
    }

    private _batchEditSelected(ids: number[],
                               edit: Record<string, unknown>): void {
        if (!ids.length) return;
        this.options.onBatchUpdate?.(ids, edit);
        this.options.onToast?.('info',
            `已提交批量修改 ${ids.length} 条预警`);
    }

    private _dropSelected(): void {
        const ids = [...this.selected].filter((id) => this.items.some(
            (item) => Number(item.id) === id));
        if (!ids.length) {
            this.options.onToast?.('info', '先勾选要删除的预警');
            return;
        }
        this._dropIds(ids);
        this.selected.clear();
        this.options.onToast?.('info', `已提交删除 ${ids.length} 条预警`);
        this.render();
    }

    private _clearFiltered(): void {
        const ids = this._visibleItems()
            .map((item) => Number(item.id))
            .filter((id) => Number.isFinite(id));
        if (!ids.length) {
            this.options.onToast?.('warning', '当前筛选结果为空');
            return;
        }
        this._dropIds(ids);
        this.selected.clear();
        this.options.onToast?.('info', `已清空筛选结果 ${ids.length} 条预警`);
        this.render();
    }

    private _exportFiltered(): void {
        const visible = this._visibleItems();
        if (!visible.length) {
            this.options.onToast?.('warning', '当前筛选结果为空，无法导出');
            return;
        }
        const escapeCell = (value: unknown): string => {
            const text = String(value ?? '');
            return /[",\n]/.test(text)
                ? `"${text.replace(/"/g, '""')}"` : text;
        };
        const categoryLabels: Record<string, string> = {
            price: workspaceText('价格预警'), heatmap: workspaceText('热力图异动'),
            indicator: workspaceText('指标信号'), drawing: workspaceText('画线预警'),
        };
        const stateLabels: Record<string, string> = {
            fired: workspaceText('已触发'), pending: workspaceText('等待中'),
            expired: workspaceText('已过期'),
        };
        const lines = [workspaceText('分类,代码,名称,状态,条件/标签,消息,触发时间,创建时间')];
        for (const item of visible) {
            lines.push([
                categoryLabels[this._category(item)] || '',
                item.symbol || '',
                item.name || '',
                stateLabels[this._stateOf(item)] || '',
                item.condition_summary || item.tag || item.cross || '',
                item.message || '',
                this._fmtTime(item.last_fired_at || item.triggered_at),
                this._fmtTime(item.created_at),
            ].map(escapeCell).join(','));
        }
        const now = new Date();
        const pad = (value: number) => String(value).padStart(2, '0');
        const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}`
            + `${pad(now.getDate())}-${pad(now.getHours())}`
            + `${pad(now.getMinutes())}${pad(now.getSeconds())}`;
        this.options.onExportCsv?.(
            `alerts-${stamp}.csv`, `\uFEFF${lines.join('\n')}`);
        this.options.onToast?.('success', `已导出 ${visible.length} 条预警`);
    }

    private render(): void {
        const advanced = this._filteredItems();
        const counts: Record<string, number> = {
            all: advanced.length, price: 0, heatmap: 0,
            indicator: 0, drawing: 0,
        };
        for (const item of advanced) {
            counts[this._category(item)] = (counts[this._category(item)] || 0) + 1;
        }
        const tabs: Array<[string, string]> = [
            ['all', '全部'], ['price', '价格预警'], ['heatmap', '热力图异动'],
            ['indicator', '指标信号'], ['drawing', '画线预警'],
        ];
        const visible = this.filter === 'all'
            ? advanced
            : advanced.filter((item) =>
                this._category(item) === this.filter);
        const selectedCount = [...this.selected].filter((id) =>
            this.items.some((item) => Number(item.id) === id)).length;
        const allChecked = visible.length > 0 && visible.every((item) => {
            const id = Number(item.id);
            return Number.isFinite(id) && this.selected.has(id);
        });
        const statusOptions: Array<[string, string]> = [
            ['all', '全部状态'], ['fired', '已触发'],
            ['pending', '等待中'], ['expired', '已过期'],
        ];
        const timeOptions: Array<[string, string]> = [
            ['all', '全部时间'], ['today', '今天'], ['1h', '近 1 小时'],
            ['24h', '近 24 小时'], ['7d', '近 7 天'],
        ];
        const rows = visible.map((item) => {
            const stateKey = this._stateOf(item);
            const state = stateKey === 'expired' ? '已过期'
                : (stateKey === 'fired' ? '已触发' : '等待中');
            const action = item.action === 'buy' ? '买'
                : (item.action === 'sell' ? '卖'
                    : (item.action === 'close' ? '平' : '无操作'));
            const actionCell = (item.kind || '') === 'heatmap'
                ? '<span class="desk-muted">热力图异动</span>'
                : `<span>${action} ${Number(item.qty || 1)} 手</span>`;
            const id = Number(item.id);
            const checked = Number.isFinite(id) && this.selected.has(id)
                ? ' checked' : '';
            const category = this._category(item);
            const editable = category === 'price' || category === 'heatmap';
            const timeText = this._fmtTime(
                item.last_fired_at || item.triggered_at || item.created_at);
            const editCell = editable
                ? `<button class="desk-tool" data-alert-edit="${esc(item.id)}"
                    title="编辑价格 / 方向">编辑</button>`
                : '<span></span>';
            const rowHtml = `<div class="desk-alert-row">
                <input class="desk-alert-check" type="checkbox"
                    data-alert-check="${esc(item.id)}"${checked}>
                <button class="desk-alert-symbol" data-alert-open="${esc(item.symbol)}"
                    title="打开合约">${esc(item.symbol)}</button>
                <span>${esc(item.condition_summary
                    || `${item.cross || '穿过'} ${item.price ?? ''}`)}</span>
                ${actionCell}
                <span class="desk-muted">${esc(item.message || '')}</span>
                <span class="desk-muted desk-alert-time"
                    title="最近触发 / 创建时间">${esc(timeText)}</span>
                <span class="desk-alert-state ${item.fired ? 'on' : ''}">${state}</span>
                ${editCell}
                <button class="desk-tool" data-alert-drop="${esc(item.id)}">删除</button>
            </div>`;
            return `<div class="desk-alert-item">${rowHtml}</div>`;
        }).join('');
        const emptyText = this._advancedActive()
            ? '没有符合筛选条件的预警。'
            : (this.filter === 'heatmap'
                ? '还没有热力图异动提醒。在行情报价热力图中开启「异动」阈值即可。'
                : '还没有价格预警。在图表工具栏 🔔 里添加。');
        this.element.innerHTML = `
            <div class="desk-workspace-head">
                <div><h2>预警中心</h2>
                    <p class="desk-muted">所有图表的全局价格预警。</p></div>
                <div class="desk-workspace-actions">
                    <button class="desk-tool" data-alert-refresh>刷新</button>
                    <button class="desk-tool" data-alert-clear>清空全部</button>
                </div>
            </div>
            <div class="desk-alert-filters">
                ${tabs.map(([key, label]) => `<button class="desk-tool${
                    this.filter === key ? ' on' : ''}"
                    data-alert-filter="${key}">${label}
                    <span class="desk-muted">${counts[key] || 0}</span></button>`).join('')}
            </div>
            <div class="desk-alert-adv">
                <input class="desk-alert-query" data-alert-query type="search"
                    placeholder="搜索代码 / 名称 / 消息"
                    value="${esc(this.query)}">
                <label>状态<select data-alert-status>
                    ${statusOptions.map(([key, label]) => `<option value="${key}"${
                        this.status === key ? ' selected' : ''}>${label}</option>`).join('')}
                </select></label>
                <label>时间<select data-alert-time>
                    ${timeOptions.map(([key, label]) => `<option value="${key}"${
                        this.timeRange === key ? ' selected' : ''}>${label}</option>`).join('')}
                </select></label>
                <button class="desk-tool" data-alert-reset-adv>重置筛选</button>
            </div>
            <div class="desk-alert-batch">
                <label class="desk-alert-checkall">
                    <input type="checkbox" data-alert-check-all${
                        allChecked ? ' checked' : ''}>全选当前</label>
                <button class="desk-tool" data-alert-edit-selected${
                    selectedCount ? '' : ' disabled'}>批量编辑(${selectedCount})</button>
                <button class="desk-tool" data-alert-undo-batch${
                    this.canUndoBatch ? '' : ' disabled'}
                    title="撤销上一次批量编辑（最多保留 5 步）">撤销上次批量编辑${
                        this.undoBatchCount > 0
                            ? `(${this.undoBatchCount})` : ''}</button>
                <button class="desk-tool" data-alert-redo-batch${
                    this.canRedoBatch ? '' : ' disabled'}
                    title="重做上一次被撤销的批量编辑">重做批量编辑${
                        this.redoBatchCount > 0
                            ? `(${this.redoBatchCount})` : ''}</button>
                <button class="desk-tool" data-alert-drop-selected${
                    selectedCount ? '' : ' disabled'}>删除选中(${selectedCount})</button>
                <button class="desk-tool" data-alert-clear-filtered${
                    visible.length ? '' : ' disabled'}>清空筛选结果(${visible.length})</button>
                <button class="desk-tool" data-alert-export${
                    visible.length ? '' : ' disabled'}>导出 CSV</button>
                <span class="desk-muted">显示 ${visible.length} / ${this.items.length}</span>
            </div>
            <div class="desk-alert-list">
                ${rows || `<div class="desk-workspace-empty">${emptyText}</div>`}
            </div>`;
    }
}
