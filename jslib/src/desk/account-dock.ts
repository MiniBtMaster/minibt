/**
 * AccountDock — the bottom panel of a chart tab (miniqt `sim_account_panel.py`).
 *
 *   ┌ 交易账户 × │ 运行日志 × │                               ＋ ┐
 * ├ 静态权益 账户权益 持仓盈亏 … 资金使用率（11 张卡） ────┤
 * │ 持仓 | 委托 | 成交记录 | 未成委托      [账户 ▾][导出 CSV] │
 * │ 表格（columns / rows，由后端预格式化）                  │
 * └──────────────────────────────────────────────────────┘
 *
 * 数据全由后端算好（`{type:'account', values, fields, tables, labels}`），
 * 这里只负责排版、子表切换、账户切换、日志。
 */
import { showMenu, type MenuItem } from './menu';
import { ct, ctf } from './chart-text-i18n';
import { openOrderModifyDialog } from './chart-extras-api';
import { KeyedList } from './keyed-list';
import {
    scheduleFrame, setClass, setStyle, setText,
} from './schedule-frame';

/** 底部表格固定行高（虚拟滚动用；与 CSS `.desk-dock-tr` 对齐 ✓） */
const DOCK_ROW_HEIGHT = 22;
/** 超过这么多行启用虚拟滚动（只挂可见行 DOM ✓） */
const VIRTUAL_THRESHOLD = 200;

export interface AccountField {
    key: string;
    title: string;
    percent?: boolean;
}

export interface AccountTable {
    columns?: string[];
    rows?: unknown[][];
    total?: number;
    limit?: number;
}

export interface AccountPayload {
    type: 'account';
    empty?: boolean;
    kind?: string;
    index?: number;
    labels?: string[];
    values?: Record<string, number | null>;
    fields?: AccountField[];
    tables?: Record<string, AccountTable>;
}

export type DockTab = 'account' | 'log' | 'code';

const TABLE_ORDER: Array<[string, string]> = [
    ['positions', '持仓'], ['orders', '委托'],
    ['trades', '成交记录'], ['unfilled', '未成委托'],
];

const LOG_LIMIT = 500;

function money(value: unknown, digits = 2): string {
    const number = Number(value);
    if (value === null || value === undefined || !Number.isFinite(number)) {
        return '--';
    }
    return number.toLocaleString('en-US', {
        minimumFractionDigits: digits, maximumFractionDigits: digits,
    });
}

let DOCK_SEQ = 0;

export class AccountDock {
    public readonly element: HTMLDivElement;
    /** 「最大化 / 恢复」按钮（最右 ✓） */
    private maximizeButton: HTMLButtonElement | null = null;
    /** 宿主想知道点了最大化（ChartPage 负责隐藏图表区 ✓） */
    public onToggleMaximize: (() => void) | null = null;
    /** 切到「代码」页签（第一次才建编辑器 ✓） */
    public onEditorOpen: (() => void) | null = null;
    /** 页签切换（宿主按需 show/hide 编辑器 ✓） */
    public onTabChange: ((tab: DockTab) => void) | null = null;
    /** CSV 导出交给宿主（Qt 里落盘到 `~/.minibt/exports/` ✓） */
    public onExport: ((filename: string, text: string) => boolean | void)
        | null = null;
    /**
     * 双击「持仓」行 → 在宿主最后点击的图表格打开该标的 ✓
     *
     * 只有持仓表绑定；委托 / 成交 / 未成委托双击不触发（避免误切合约）。
     */
    public onOpenSymbol: ((symbol: string, name: string) => void) | null = null;

    private readonly tabs: HTMLDivElement;
    private readonly accountPane: HTMLDivElement;
    private readonly logPane: HTMLDivElement;
    private readonly cards: HTMLDivElement;
    private readonly subTabs: HTMLDivElement;
    private readonly tableHost: HTMLDivElement;
    /** 本地图表：交易控件放这里（持仓/委托列表右侧 ✓） */
    private readonly ticketHost: HTMLDivElement;
    private readonly actions: HTMLDivElement;
    private readonly accountSelect: HTMLSelectElement;

    /** 上次渲染时下拉框的选中项（诊断用 ✓） */
    private lastActiveKey = '';

    /** 刚切过的账户 key（等后端补丁确认；5 秒后放弃 ✓） */
    private pendingKey = '';
    private pendingAt = 0;

    /** 统一账户目录（`account_kind` 补丁：快期模拟 / 富途模拟 / TqAccount）✓ */
    private accountCatalog: {
        items?: Array<{ key: string; label: string; available?: boolean;
                        kind?: string }>;
        active?: string;
    } | null = null;
    private readonly logList: HTMLDivElement;
    /** 「代码」页签容器（`EditorPanel` 挂进来 ✓） */
    public readonly editorPane: HTMLDivElement;

    private payload: AccountPayload = { type: 'account' };
    private activeTable = 'positions';
    private activeTab: DockTab = 'account';
    /** P0-3：同一帧内多条账户补丁合并成一次 DOM 写 ✓ */
    private readonly frameKey: string;
    private cardList: KeyedList<AccountField> | null = null;
    private rowsList: KeyedList<{
        row: unknown[]; raw: Record<string, unknown>; index: number;
    }> | null = null;
    private tableHead: HTMLDivElement | null = null;
    private tableBody: HTMLDivElement | null = null;
    private tableColumnsSig = '';
    private virtualActive = false;
    private virtualRows: Array<{
        row: unknown[]; raw: Record<string, unknown>; index: number;
    }> = [];

    /** 当前页签（宿主判断要不要显示编辑器 ✓） */
    get currentTab(): DockTab {
        return this.activeTab;
    }
    private readonly buttons = new Map<string, HTMLButtonElement>();

    /** 所属页签 id（`chart:SHFE.ag2612`）→ 切账户**只影响本页** ✓ */
    pageId = '';
    /** 多布局：当前焦点格（-1 = 单图）→ 切账户**只影响这一格** ✓ */
    cell = -1;

    constructor(private readonly send: (cmd: string, payload?: unknown) => void) {
        this.frameKey = `dock-${++DOCK_SEQ}`;
        this.element = document.createElement('div');
        this.element.className = 'desk-dock';

        // ---- tab strip -----------------------------------------------------
        this.tabs = document.createElement('div');
        this.tabs.className = 'desk-dock-tabs';
        // 顺序按用户要求：交易账户 / 编辑器 / 运行日志 ✓
        for (const [key, label] of [['account', '交易账户'],
                                    ['code', '编辑器'],
                                    ['log', '运行日志']] as const) {
            const tab = document.createElement('button');
            tab.className = 'desk-dock-tab';
            tab.textContent = label;
            tab.dataset.tab = key;
            tab.addEventListener('click', () => this.setTab(key));
            this.tabs.appendChild(tab);
            this.buttons.set(key, tab);
        }
        // ★ 切换账户下拉框：**放在交易账户页的子表行**（持仓/委托… 右侧、
        //   「导出 CSV」左边）—— 用户 2026-11-05 要求；它影响整块面板
        //   （卡片 + 四个子表），放在表格工具条上最省空间也最显眼 ✓
        this.accountSelect = document.createElement('select');
        this.accountSelect.className = 'desk-dock-account';
        this.accountSelect.title = '切换交易账户（快期模拟 / 实盘）';
        this.accountSelect.addEventListener('change', () => {
            if (this.accountSelect.disabled) return;
            // ★ 统一账户：发 key（kq / futu / real）+ **本页 id** ✓
            //   用户 2026-11-05：切账户只切当前页面，别动首页 / 其它图表
            const key = String(this.accountSelect.value || '');
            // ★ 先"钉住"用户的选择：每秒的账户补丁如果还带着旧 key，
            //   下拉框会被顶回去，看起来就是「切换失败」（用户实测 2026-11-18 ✗）
            this.pendingKey = key;
            this.pendingAt = Date.now();
            this.send('set_account_kind', {
                key,
                page: this.pageId,
                ...(this.cell >= 0 ? { cell: this.cell } : {}),
            });
            // 顺带刷新这一页的账户目录（`active` 也跟着对齐 ✓）
            this.send('account_kind', {
                page: this.pageId,
                ...(this.cell >= 0 ? { cell: this.cell } : {}),
            });
        });
        // ★ 最右：最大化 / 恢复（初始「最大化」，点一下隐藏图表区 ✓）
        const spacer = document.createElement('span');
        spacer.style.flex = '1 1 auto';
        this.tabs.appendChild(spacer);
        const maximize = document.createElement('button');
        maximize.className = 'desk-dock-action desk-dock-maximize';
        maximize.textContent = '⤢';
        maximize.title = '最大化（隐藏图表，只看交易 / 编辑器）';
        maximize.addEventListener('click', () => this.onToggleMaximize?.());
        this.tabs.appendChild(maximize);
        this.maximizeButton = maximize;

        // ---- cards ---------------------------------------------------------
        this.cards = document.createElement('div');
        this.cards.className = 'desk-dock-cards';

        // ---- sub tabs + table ---------------------------------------------
        this.subTabs = document.createElement('div');
        this.subTabs.className = 'desk-dock-subtabs';
        for (const [key, label] of TABLE_ORDER) {
            const tab = document.createElement('button');
            tab.className = 'desk-dock-subtab';
            tab.textContent = label;
            tab.dataset.table = key;
            tab.addEventListener('click', () => this.setTable(key));
            this.subTabs.appendChild(tab);
        }
        // ★ 平 / 反 / 全 / 撤 已统一到右侧「交易」面板（用户要求 ✓）
        this.actions = document.createElement('div');
        this.actions.className = 'desk-dock-actions';
        this.subTabs.appendChild(this.actions);

        // 账户下拉放在「导出 CSV」左边 ✓
        this.actions.appendChild(this.accountSelect);
        const exportButton = document.createElement('button');
        exportButton.className = 'desk-dock-action';
        exportButton.textContent = '导出 CSV';
        exportButton.addEventListener('click', () => this.exportCsv());
        this.actions.appendChild(exportButton);

        // ★ 面板默认右键菜单禁用（行内右键 → 我们自己的菜单 ✓）
        this.element.addEventListener('contextmenu', (event) => {
            event.preventDefault();
        });

        this.tableHost = document.createElement('div');
        this.tableHost.className = 'desk-dock-table';
        this.tableHost.addEventListener('scroll', () => {
            if (!this.virtualActive) return;
            scheduleFrame(`${this.frameKey}:scroll`,
                () => this._renderVirtualWindow());
        });

        this.ticketHost = document.createElement('div');
        this.ticketHost.className = 'desk-dock-ticket';
        this.ticketHost.style.display = 'none';
        const tableRow = document.createElement('div');
        tableRow.className = 'desk-dock-tablerow';
        tableRow.append(this.tableHost, this.ticketHost);

        this.accountPane = document.createElement('div');
        this.accountPane.className = 'desk-dock-pane';
        this.accountPane.append(this.cards, this.subTabs, tableRow);

        // ---- log -----------------------------------------------------------
        const logBar = document.createElement('div');
        logBar.className = 'desk-dock-logbar';
        const filter = document.createElement('input');
        filter.className = 'desk-input desk-dock-logfilter';
        filter.placeholder = '过滤日志…';
        filter.addEventListener('input', () => this._filterLog(filter.value));
        const copy = document.createElement('button');
        copy.className = 'desk-dock-action';
        copy.textContent = '复制';
        copy.addEventListener('click', () => {
            void navigator.clipboard?.writeText(this.logList.innerText);
        });
        const clear = document.createElement('button');
        clear.className = 'desk-dock-action';
        clear.textContent = '清空';
        clear.addEventListener('click', () => { this.logList.textContent = ''; });
        logBar.append(filter, copy, clear);
        this.logList = document.createElement('div');
        this.logList.className = 'desk-dock-log';
        this.logPane = document.createElement('div');
        this.logPane.className = 'desk-dock-pane';
        this.logPane.append(logBar, this.logList);

        this.editorPane = document.createElement('div');
        this.editorPane.className = 'desk-dock-pane desk-dock-editor';
        this.editorPane.style.display = 'none';
        this.editorPane.style.padding = '0';
        this.element.append(this.tabs, this.accountPane, this.logPane,
                            this.editorPane);
        this.setTab('account');
        this.setTable('positions');
    }

    /** 最大化状态 → 图标在「最大化 ⤢ / 恢复 ⤡」之间切换 ✓ */
    setMaximized(maximized: boolean): void {
        const button = this.maximizeButton;
        if (!button) return;
        button.textContent = maximized ? '⤡' : '⤢';
        button.title = maximized
            ? '恢复（回到上次图表 / 面板的比例）'
            : '最大化（隐藏图表，只看交易 / 编辑器）';
        button.classList.toggle('on', maximized);
    }

    // ------------------------------------------------------------ tabs
    setTab(tab: DockTab): void {
        this.activeTab = tab;
        for (const [key, button] of this.buttons) {
            button.classList.toggle('on', key === tab);
        }
        this.accountPane.style.display = tab === 'account' ? '' : 'none';
        this.logPane.style.display = tab === 'log' ? '' : 'none';
        this.editorPane.style.display = tab === 'code' ? '' : 'none';
        if (tab === 'account') {
            // ★ 带上本页 id / 焦点格：后端按这一页推账户数据（多标签时不能再
            //   拿 tabs 里的第一个合约冒充 ✗）
            const where = {
                ...(this.pageId ? { page: this.pageId } : {}),
                ...(this.cell >= 0 ? { cell: this.cell } : {}),
            };
            this.send('account', where);
            this.send('account_kind', where);   // 顺带刷新账户目录 ✓
        }
        if (tab === 'code') this.onEditorOpen?.();
        this.onTabChange?.(tab);
    }

    setTable(table: string): void {
        this.activeTable = table;
        this.subTabs.querySelectorAll<HTMLElement>('.desk-dock-subtab')
            .forEach((node) => {
                node.classList.toggle('on', node.dataset.table === table);
            });
        // 动作按钮已搬到右侧「交易」面板 → 这里只切表 ✓
        this._renderTable();
    }

    // ------------------------------------------------------------ data
    /** 账户目录（两个下拉框共用 ✓）→ 重绘下拉框 */
    setAccountCatalog(catalog: {
        items?: Array<{ key: string; label: string; available?: boolean;
                        kind?: string }>;
        active?: string;
    } | null): void {
        this.accountCatalog = catalog;
        this._renderAccounts();
    }

    setAccount(payload: AccountPayload): void {
        this.payload = payload || { type: 'account' };
        try {
            const vals = (this.payload.values || {}) as Record<string, unknown>;
            const bal = String(vals.balance ?? '');
            const mark = `${String((this.payload as unknown as {
                key?: string }).key || '')}|${bal}`;
            const store = (this as unknown as { _dbgMark?: string })._dbgMark;
            if (store !== mark) {
                (this as unknown as { _dbgMark?: string })._dbgMark = mark;
                this.send('client_log', {
                    level: 'info',
                    text: `[acctdbg] dock-set key=${String((this.payload as unknown as {
                        key?: string }).key || '')} bal=${bal}`,
                });
            }
        } catch { /* ignore */ }
        // P0-3：每拍账户补丁可能连着来几条 → 同一帧只排版一次 ✓
        scheduleFrame(this.frameKey, () => {
            // ★ 三个渲染**各包一层**（用户 2026-12-24）：以前任何一个抛错，
            //   后面的表就不画了（卡片出错 → 持仓 / 委托列表一直停在旧值 ✗）
            for (const step of [this._renderCards, this._renderAccounts,
                this._renderTable]) {
                try {
                    step.call(this);
                } catch (error) {
                    // eslint-disable-next-line no-console
                    console.error('[dock] 渲染失败', error);
                }
            }
            try {
                // 诊断日志：只在「卡片文字**变了**」时写一行（以前每秒一条 ✗）
                const text = String(this.cards.textContent || '').slice(0, 70);
                const store = (this as unknown as { _dbgCards?: string });
                if (store._dbgCards !== text) {
                    store._dbgCards = text;
                    const vals = (this.payload.values || {}) as Record<
                        string, unknown>;
                    const keys = ((this.payload.fields || []) as AccountField[])
                        .slice(0, 3)
                        .map((f) => `${f.key}=${String(vals[f.key])}`)
                        .join(',');
                    this.send('client_log', {
                        level: 'info',
                        text: `[acctdbg] dock-drawn cards="${text}"`
                            + ` vals=[${keys}]`,
                    });
                }
            } catch { /* ignore */ }
        });
    }

    /** 把自定义交易控件放进「交易账户」页（列表右侧；不传 = 移除）✓ */
    setTicket(element: HTMLElement | null): void {
        this.ticketHost.textContent = '';
        if (element) {
            this.ticketHost.appendChild(element);
            this.ticketHost.style.display = '';
        } else {
            this.ticketHost.style.display = 'none';
        }
    }

    appendLog(text: string, level = 'info', ts = ''): void {
        const line = document.createElement('div');
        line.className = `desk-log-line ${level}`;
        line.textContent = `${ts ? `[${ts}] ` : ''}${text}`;
        this.logList.appendChild(line);
        while (this.logList.childElementCount > LOG_LIMIT) {
            this.logList.firstElementChild?.remove();
        }
        this.logList.scrollTop = this.logList.scrollHeight;
    }

    // ------------------------------------------------------------ render
    private _renderCards(): void {
        const fields = this.payload.fields || [];
        if (!this.cardList) {
            this.cards.textContent = '';
            this.cardList = new KeyedList<AccountField>(this.cards, {
                key: (field) => String(field.key || field.title || ''),
                create: () => {
                    const card = document.createElement('div');
                    card.className = 'desk-dock-card';
                    const key = document.createElement('span');
                    key.className = 'k';
                    const value = document.createElement('b');
                    card.append(key, value);
                    return card;
                },
                update: (node, field) => {
                    const key = node.firstElementChild as HTMLElement | null;
                    const valueNode = node.children[1] as HTMLElement | null;
                    setText(key, ct(String(field.title || '')));
                    // ★ 必须**每次**从 `this.payload` 现取（用户 2026-12-24）：
                    //   `cardList` 只建一次 → 以前闭包里那份 `values` 永远是
                    //   第一次的 → 静态权益 / 账户权益 / 持仓盈亏 永远不变 ✗
                    const fresh: Record<string, unknown> =
                        (this.payload.values || {}) as Record<string, unknown>;
                    const raw = fresh[field.key];
                    const number = Number(raw);
                    const colored = ['position_profit', 'close_profit',
                        'float_profit'].includes(field.key)
                        && Number.isFinite(number) && number !== 0;
                    const text = raw === null || raw === undefined
                        ? '--'
                        : (field.percent
                            ? `${(number * 100).toFixed(2)}%`
                            : money(number));
                    setText(valueNode, text);
                    setClass(valueNode, 'up', colored && number > 0);
                    setClass(valueNode, 'down', colored && number < 0);
                },
            });
        }
        this.cardList.sync(fields);
    }

    private _renderAccounts(): void {
        // ★ 统一账户目录（快期模拟 / 富途模拟 / TqAccount）：
        //   下拉框**常驻**；没登录的那项置灰不可选（用户 2026-11-05 ✓）
        const replayPayload = String((this.payload as unknown as {
            kind?: string }).kind || '') === 'replay'
            || (this.payload as unknown as { replay?: boolean }).replay === true;
        const replayLocked = replayPayload
            || (this.accountCatalog as unknown as { locked?: boolean })
                ?.locked === true;
        let catalog = replayPayload
            ? [{key: 'local', label: '本地模拟', kind: 'local',
                available: true}]
            : (this.accountCatalog?.items || []);
        // ★ 优先用**这份账户补丁自己的 key**：目录里的 `active` 可能是
        //   首页 / 其它页面的（用户 2026-11-05：切到富途模拟后立刻被顶回
        //   「快期模拟」✗ —— 每秒的账户补丁带着目录里的旧 active）
        let active = String((this.payload as unknown as { key?: string }).key
            || this.accountCatalog?.active || '');
        if (replayPayload) active = 'local';
        // ★ 用户刚切过、后端补丁还没到 → 一直显示他选的那个（最多 5 秒）
        if (!replayLocked && this.pendingKey) {
            if (Date.now() - this.pendingAt > 5000) {
                this.pendingKey = '';
            } else if (active === this.pendingKey) {
                this.pendingKey = '';          // 后端已确认 ✓
            } else {
                active = this.pendingKey;
            }
        }
        // ★ 目录还没到（或为空）→ 退回账户补丁里的 labels，**别把下拉清空** ✗
        if (!catalog.length) {
            catalog = (this.payload.labels || []).map((label, index) => ({
                key: String(index), label, available: true,
            }));
        }
        this.accountSelect.textContent = '';
        for (const item of catalog) {
            const option = document.createElement('option');
            option.value = String(item.key || '');
            option.textContent = ct(String(item.label || ''));
            option.disabled = item.available === false;
            if (item.available === false) {
                option.textContent += ct('（未登录）');
            }
            this.accountSelect.appendChild(option);
        }
        if (active) {
            const known = Array.prototype.slice.call(this.accountSelect.options)
                .some((option: HTMLOptionElement) => option.value === active);
            if (known) this.accountSelect.value = active;
        }
        // ★ 选中项一变就打一行 console（诊断「下拉框被顶回旧账户」✓）
        const now = this.accountSelect.value;
        if (now !== this.lastActiveKey) {
            this.lastActiveKey = now;
            const patchKey = String(
                (this.payload as unknown as { key?: string }).key || '');
            console.info('[dock] 账户选中项 →', now, '｜补丁 key =', patchKey,
                         '｜目录 active =', this.accountCatalog?.active || '');
        }
        // 常驻显示（有登录的才可选；全都没登录时整体置灰 ✓）
        this.accountSelect.style.display = '';
        const anyOn = catalog.some((item) => item.available !== false);
        this.accountSelect.disabled = !anyOn;
        // ★ 回放期间临时锁定「本地模拟」，退出回放后恢复普通账户选择 ✓
        if (replayLocked) {
            this.accountSelect.disabled = true;
            this.accountSelect.title = '回放中已锁定「本地模拟」账户，退出回放后恢复';
        } else {
            this.accountSelect.title = '切换交易账户（快期模拟 / 实盘）';
        }
    }

    private _cellClass(text: string): string {
        return text.startsWith('+') ? 'up'
            : (text.startsWith('-') ? 'down' : '');
    }

    private _rowKey(raw: Record<string, unknown>, index: number,
                    row: unknown[]): string {
        if (this.activeTable === 'positions') {
            return `${String(raw.symbol || row[0] || '')}|${String(raw.side || '')}`;
        }
        const id = raw.order_id ?? raw.trade_id ?? raw.id;
        if (id !== undefined && id !== null && String(id)) return String(id);
        return `${index}:${String(row[0] ?? '')}`;
    }

    private _ensureTableSkeleton(columns: string[],
                                 rows: unknown[][]): void {
        const sig = `${this.activeTable}|${columns.join('')}`;
        const virtual = rows.length > VIRTUAL_THRESHOLD;
        if (this.tableHead && this.tableBody
                && this.tableColumnsSig === sig
                && this.virtualActive === virtual) {
            return;
        }
        this.tableColumnsSig = sig;
        this.virtualActive = virtual;
        this.tableHost.textContent = '';
        this.rowsList = null;
        const head = document.createElement('div');
        head.className = 'desk-dock-tr head';
        head.style.gridTemplateColumns =
            `repeat(${columns.length}, minmax(0, 1fr))`;
        for (const column of columns) {
            const span = document.createElement('span');
            span.textContent = ct(String(column ?? ''));
            head.appendChild(span);
        }
        const body = document.createElement('div');
        body.className = 'desk-dock-tbody';
        body.classList.toggle('virtual', virtual);
        if (virtual) {
            body.style.position = 'relative';
            body.style.height = `${rows.length * DOCK_ROW_HEIGHT}px`;
        }
        this.tableHead = head;
        this.tableBody = body;
        this.tableHost.append(head, body);
        this.virtualRows = [];
    }

    private _makeTableRow(): HTMLDivElement {
        const line = document.createElement('div');
        line.className = 'desk-dock-tr';
        line.addEventListener('click', () => {
            this._selectRow(Number(line.dataset.index));
        });
        line.addEventListener('contextmenu', (event) => {
            event.preventDefault();
            const index = Number(line.dataset.index);
            this._selectRow(index);
            const raw = (this._rawForTable() || [])[index] || {};
            this._openRowMenu(event, raw, index);
        });
        line.addEventListener('dblclick', () => {
            if (this.activeTable !== 'positions') return;
            const index = Number(line.dataset.index);
            const item = (this._rawForTable() || [])[index] || {};
            const symbol = String(item.symbol || '');
            if (!symbol || !this.onOpenSymbol) return;
            this.onOpenSymbol(symbol, String(item.name || ''));
        });
        return line;
    }

    private _rawForTable(): Array<Record<string, unknown>> {
        const table = (this.payload.tables || {})[this.activeTable] || {};
        return (table as unknown as {
            raw?: Array<Record<string, unknown>>;
        }).raw || [];
    }

    private _updateTableRow(line: HTMLDivElement, row: unknown[],
                            index: number, columns: string[]): void {
        line.dataset.index = String(index);
        setClass(line, 'on', index === this.selectedRow);
        setStyle(line, 'grid-template-columns',
            `repeat(${columns.length}, minmax(0, 1fr))`);
        if (this.virtualActive) {
            setStyle(line, 'position', 'absolute');
            setStyle(line, 'left', '0');
            setStyle(line, 'right', '0');
            setStyle(line, 'top', '0');
            setStyle(line, 'height', `${DOCK_ROW_HEIGHT}px`);
            setStyle(line, 'transform',
                `translateY(${index * DOCK_ROW_HEIGHT}px)`);
        }
        while (line.childElementCount < columns.length) {
            line.appendChild(document.createElement('span'));
        }
        while (line.childElementCount > columns.length) {
            line.lastElementChild?.remove();
        }
        for (let col = 0; col < columns.length; col += 1) {
            const span = line.children[col] as HTMLElement;
            const text = String(row[col] ?? '');
            setText(span, text);
            const cls = this._cellClass(text);
            setClass(span, 'up', cls === 'up');
            setClass(span, 'down', cls === 'down');
        }
    }

    private _renderVirtualWindow(): void {
        if (!this.virtualActive || !this.tableBody) return;
        const rows = this.virtualRows;
        const scrollTop = Number(this.tableHost.scrollTop) || 0;
        const height = Number(this.tableHost.clientHeight) || 360;
        const first = Math.max(0,
            Math.floor(scrollTop / DOCK_ROW_HEIGHT) - 6);
        const last = Math.min(rows.length,
            Math.ceil((scrollTop + height) / DOCK_ROW_HEIGHT) + 6);
        const columns = ((this.payload.tables || {})[this.activeTable]
            || {}).columns || [];
        if (!this.rowsList) {
            this.rowsList = new KeyedList(this.tableBody, {
                key: (item) => this._rowKey(item.raw, item.index, item.row),
                create: () => this._makeTableRow(),
                update: (node, item) => this._updateTableRow(
                    node as HTMLDivElement, item.row, item.index,
                    columns as string[]),
            });
        }
        this.rowsList.sync(rows.slice(first, last));
    }

    private _renderTable(): void {
        const table = (this.payload.tables || {})[this.activeTable] || {};
        const columns = table.columns || [];
        const rows = table.rows || [];
        if (!columns.length) {
            this.tableHost.textContent = '';
            this.rowsList = null;
            this.tableHead = null;
            this.tableBody = null;
            this.tableColumnsSig = '';
            this.virtualActive = false;
            this.virtualRows = [];
            const empty = document.createElement('div');
            empty.className = 'desk-dock-empty';
            empty.textContent = '（暂无数据）';
            this.tableHost.appendChild(empty);
            return;
        }
        if (!rows.length) {
            // ★ 有列但 0 行：显示“暂无数据”，不要只留表头 ✗
            this.tableHost.textContent = '';
            this.rowsList = null;
            this.tableHead = null;
            this.tableBody = null;
            this.tableColumnsSig = '';
            this.virtualActive = false;
            this.virtualRows = [];
            const head = document.createElement('div');
            head.className = 'desk-dock-tr head';
            head.style.gridTemplateColumns =
                `repeat(${columns.length}, minmax(0, 1fr))`;
            for (const column of columns) {
                const span = document.createElement('span');
                span.textContent = ct(String(column ?? ''));
                head.appendChild(span);
            }
            const body = document.createElement('div');
            body.className = 'desk-dock-tbody';
            const empty = document.createElement('div');
            empty.className = 'desk-dock-empty';
            empty.textContent = '（暂无数据）';
            body.appendChild(empty);
            this.tableHost.append(head, body);
            this.tableHead = head;
            this.tableBody = body;
            return;
        }
        const raw = this._rawForTable();
        this._ensureTableSkeleton(columns, rows);
        const items = rows.map((row, index) => ({
            row, raw: raw[index] || {}, index,
        }));
        if (this.virtualActive) {
            this.virtualRows = items;
            if (this.tableBody) {
                this.tableBody.style.height =
                    `${rows.length * DOCK_ROW_HEIGHT}px`;
            }
            this._renderVirtualWindow();
            return;
        }
        if (!this.rowsList || !this.tableBody) {
            this.rowsList = new KeyedList(this.tableBody!, {
                key: (item) => this._rowKey(item.raw, item.index, item.row),
                create: () => this._makeTableRow(),
                update: (node, item) => this._updateTableRow(
                    node as HTMLDivElement, item.row, item.index, columns),
            });
        }
        this.rowsList.sync(items);
    }

    private _selectRow(index: number): void {
        if (!Number.isFinite(index)) return;
        this.selectedRow = index;
        const host = this.tableBody;
        if (!host) return;
        host.querySelectorAll<HTMLElement>('.desk-dock-tr').forEach((node) => {
            setClass(node, 'on', Number(node.dataset.index) === index);
        });
    }

    /** 当前选中的行（切表重置 ✓） */
    private selectedRow = -1;

    /** 行右键菜单（持仓 → 平 / 反 / 全；委托 → 撤 / 全 ✓） */
    private _openRowMenu(event: MouseEvent, raw: Record<string, unknown>,
                         index: number): void {
        const table = this.activeTable;
        const symbol = String(raw.symbol || '');
        const volume = Number(raw.volume) || 0;
        const items: MenuItem[] = [];
        if (table === 'positions') {
            // ★ 实盘：平 / 反 / 全 都要二次确认（和交易面板一致 ✓）
            const real = (this.payload as unknown as { real?: boolean }).real
                === true;
            const guard = (text: string): boolean => {
                if (!real) return true;
                return window.confirm(ctf('【实盘】{v1} 确认执行？', { v1: ct(text) }));
            };
            // ★ 锁仓时同一合约有**多 / 空两行** → 必须带 `side`，
            //   否则后端不知道平哪一边（用户实测 2026-11-05 ✗）
            const rowSide = String(raw.side || '');
            const sideText = rowSide ? `${rowSide}单` : '该合约';
            // ★ 本面板当前账户名（每个图表页 / 每格各自独立 ✓）
            const label = String(
                (this.payload as unknown as { label?: string }).label || '');
            const ownSymbol = String(
                (this.payload as unknown as { symbol?: string }).symbol || '');
            items.push({
                label: `平（对手价平 ${sideText} ${volume || ''} 手）`,
                run: () => {
                    if (!guard(ctf('平 {v1} {v2} 手', { v1: ct(sideText), v2: volume }))) return;
                    this.send('position_action', {
                        action: 'close', symbol, volume, side: rowSide,
                        // ★ 账户按**页**切 → 平仓也要指明是哪一页
                        page: this.pageId,
                    });
                },
            }, {
                label: `反（平 ${sideText} ${volume || ''} 手后反向开）`,
                run: () => {
                    if (!guard(ctf('反手 {v1} {v2} 手', { v1: ct(sideText), v2: volume }))) return;
                    this.send('position_action', {
                        action: 'reverse', symbol, volume, side: rowSide,
                        page: this.pageId,
                    });
                },
            }, {
                label: `全（平掉全部多空持仓 · 本账户所有合约`
                    + `${label ? ` · ${label}` : ''}）`,
                separator: true,
                run: () => {
                    if (!guard(ctf('平掉「{v1}」全部持仓', { v1: ct(label || '当前账户') }))) return;
                    // ★ 必须带 `symbol`：后端据此选**这一页的账户**
                    //   （以前不带 → 用首页账户 → 期货页提示"富途模拟" ✗）
                    this.send('position_action', {
                        action: 'all', symbol: ownSymbol || symbol, page: this.pageId,
                    });
                },
            });
        } else {
            const alive = raw.alive !== false;
            const orderId = String(raw.order_id || '');
            items.push({
                label: '撤（撤掉这笔委托）',
                disabled: !alive || !orderId,
                run: () => this.send('order_action', {
                    action: 'cancel', symbol, order_id: orderId,
                    page: this.pageId,
                }),
            }, {
                label: '全（撤掉所有未成交委托）',
                separator: true,
                run: () => this.send('order_action', {
                    action: 'cancel_all', symbol, page: this.pageId,
                }),
            });
        }
        void index;
        showMenu(Math.round(event.clientX), Math.round(event.clientY), items);
    }

    /**
     * 打开「修改委托单」弹窗（后端 `order_detail` 补丁 → 这里 ✓）
     *
     * 预填合约 / 买卖开平 / 手数 / 价格；提交后发 `order_modify`
     * （= 撤旧单 + 按新价新量重下 ✓）
     */
    openModifyOrder(detail: Record<string, unknown>): void {
        const symbol = String(detail.symbol || '');
        const orderId = String(detail.order_id || '');
        if (!symbol || !orderId) return;
        const direction = String(detail.direction || '').toUpperCase();
        const offset = String(detail.offset || '').toUpperCase();
        const sideLabel = (direction === 'BUY' ? '买' : '卖')
            + (offset === 'OPEN' ? '开' : '平');
        openOrderModifyDialog({
            symbol,
            sideLabel,
            volume: Number(detail.volume) || 1,
            price: Number(detail.price) || null,
            decimals: Number(detail.decimals) || 2,
            onSave: (volume, price) => {
                this.send('order_modify', {
                    symbol, order_id: orderId, volume, price, direction,
                    offset,
                });
            },
        });
    }

    /**
     * 当前子表 → CSV（浏览器直接下载；Qt 里同样可用 ✓）
     *
     * 价格列已经是**按合约小数位**预格式化的字符串（后端 `_money(x, decimals)`），
     * 这里再兜一层：万一某格是**数字**，按表格的 `decimals`（若有）格式化，
     * 保证导出的 CSV 和界面上看到的位数一致 ✓
     */
    exportCsv(): void {
        const table = (this.payload.tables || {})[this.activeTable] || {};
        const columns = table.columns || [];
        const rows = table.rows || [];
        if (!columns.length) {
            this.send('toast_local', { text: '当前表没有数据' });
            return;
        }
        const digits = Number((table as unknown as { decimals?: number })
            .decimals);
        const places = Number.isFinite(digits)
            ? Math.max(0, Math.min(6, Math.round(digits))) : 2;
        // 数字 → 固定小数位；"3,600" 这种**带千分位的字符串**去掉逗号
        // （Excel 会把 `"3,600"` 当文本，二次计算就废了 ✗）
        const cellText = (cell: unknown): string => {
            if (typeof cell === 'number' && Number.isFinite(cell)) {
                return cell.toFixed(places);
            }
            const text = String(cell ?? '');
            return /^-?\d{1,3}(,\d{3})+(\.\d+)?$/.test(text)
                ? text.replace(/,/g, '') : text;
        };
        const escape = (value: unknown) => {
            const text = cellText(value);
            const needs = text.includes('"') || text.includes(',')
                || text.includes('\n');
            return needs ? `"${text.replace(/"/g, '""')}"` : text;
        };
        const lines = [columns.map(escape).join(',')];
        for (const row of rows) lines.push(row.map(escape).join(','));
        const stamp = new Date().toISOString().replace(/[:T]/g, '-').slice(0, 19);
        const name = `${this.activeTable}_${stamp}.csv`;
        if (this.onExport && this.onExport(name, lines.join('\n'))) return;
        const blob = new Blob(['\ufeff' + lines.join('\n')],
            { type: 'text/csv;charset=utf-8' });
        const link = document.createElement('a');
        link.download = name;
        link.href = URL.createObjectURL(blob);
        link.click();
        window.setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    }

    private _filterLog(text: string): void {
        const needle = text.trim().toLowerCase();
        this.logList.querySelectorAll<HTMLElement>('.desk-log-line')
            .forEach((line) => {
                line.style.display = !needle
                    || line.textContent!.toLowerCase().includes(needle)
                    ? '' : 'none';
            });
    }

    get tab(): DockTab {
        return this.activeTab;
    }
}
