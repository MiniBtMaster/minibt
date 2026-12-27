/**
 * InfoPage —— **资讯中心**（v1.3.7-62，P0）
 *
 * 三个分区（左栏，和「指标和策略」页同一套风格）：
 *
 * | 分区 | 数据源（AkShare） | 刷新 |
 * | --- | --- | --- |
 * | 快讯 | `stock_info_global_sina`（备：`stock_info_global_em`） | 60s 自动 |
 * | 要闻 | `stock_news_main_cx`（财新精选） | 手动 / 10min |
 * | 日历 | `news_economic_baidu`（按天传日期） | 手动 / 6h |
 *
 * 行为约定：
 * * 打开页面就发一次命令 → 后端**先回缓存**（立刻有内容），再后台刷新推送；
 * * 后端没装 AkShare → 显示一条安装命令（不影响其它页面）；
 * * 条目右键：复制标题 / 打开原文 / 让 AI 分析（走 PI 会话，`pi_send`）；
 * * 条目里的链接 / 股票代码不做自动跳转（P1 再做联动）。
 */
import { MenuItem, showMenu } from './menu';
import { themeMode } from './theme';
import { esc } from './pi-util';
import { attachBackToTop } from './back-to-top';
import { p8T } from './i18n/phase8-i18n';

export interface InfoPageOptions {
    theme: string;
    onCommand: (cmd: string, payload?: unknown) => void;
    onToast?: (level: string, text: string) => void;
    /** 「让 AI 分析这条」→ 打开 PI 悬浮窗并把内容发过去 ✓ */
    onAnalyze?: (text: string, title?: string) => void;
}

type InfoKind = 'flash' | 'market' | 'overseas' | 'calendar' | 'macro'
    | 'futures';

interface NewsItem {
    id?: string;
    title?: string;
    summary?: string;
    source?: string;
    source_id?: string;
    sources?: string[];
    source_ids?: string[];
    url?: string;
    published?: string;
    kind?: string;
    symbol?: string;
    importance_level?: string;
}

interface CalendarItem {
    id?: string;
    day?: string;
    time?: string;
    region?: string;
    country?: string;
    event?: string;
    title?: string;
    actual?: string;
    forecast?: string;
    previous?: string;
    importance?: number;
    importance_level?: string;
    category?: string;
    source?: string;
    source_id?: string;
    sources?: string[];
    source_ids?: string[];
}

const KIND_LABEL: Record<InfoKind, string> = {
    flash: '快讯',
    market: '要闻',
    // ★ 2026-12-26：海外新闻（英文，Yahoo Finance；`desk_news{action:'overseas'}`）
    overseas: '海外',
    calendar: '日历',
    macro: '宏观',
    futures: '期货',
};

/** 自动刷新间隔（只有快讯开 ✓） */
const AUTO_MS = 60000;

export class InfoPage {
    readonly element: HTMLDivElement;
    private readonly options: InfoPageOptions;
    private kind: InfoKind = 'flash';
    private news: NewsItem[] = [];
    private calendar: CalendarItem[] = [];
    private macro: Array<Record<string, unknown>> = [];
    /** 宏观页筛选：地区 / 类别（空 = 全部 ✓） */
    private macroRegion = '';
    private macroKind = '';
    /** 期货 tab：当前标的（默认取图表里第一个合约 ✓） */
    private futuresSymbol = '';
    private futuresData: Record<string, unknown> = {};
    /** 图表里的合约（多布局会一起带上） */
    private charts: string[] = [];
    private query = '';
    private status: Record<string, unknown> = {};
    /** 资讯来源健康度（`info_status` / `info_sources` / 刷新补丁 ✓） */
    private sourceStatus: Array<Record<string, unknown>> = [];
    /** 自选 / 持仓关键词（`info_related` 补丁 ✓） */
    private relatedSymbols: string[] = [];
    private relatedNames: string[] = [];
    private relatedOnly = false;
    /** AI 摘要：上次缓存 / 运行状态 */
    private summary: Record<string, unknown> = {};
    private summaryAt = 0;
    private notice = '';
    private readonly list: HTMLDivElement;
    private readonly side: HTMLDivElement;
    private readonly body: HTMLDivElement;
    private readonly filters: HTMLDivElement;
    private rangeSelect!: HTMLSelectElement;
    private regionSelect!: HTMLSelectElement;
    private importanceSelect!: HTMLSelectElement;
    private categorySelect!: HTMLSelectElement;
    private rangeStartInput!: HTMLInputElement;
    private rangeEndInput!: HTMLInputElement;
    private customRange!: HTMLElement;
    /** 时间 / 日历筛选状态（切 tab 不丢 ✓） */
    private range = '3d';
    private rangeStart = '';
    private rangeEnd = '';
    private region = '';
    private importance = '';
    private category = '';
    /** 来源多选：null = 全部；空数组 = 一个也不选 ✓ */
    private newsSources: string[] | null = null;
    private calendarSources: string[] | null = null;
    /** 最近一次快讯（日历双栏右栏用 ✓） */
    private flash: NewsItem[] = [];
    private readonly tabs = new Map<InfoKind, HTMLButtonElement>();
    private readonly search: HTMLInputElement;
    private readonly statusChip: HTMLSpanElement;
    private relatedButton: HTMLButtonElement | null = null;
    private timer: number | null = null;

    constructor(options: InfoPageOptions) {
        this.options = options;
        this.element = document.createElement('div');
        this.element.className = `desk-info theme-${themeMode(options.theme)}`;

        const head = document.createElement('div');
        head.className = 'desk-info-head';
        const nav = document.createElement('div');
        nav.className = 'desk-info-nav';
        for (const kind of ['flash', 'market', 'overseas', 'calendar',
                            'macro', 'futures'] as InfoKind[]) {
            const button = document.createElement('button');
            button.className = 'desk-info-tab';
            button.textContent = KIND_LABEL[kind];
            button.addEventListener('click', () => this.open(kind));
            nav.appendChild(button);
            this.tabs.set(kind, button);
        }
        this.search = document.createElement('input');
        this.search.className = 'desk-info-search';
        this.search.placeholder = '搜索已缓存的资讯（回车）';
        this.search.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter') return;
            this.query = this.search.value.trim();
            this._request();
        });
        this.statusChip = document.createElement('span');
        this.statusChip.className = 'desk-info-status';
        this.statusChip.textContent = '…';
        const refresh = document.createElement('button');
        refresh.className = 'desk-info-btn';
        refresh.textContent = '刷新';
        refresh.addEventListener('click', () => this._request(true));
        // ★ AI 摘要：把这批资讯丢给 PI 会话（复用 pi_send ✓）
        const relate = document.createElement('button');
        relate.className = 'desk-info-btn';
        relate.textContent = '只看自选/持仓';
        relate.title = '按自选、持仓、已打开图表的合约过滤资讯';
        relate.addEventListener('click', () => {
            this.relatedOnly = !this.relatedOnly;
            relate.classList.toggle('on', this.relatedOnly);
            this.options.onCommand('info_related', {});
            this._render();
            this._request();
        });
        this.relatedButton = relate;
        const summarize = document.createElement('button');
        summarize.className = 'desk-info-btn';
        summarize.textContent = 'AI 摘要';
        summarize.title = '让 PI 总结当前资讯（同一天复用上次结果；按住 Shift 点重新生成）';
        summarize.addEventListener('click', (event) => {
            this._summarize(!event.shiftKey);
        });
        head.append(nav, this.search, this.statusChip, relate, summarize,
                    refresh);

        this.filters = document.createElement('div');
        this.filters.className = 'desk-info-filters';
        this._buildFilters();
        this.body = document.createElement('div');
        this.body.className = 'desk-info-body';
        this.list = document.createElement('div');
        this.list.className = 'desk-info-list';
        this.side = document.createElement('div');
        this.side.className = 'desk-info-side';
        this.body.append(this.list, this.side);
        this.element.append(head, this.filters, this.body);
        attachBackToTop(this.element, this.list);
        this._renderTabs();
        this._renderFilterBar();
        this._render();
    }

    private _buildFilters(): void {
        this.filters.innerHTML = `
            <label>时间<select class="desk-info-select" data-info-filter="range">
                <option value="today">今天</option>
                <option value="3d">近3天</option>
                <option value="7d">近7天</option>
                <option value="custom">自定义</option>
            </select></label>
            <span class="desk-info-range-custom" data-info-custom>
                <input type="date" data-info-filter="start" title="开始日期">
                <span>~</span>
                <input type="date" data-info-filter="end" title="结束日期">
            </span>
            <label data-info-only="calendar">地区<select
                class="desk-info-select" data-info-filter="region">
                <option value="">全部</option>
                <option value="cn">中国</option>
                <option value="us">美国</option>
                <option value="eu">欧元区</option>
                <option value="jp">日本</option>
                <option value="uk">英国</option>
            </select></label>
            <label data-info-only="calendar">重要度<select
                class="desk-info-select" data-info-filter="importance">
                <option value="">全部</option>
                <option value="high">高</option>
                <option value="medium">中</option>
                <option value="low">低</option>
            </select></label>
            <label data-info-only="calendar">分类<select
                class="desk-info-select" data-info-filter="category">
                <option value="">全部</option>
                <option value="macro">宏观</option>
                <option value="data">数据</option>
                <option value="event">事件</option>
            </select></label>
            <details class="desk-info-source-pick" data-info-only="sources">
                <summary>数据源</summary>
                <div class="desk-info-source-pop">
                    <div class="desk-info-source-actions">
                        <button type="button" class="desk-info-btn"
                            data-info-src="all">全选</button>
                        <button type="button" class="desk-info-btn"
                            data-info-src="none">清空</button>
                    </div>
                    <div class="desk-info-source-items"
                        data-info-src-items></div>
                </div>
            </details>`;
        this.rangeSelect = this.filters.querySelector(
            '[data-info-filter="range"]') as HTMLSelectElement;
        this.regionSelect = this.filters.querySelector(
            '[data-info-filter="region"]') as HTMLSelectElement;
        this.importanceSelect = this.filters.querySelector(
            '[data-info-filter="importance"]') as HTMLSelectElement;
        this.categorySelect = this.filters.querySelector(
            '[data-info-filter="category"]') as HTMLSelectElement;
        this.rangeStartInput = this.filters.querySelector(
            '[data-info-filter="start"]') as HTMLInputElement;
        this.rangeEndInput = this.filters.querySelector(
            '[data-info-filter="end"]') as HTMLInputElement;
        this.customRange = this.filters.querySelector(
            '[data-info-custom]') as HTMLElement;
        this.filters.addEventListener('change',
            (event) => this._onFilterChange(event));
        this.filters.addEventListener('click',
            (event) => this._onFilterClick(event));
    }

    private _onFilterChange(event: Event): void {
        const target = event.target as HTMLInputElement | HTMLSelectElement;
        const key = String(target.dataset.infoFilter || '');
        if (key === 'range') {
            this.range = target.value || '3d';
            if (this.range !== 'custom') {
                this.rangeStart = '';
                this.rangeEnd = '';
            }
            this._renderFilterBar();
            this._request();
            return;
        }
        if (key === 'start') {
            this.rangeStart = target.value;
            this.range = 'custom';
            this._renderFilterBar();
            this._request();
            return;
        }
        if (key === 'end') {
            this.rangeEnd = target.value;
            this.range = 'custom';
            this._renderFilterBar();
            this._request();
            return;
        }
        if (key === 'region') {
            this.region = target.value;
            this._request();
            this._render();
            return;
        }
        if (key === 'importance') {
            this.importance = target.value;
            this._request();
            this._render();
            return;
        }
        if (key === 'category') {
            this.category = target.value;
            this._request();
            this._render();
            return;
        }
        const sourceName = String(target.dataset.infoSource || '');
        if (sourceName) {
            const current = this.kind === 'calendar'
                ? this.calendarSources : this.newsSources;
            let next = current === null
                ? this._availableSources()
                    .map((item) => String(item.name || ''))
                    .filter(Boolean)
                : [...current];
            const box = target as HTMLInputElement;
            if (box.checked) {
                if (!next.includes(sourceName)) next.push(sourceName);
            } else {
                next = next.filter((name) => name !== sourceName);
            }
            if (this.kind === 'calendar') this.calendarSources = next;
            else this.newsSources = next;
            this._renderFilterBar();
            this._request();
        }
    }

    private _onFilterClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        const action = target.closest<HTMLElement>(
            '[data-info-src]')?.dataset.infoSrc || '';
        if (!action) return;
        const value = action === 'all' ? null : [];
        if (this.kind === 'calendar') this.calendarSources = value;
        else this.newsSources = value;
        this._renderFilterBar();
        this._request();
    }

    private _availableSources(): Array<Record<string, unknown>> {
        const kind = this.kind === 'calendar' ? 'calendar' : 'news';
        const rows = this.sourceStatus.length ? this.sourceStatus
            : ((this.status.sources || []) as Array<
                Record<string, unknown>>);
        return rows.filter((item) => {
            if (!item) return false;
            const kinds = item.kinds;
            return Array.isArray(kinds)
                ? (kinds as unknown[]).map(String).includes(kind)
                : true;
        });
    }

    private _selectedSources(kind: 'news' | 'calendar'): string[] {
        const value = kind === 'calendar'
            ? this.calendarSources : this.newsSources;
        if (value === null) return [];
        if (!value.length) return ['__none__'];
        return [...value];
    }

    private _renderFilterBar(): void {
        if (!this.filters) return;
        const visible = this.kind === 'flash' || this.kind === 'market'
            || this.kind === 'overseas' || this.kind === 'calendar';
        this.filters.style.display = visible ? '' : 'none';
        if (!visible) return;
        this.rangeSelect.value = this.range;
        this.regionSelect.value = this.region;
        this.importanceSelect.value = this.importance;
        this.categorySelect.value = this.category;
        this.rangeStartInput.value = this.rangeStart;
        this.rangeEndInput.value = this.rangeEnd;
        this.customRange.style.display = this.range === 'custom' ? '' : 'none';
        const calendarOnly = this.kind === 'calendar';
        this.filters.querySelectorAll<HTMLElement>(
            '[data-info-only="calendar"]').forEach((node) => {
                node.style.display = calendarOnly ? '' : 'none';
            });
        const sourcePick = this.filters.querySelector<HTMLElement>(
            '[data-info-only="sources"]');
        const showSources = this.kind === 'flash' || this.kind === 'calendar';
        if (sourcePick) sourcePick.style.display = showSources ? '' : 'none';
        if (!showSources) return;
        const rows = this._availableSources();
        const selected = this.kind === 'calendar'
            ? this.calendarSources : this.newsSources;
        const host = this.filters.querySelector('[data-info-src-items]');
        if (host) {
            host.innerHTML = rows.map((item) => {
                const name = String(item.name || '');
                if (!name) return '';
                const checked = selected === null
                    || selected.includes(name);
                const enabled = item.enabled !== false;
                const healthy = item.healthy !== false
                    && !String(item.last_error || '');
                const needsKey = item.requires_key === true
                    && item.api_key_set !== true;
                const notes: string[] = [];
                if (item.last_error) notes.push(String(item.last_error));
                if (item.description) notes.push(String(item.description));
                if (!enabled) {
                    notes.push('未启用：在 设置 → 资讯数据源 或 设置 → 数据源 API Key 中保存 key 后启用');
                } else if (needsKey) {
                    notes.push('需要 API Key：在 设置 → 资讯数据源 中填写');
                }
                const title = notes.join('；') || name;
                const suffix = !enabled ? '（未启用）'
                    : (needsKey ? '（需 API Key）' : '');
                return `<label class="desk-info-source-item${
                    enabled ? '' : ' off'}" title="${esc(title)}">
                    <input type="checkbox" data-info-source="${esc(name)}"${
                        checked ? ' checked' : ''}${
                        enabled ? '' : ' disabled'}>
                    <span class="desk-info-source-dot${
                        healthy ? '' : ' bad'}"></span>
                    <span>${esc(String(item.label || name))}${esc(suffix)}</span></label>`;
            }).join('')
                || '<div class="desk-info-empty">暂无来源状态</div>';
        }
        const summary = sourcePick?.querySelector('summary');
        if (summary) {
            const total = rows.length;
            const picked = selected === null ? total : selected.filter(
                (name) => rows.some((item) => String(item.name) === name))
                .length;
            summary.textContent = selected === null
                ? `数据源：全部（${total}）`
                : `数据源：已选 ${picked}/${total}`;
        }
    }

    private _isoDay(offset = 0): string {
        const date = new Date();
        date.setHours(0, 0, 0, 0);
        date.setDate(date.getDate() + offset);
        const year = date.getFullYear();
        const month = String(date.getMonth() + 1).padStart(2, '0');
        const day = String(date.getDate()).padStart(2, '0');
        return `${year}-${month}-${day}`;
    }

    private _rangeDays(): number {
        if (this.range === 'today') return 1;
        if (this.range === '7d') return 7;
        if (this.range === 'custom') return 1;
        return 3;
    }

    private _sinceText(): string {
        if (this.range === 'today') return `${this._isoDay(0)} 00:00`;
        if (this.range === '3d') return `${this._isoDay(-2)} 00:00`;
        if (this.range === '7d') return `${this._isoDay(-6)} 00:00`;
        if (this.range === 'custom' && this.rangeStart) {
            return this.rangeStart;
        }
        return '';
    }

    setTheme(theme: string): void {
        this.element.className = `desk-info theme-${themeMode(theme)}`;
    }

    show(): void {
        this.element.style.display = 'flex';
        this._request();
        this._syncTimer();
        // 顺带问一次数据源状态（右上角徽标 ✓）
        this.options.onCommand('info_status', {});
        // 自选 / 持仓关键词（资讯右键「打开图表」要认标的 ✓）
        this.options.onCommand('info_related', {});
    }

    hide(): void {
        this.element.style.display = 'none';
        this._syncTimer();
    }

    destroy(): void {
        if (this.timer) window.clearInterval(this.timer);
        this.element.remove();
    }

    /** 图表里的合约（期货 tab 的标的下拉；多布局会一起带上 ✓） */
    setCharts(symbols: string[], active = ''): void {
        this.charts = (symbols || []).filter(Boolean);
        if (active && !this.futuresSymbol) this.futuresSymbol = active;
        if (!this.futuresSymbol && this.charts.length) {
            this.futuresSymbol = this.charts[0];
        }
        if (this.kind === 'futures') this._render();
    }

    /** 切分区（也供外部：`desk_info_open{kind}` 用 ✓） */
    open(kind: InfoKind): void {
        this.kind = KIND_LABEL[kind] ? kind : 'flash';
        this.query = '';
        this.search.value = '';
        this._renderTabs();
        this._render();
        this._request();
        this._syncTimer();
    }

    /** 后端补丁（`info_news` / `info_calendar` / `info_status` ✓） */
    apply(patch: Record<string, unknown>): void {
        const type = String(patch.type || '');
        if (type === 'info_status') {
            this.status = patch;
            if (Array.isArray(patch.sources)) {
                this.sourceStatus = patch.sources as Array<
                    Record<string, unknown>>;
            }
            this._renderStatus();
            this._renderFilterBar();
            return;
        }
        if (type === 'info_sources') {
            if (Array.isArray(patch.items)) {
                this.sourceStatus = patch.items as Array<
                    Record<string, unknown>>;
            }
            this._renderStatus();
            this._renderFilterBar();
            return;
        }
        if (type === 'info_news') {
            const kind = String(patch.kind || 'flash');
            if (Array.isArray(patch.sources)) {
                this.sourceStatus = patch.sources as Array<
                    Record<string, unknown>>;
                this._renderFilterBar();
            }
            // 只认当前分区（别的分区的迟到补丁不覆盖列表 ✗）
            if (kind !== 'flash' && kind !== 'market' && kind !== 'overseas'
                    && kind !== 'calendar') {
                return;
            }
            const items = (patch.items || []) as NewsItem[];
            if (kind === 'flash') {
                this.flash = items;
                if (this.kind === 'calendar') {
                    this._renderSideFlash();
                    return;
                }
            }
            if (kind !== this.kind) {
                this._renderStatus();
                return;
            }
            this.news = items;
            this.notice = String(patch.error || '');
            this._renderStatus();
            this._render();
            return;
        }
        if (type === 'info_related') {
            this.relatedSymbols = (patch.symbols || []) as string[];
            this.relatedNames = (patch.names || []) as string[];
            this.relatedButton?.classList.toggle('on', this.relatedOnly);
            if (this.relatedOnly) this._render();
            return;
        }
        if (type === 'ai_summary') {
            this.summary = patch;
            const error = String(patch.error || '');
            if (error) {
                this.options.onToast?.('warning', error);
                return;
            }
            const cached = patch.cached === true;
            this.summaryAt = Number(patch.at || Date.now() / 1000);
            this.options.onToast?.('info', cached
                ? '今天的摘要已在缓存（按住 Shift 点可重新生成）'
                : '正在生成摘要，稍等…');
            return;
        }
        if (type === 'info_macro') {
            // ★ v1.3.7-70：逐步推送 / 缓存补丁 → 按 key 合并（别把已有序列清空 ✗）
            const incoming = (patch.items || []) as Array<
                Record<string, unknown>>;
            const merged = new Map<string, Record<string, unknown>>();
            for (const item of this.macro) {
                merged.set(String(item.key || ''), item);
            }
            for (const item of incoming) {
                merged.set(String(item.key || ''), item);
            }
            this.macro = [...merged.values()];
            this.notice = String(patch.error || '');
            this._renderStatus();
            if (this.kind === 'macro') this._render();
            return;
        }
        if (type === 'info_symbol') {
            // 资讯中心的「期货」tab 只认自己的请求（标的资料页有自己的页面 ✓）
            if (String(patch.page || '') === 'symbol-info:app') return;
            this.futuresData = patch;
            this.notice = String(patch.error || '');
            if (this.kind === 'futures') this._render();
            return;
        }
        if (type === 'info_calendar') {
            if (Array.isArray(patch.sources)) {
                this.sourceStatus = patch.sources as Array<
                    Record<string, unknown>>;
                this._renderStatus();
                this._renderFilterBar();
            }
            // 首页也会收到这个补丁（events），带 items 才算资讯中心的 ✓
            if (!Array.isArray(patch.items)) return;
            this.calendar = patch.items as CalendarItem[];
            if (this.kind === 'calendar') {
                this.notice = String(patch.error || '');
                this._renderStatus();
                this._render();
            }
            return;
        }
    }

    // ------------------------------------------------------------ 内部
    private _request(refresh = false): void {
        if (this.kind === 'calendar') {
            const payload: Record<string, unknown> = {
                refresh,
                sources: this._selectedSources('calendar'),
                regions: this.region ? [this.region] : [],
                importance: this.importance ? [this.importance] : [],
                categories: this.category ? [this.category] : [],
            };
            if (this.range === 'custom'
                    && (this.rangeStart || this.rangeEnd)) {
                payload.from = this.rangeStart;
                payload.to = this.rangeEnd;
            } else {
                payload.days = this._rangeDays();
            }
            this.options.onCommand('info_calendar', payload);
            // 双栏右栏：同时拉最近快讯（不再整页抢数据 ✓）
            this.options.onCommand('info_news', {
                kind: 'flash',
                limit: 30,
                refresh: false,
                query: '',
                sources: this._selectedSources('news'),
                since: this._sinceText(),
                only_watchlist: this.relatedOnly,
            });
            return;
        }
        if (this.kind === 'macro') {
            this.options.onCommand('info_macro', { limit: 12, refresh });
            return;
        }
        if (this.kind === 'futures') {
            if (!this.futuresSymbol && this.charts.length) {
                this.futuresSymbol = this.charts[0];
            }
            if (!this.futuresSymbol) return;
            this.options.onCommand('info_symbol', {
                symbol: this.futuresSymbol, page: 'info:app',
            });
            return;
        }
        this.options.onCommand('info_news', {
            kind: this.kind,
            limit: 60,
            refresh,
            query: this.query,
            sources: this.kind === 'flash'
                ? this._selectedSources('news') : [],
            since: this._sinceText(),
            only_watchlist: this.relatedOnly,
        });
    }

    /**
     * 「AI 摘要」：**后端按天缓存**（同一天复用上次会话，不重复烧 token ✓）
     *
     * 按住 Shift 点 = 重新生成（`regenerate: true`）。
     */
    private _summarize(useCache = true): void {
        this.options.onCommand('ai_summary',
                               { regenerate: useCache === false });
    }

    /** `2026-11-10 09:00` → unix 秒（本地时区；解析不了返回 0 ✓） */
    private _epochOf(text: string): number {
        const raw = String(text || '').trim();
        if (!raw) return 0;
        const match = /^(\d{4})-(\d{2})-(\d{2})(?:[ T](\d{2}):(\d{2}))?/
            .exec(raw);
        if (!match) return 0;
        const stamp = new Date(Number(match[1]), Number(match[2]) - 1,
                               Number(match[3]), Number(match[4] || 0),
                               Number(match[5] || 0), 0);
        const seconds = Math.floor(stamp.getTime() / 1000);
        return Number.isFinite(seconds) ? seconds : 0;
    }

    private _syncTimer(): void {
        const want = this.kind === 'flash'
            && this.element.style.display !== 'none';
        if (want && !this.timer) {
            this.timer = window.setInterval(() => this._request(), AUTO_MS);
        } else if (!want && this.timer) {
            window.clearInterval(this.timer);
            this.timer = null;
        }
    }

    private _renderTabs(): void {
        for (const [kind, button] of this.tabs) {
            button.classList.toggle('on', kind === this.kind);
        }
        const newsKind = this.kind === 'flash' || this.kind === 'market'
            || this.kind === 'overseas' || this.kind === 'calendar';
        this.search.style.display = newsKind ? '' : 'none';
        this._renderFilterBar();
    }

    private _renderStatus(): void {
        const installed = this.status.installed !== false;
        if (!installed) {
            this.statusChip.textContent = '未安装 AkShare';
            this.statusChip.classList.add('warn');
            this.statusChip.title = String(this.status.hint
                || 'pip install "minibt[news]"');
            return;
        }
        this.statusChip.classList.remove('warn');
        const cache = (this.status.cache || {}) as Record<string, unknown>;
        const sourceRows = this.sourceStatus.length ? this.sourceStatus
            : ((this.status.sources || []) as Array<
                Record<string, unknown>>);
        const failed = sourceRows.filter((item) => {
            if (!item || item.enabled === false) return false;
            if (!String(item.last_error || '')) return false;
            return Number(item.last_error_at || 0)
                >= Number(item.last_ok || 0);
        });
        this.statusChip.textContent = this.notice
            ? '刷新失败'
            : (failed.length
                ? `数据源 ${failed.length} 异常`
                : `AkShare ${String(this.status.version || '')}`.trim());
        const summaryAt = Number(this.summaryAt || 0);
        const hasSummary = !!String(this.summary.text || '');
        const errorText = failed.map((item) => `${String(item.label
            || item.name || '')}: ${String(item.last_error || '')}`)
            .join('；');
        this.statusChip.title = this.notice || errorText
            || (`缓存：资讯 ${String(cache.news || 0)} 条 · `
                + `日历 ${String(cache.calendar || 0)} 条`
                + (summaryAt
                    ? ` · 今天摘要：${hasSummary ? '已缓存' : '生成中'}`
                        + `（${new Date(summaryAt * 1000)
                            .toLocaleTimeString('zh-CN', {
                                hour12: false })}）`
                    : ''));
    }

    /** 语言切换后重绘动态内容（宏观「最新」/ 日历预期前值 / 空态提示）✓ */
    refreshForLanguage(): void {
        try {
            this._render();
        } catch { /* ignore */ }
        try {
            this._renderSideFlash();
        } catch { /* ignore */ }
    }

    private _render(): void {
        const dual = this.kind === 'calendar';
        this.body.classList.toggle('dual', dual);
        this.side.style.display = dual ? '' : 'none';
        if (this.kind === 'calendar') {
            this._renderCalendar();
        } else if (this.kind === 'macro') {
            this._renderMacro();
        } else if (this.kind === 'futures') {
            this._renderFutures();
        } else {
            this._renderNews();
        }
    }

    /** 宏观：每个指标一张小卡（最新值 + 最近 6 期）✓ */
    private _renderMacro(): void {
        if (!this.macro.length) {
            this.list.innerHTML = this._empty();
            return;
        }
        // ★ 2026-12-26：海外央行 / 宏观扩容后序列到 30+ 条（含地区 · 类别）→
        //   加「地区 / 类别」两条筛选 + 按地区分组，否则一屏 30 张卡片没法看 ✓
        const regionRows = this._macroChoices('region', 'region_label');
        const kindRows = this._macroChoices('kind', 'kind_label');
        const chipsHtml = (title: string, field: 'region' | 'kind',
                           options: Array<{ key: string; label: string }>,
                           current: string): string => {
            if (options.length < 2) return '';
            const all = `<button class="desk-info-chip${
                current ? '' : ' on'}" data-macro-${field}="">`
                + `${p8T(title)}·${p8T('全部')}</button>`;
            const rest = options.map((row) => `<button class="desk-info-chip${
                current === row.key ? ' on' : ''}" data-macro-${field}="${
                esc(row.key)}">${esc(row.label)}</button>`).join('');
            return `<div class="desk-info-chips">${all}${rest}</div>`;
        };
        const head = chipsHtml('地区', 'region', regionRows, this.macroRegion)
            + chipsHtml('类别', 'kind', kindRows, this.macroKind);
        const rows = this.macro.filter((item) => {
            const region = String(item.region || '');
            const kind = String(item.kind || '');
            return (!this.macroRegion || region === this.macroRegion)
                && (!this.macroKind || kind === this.macroKind);
        });
        if (!rows.length) {
            this.list.innerHTML = head + '<div class="desk-info-empty">'
                + p8T('没有符合筛选条件的宏观序列') + '</div>';
            this._bindMacroChips();
            return;
        }
        const groups = new Map<string, Array<Record<string, unknown>>>();
        for (const item of rows) {
            const label = String(item.region_label || item.region || '其它');
            if (!groups.has(label)) groups.set(label, []);
            groups.get(label)!.push(item);
        }
        const cards: string[] = [];
        for (const [label, items] of groups) {
            // ★ 地区名是后端给的中文（`中国` / `加拿大`）→ 走 p8T 出英文 ✓
            cards.push(`<div class="desk-info-day">${esc(p8T(label))}`
                + `<span class="macro-count">${items.length}</span></div>`);
            for (const item of items) cards.push(this._macroCardHtml(item));
        }
        this.list.innerHTML = head + cards.join('');
        this._bindMacroChips();
    }

    /** 宏观序列里出现过的「地区 / 类别」（保持后端给的顺序 ✓） */
    private _macroChoices(field: 'region' | 'kind', labelField: string
    ): Array<{ key: string; label: string }> {
        const out: Array<{ key: string; label: string }> = [];
        const seen = new Set<string>();
        for (const item of this.macro) {
            const key = String(item[field] || '');
            if (!key || seen.has(key)) continue;
            seen.add(key);
            // ★ 标签同样是中文 → 英文界面走词典（`中国`→China、`央行利率`→
            //   Policy rate；GDP / PMI / PPI 不含中文，p8T 原样返回 ✓）
            out.push({ key, label: p8T(String(item[labelField] || key)) });
        }
        return out;
    }

    private _macroCardHtml(item: Record<string, unknown>): string {
        const points = (item.points || []) as Array<[string, number]>;
        const latest = (item.latest || []) as [string, number];
        const spark = points.slice(-6).map((point) => '<span class="mv">'
            + '<i>' + esc(point[0]) + '</i><b>' + point[1] + '</b></span>')
            .join('');
        const kindLabel = p8T(String(item.kind_label || ''));
        return '<div class="desk-info-macro" data-i18n-skip="1">'
            + '<div class="macro-head"><b>' + esc(item.name || item.key)
            + (kindLabel
                ? `<span class="macro-kind">${esc(kindLabel)}</span>` : '')
            + '</b><span class="macro-latest">' + (latest[1] ?? '')
            + ' <em>' + esc(item.unit || '') + '</em></span></div>'
            + '<div class="macro-meta">'
            + p8T('最新：{v1}', { v1: esc(latest[0] || '') })
            + '</div><div class="macro-points">' + spark + '</div></div>';
    }

    /** 点了「地区 / 类别」筛选条 ✓ */
    private _bindMacroChips(): void {
        const nodes = this.list.querySelectorAll<HTMLElement>(
            '[data-macro-region], [data-macro-kind]');
        for (const node of nodes) {
            node.addEventListener('click', () => {
                if (node.dataset.macroRegion !== undefined) {
                    this.macroRegion = String(node.dataset.macroRegion || '');
                }
                if (node.dataset.macroKind !== undefined) {
                    this.macroKind = String(node.dataset.macroKind || '');
                }
                this._renderMacro();
            });
        }
    }

    /** 期货：合约规则 + 库存 + 基差（标的可切换 ✓） */
    private _renderFutures(): void {
        const data = this.futuresData || {};
        const choices = (this.charts.length ? this.charts
            : [this.futuresSymbol]).filter(Boolean);
        const options = choices.map((symbol) => '<option value="'
            + esc(symbol) + '" data-i18n-skip="1"' + (symbol === this.futuresSymbol
                ? ' selected' : '') + '>' + esc(symbol) + '</option>').join('');
        const select = '<div class="desk-info-pick"><span>标的</span>'
            + '<select class="desk-info-select">' + options + '</select>'
            + '<button class="desk-info-btn" data-refresh>刷新</button></div>';
        if (!this.futuresSymbol) {
            this.list.innerHTML = select + '<div class="desk-info-empty">'
                + '先在图表里打开一个合约（期货 / 本地数据都可以）</div>';
            this._bindFuturesControls();
            return;
        }
        if (!data || Object.keys(data).length === 0) {
            this.list.innerHTML = select + this._empty();
            this._bindFuturesControls();
            return;
        }
        const contract = (((data.contract || {}) as Record<string, unknown>)
            .items || []) as Array<Record<string, unknown>>;
        const inv = (data.inventory || {}) as Record<string, unknown>;
        const basis = (data.basis || {}) as Record<string, unknown>;
        const profile = (data.profile || {}) as Record<string, unknown>;
        const rows: string[] = [select];
        const profileRows = (profile.items || []) as Array<
            Record<string, unknown>>;
        if (profileRows.length) {
            rows.push('<div class="desk-info-block"><div class="block-title">'
                + '概览</div>' + profileRows.map((row) => '<div class="kv"><i>'
                    + esc(row.label) + '</i><b data-i18n-skip="1">' + esc(row.value) + '</b></div>')
                    .join('') + '</div>');
        }
        if (contract.length) {
            const row = contract[0];
            rows.push('<div class="desk-info-block"><div class="block-title">'
                + '合约规则</div>'
                + '<div class="kv"><i>品种</i><b data-i18n-skip="1">' + esc(row.variety)
                + '</b></div><div class="kv"><i>交易所</i><b data-i18n-skip="1">'
                + esc(row.exchange) + '</b></div>'
                + '<div class="kv"><i>保证金</i><b data-i18n-skip="1">' + esc(row.margin)
                + '%</b></div><div class="kv"><i>涨跌停</i><b data-i18n-skip="1">'
                + esc(row.limit) + '%</b></div>'
                + '<div class="kv"><i>合约乘数</i><b data-i18n-skip="1">' + esc(row.multiple)
                + '</b></div><div class="kv"><i>最小变动</i><b data-i18n-skip="1">'
                + esc(row.tick) + '</b></div></div>');
        }
        const latest = (inv.latest || null) as Record<string, unknown> | null;
        if (latest) {
            rows.push('<div class="desk-info-block"><div class="block-title">'
                + '库存</div><div class="kv"><i>日期</i><b data-i18n-skip="1">' + esc(latest.date)
                + '</b></div><div class="kv"><i>库存</i><b data-i18n-skip="1">'
                + esc(latest.inventory) + '</b></div>'
                + '<div class="kv"><i>增减</i><b data-i18n-skip="1">' + esc(latest.change)
                + '</b></div></div>');
        }
        if (basis && !basis.empty) {
            rows.push('<div class="desk-info-block"><div class="block-title">'
                + '基差</div><div class="kv"><i>日期</i><b data-i18n-skip="1">' + esc(basis.date)
                + '</b></div><div class="kv"><i>现货</i><b data-i18n-skip="1">'
                + esc(basis.spot_price) + '</b></div>'
                + '<div class="kv"><i>主力</i><b data-i18n-skip="1">'
                + esc(basis.dominant_contract) + ' '
                + esc(basis.dominant_price) + '</b></div>'
                + '<div class="kv"><i>主力基差</i><b data-i18n-skip="1">'
                + esc(basis.dominant_basis) + '</b></div></div>');
        }
        // ★ 相关资讯（后端 `info_symbol.stories`：专属源 + 全市场关键词 ✓）
        const stories = (data.stories || []) as Array<Record<string, unknown>>;
        if (stories.length) {
            rows.push('<div class="desk-info-block"><div class="block-title">'
                + '相关资讯</div><div class="desk-info-news">'
                + stories.slice(0, 12).map((row) => {
                    const url = String(row.url || '');
                    return `<div class="news-row"${url
                        ? ` data-url="${esc(url)}"` : ''}>`
                        + `<div class="title">${esc(row.title || '')}</div>`
                        + `<div class="meta">${esc(row.source || '')} `
                        + `${esc(String(row.time || '').slice(5))}</div></div>`;
                }).join('') + '</div></div>');
        }
        if (rows.length === 1) rows.push(this._empty());
        this.list.innerHTML = rows.join('');
        this._bindFuturesControls();
        for (const node of Array.from(
                this.list.querySelectorAll<HTMLElement>('.desk-info-news .news-row'))) {
            const url = node.dataset.url || '';
            if (!url) continue;
            node.addEventListener('click', () => {
                this.options.onCommand('open_url', { url });
            });
        }
    }

    private _bindFuturesControls(): void {
        const select = this.list.querySelector(
            '.desk-info-select') as HTMLSelectElement | null;
        select?.addEventListener('change', () => {
            this.futuresSymbol = select.value;
            this._request(true);
        });
        const refresh = this.list.querySelector(
            '[data-refresh]') as HTMLButtonElement | null;
        refresh?.addEventListener('click', () => this._request(true));
    }

    /** 资讯右键菜单：打开原文 / 打开图表（找不到标的时禁用并提示 ✓） */
    private _showNewsMenu(item: NewsItem, x: number, y: number): void {
        const symbol = this._symbolOf(item, this.relatedSymbols,
                                      this.relatedNames);
        const menu: MenuItem[] = [
            {
                label: '打开原文',
                disabled: !item.url,
                run: () => this.options.onCommand('open_url',
                                                  { url: item.url }),
            },
            {
                label: symbol ? `打开图表（${symbol}）` : '打开图表（找不到标的）',
                run: () => {
                    if (!symbol) {
                        this.options.onToast?.('warning',
                            '这条资讯没有对应标的（综合 / 宏观类），'
                            + '没法打开图表');
                        return;
                    }
                    const seconds = this._epochOf(item.published || '');
                    this.options.onCommand('news_focus', {
                        symbol, time: seconds,
                        label: String(item.title || '').slice(0, 20),
                    });
                },
            },
            {
                label: '复制标题',
                run: () => {
                    this.options.onCommand('clipboard_set', {
                        text: String(item.title || ''),
                    });
                    this.options.onToast?.('success', '标题已复制');
                },
            },
            {
                label: '让 AI 分析这条',
                run: () => {
                    const text = `请结合行情分析这条资讯的影响：`
                        + `
【${item.source || ''}】`
                        + `${item.title || ''}
${item.summary || ''}`
                        + (item.url ? `
${item.url}` : '');
                    const title = String(item.title || '').slice(0, 40);
                    // ★ 打开 AI 悬浮球 → PI 悬浮窗 → 自动发送这条资讯
                    //   （以前只发 `pi_send`，没有任何窗口打开，像没反应 ✗）
                    if (this.options.onAnalyze) {
                        this.options.onAnalyze(text, title);
                    } else {
                        this.options.onCommand('pi_send', {
                            id: '', text, title,
                        });
                    }
                },
            },
        ];
        showMenu(x, y, menu);
    }

    /**
     * 从资讯里认出**标的代码**（找不到返回 '' ✓）
     *
     * 规则：① 条目自带 `symbol`；② 标题 / 摘要里出现自选·持仓的名称或代码
     * （长词优先，避免「铜」匹配到「铜陵有色」✗）。都没有 → 综合类资讯。
     */
    private _symbolOf(item: NewsItem, symbols: string[],
                      names: string[]): string {
        const own = String((item as { symbol?: string }).symbol || '');
        if (own) return own;
        const text = `${item.title || ''} ${item.summary || ''}`;
        // 名称 → 代码（长度倒序，长词更精确 ✓）
        const pairs = names
            .map((name, index) => ({ name, symbol: symbols[index] || '' }))
            .filter((row) => row.name && row.symbol)
            .sort((a, b) => b.name.length - a.name.length);
        for (const row of pairs) {
            if (text.includes(row.name)) return row.symbol;
        }
        // 代码直接出现（`SHFE.ag2612` / `ag2612`）
        for (const symbol of symbols) {
            if (symbol && text.includes(symbol)) return symbol;
            const tail = symbol.includes('.') ? symbol.split('.', 1)[1] : '';
            if (tail && tail.length >= 4 && text.includes(tail)) return symbol;
        }
        // ★ 文本里直接写期货 / 股票代码也能认（资讯里常带「（600009）」✓）
        const futures = /([A-Z]{2,6}\.[a-zA-Z]{1,3}\d{3,4})/.exec(text);
        if (futures) return futures[1];
        const stock = /(6\d{5}|0\d{5}|3\d{5})/.exec(text);
        if (stock) {
            return (stock[1].startsWith('6') ? 'SSE.' : 'SZSE.') + stock[1];
        }
        return '';
    }

    /** 只看自选/持仓：标题或摘要里出现这些关键词 ✓ */
    private _relatedRows<T extends {
        title?: string; summary?: string; event?: string;
    }>(rows: T[]): T[] {
        if (!this.relatedOnly) return rows;
        const words = [...this.relatedNames, ...this.relatedSymbols]
            .filter(Boolean);
        if (!words.length) return rows;
        return rows.filter((item) => {
            const text = `${item.title || ''} ${item.summary || ''} `
                + `${item.event || ''}`;
            return words.some((word) => word && text.includes(word));
        });
    }

    private _levelOf(importance: number): string {
        if (importance >= 3) return 'high';
        if (importance >= 2) return 'medium';
        return 'low';
    }

    private _regionMatches(region: string): boolean {
        const text = String(region || '').trim();
        if (!text) return false;
        const aliases: Record<string, string[]> = {
            cn: ['中国', '中华人民共和国', '香港', '台湾'],
            us: ['美国'],
            eu: ['欧元区', '欧盟', '欧洲', '德国', '法国', '意大利', '西班牙'],
            jp: ['日本'],
            uk: ['英国'],
        };
        const list = aliases[this.region] || [this.region];
        return list.some((alias) => alias
            && (text.includes(alias) || alias.includes(text)));
    }

    private _filterNewsRows(rows: NewsItem[]): NewsItem[] {
        let out = this._relatedRows(rows);
        const query = this.query.trim().toLowerCase();
        if (query) {
            out = out.filter((item) => {
                const text = `${item.title || ''} ${item.summary || ''}`
                    .toLowerCase();
                return text.includes(query);
            });
        }
        return out;
    }

    private _filterCalendarRows(rows: CalendarItem[]): CalendarItem[] {
        let out = this._relatedRows(rows);
        if (this.region) {
            out = out.filter((item) => this._regionMatches(
                String(item.region || item.country || '')));
        }
        if (this.importance) {
            out = out.filter((item) => {
                const level = String(item.importance_level || '')
                    .toLowerCase() || this._levelOf(
                        Number(item.importance || 0));
                return level === this.importance;
            });
        }
        if (this.category) {
            out = out.filter((item) => {
                const category = String(item.category || 'macro')
                    .toLowerCase();
                return category === this.category;
            });
        }
        const query = this.query.trim().toLowerCase();
        if (query) {
            out = out.filter((item) => {
                const text = `${item.event || ''} ${item.title || ''} `
                    + `${item.region || ''}`;
                return text.toLowerCase().includes(query);
            });
        }
        return out;
    }

    private _newsRowHtml(item: NewsItem, attr = 'data-id'): string {
        const title = esc(item.title || '');
        const summary = esc(item.summary || '');
        const same = summary && summary.startsWith(title.slice(0, 10));
        return `<div class="desk-info-row" ${attr}="${esc(item.id || '')}">
            <div class="row-main">
                <div class="row-title">${title}</div>
                ${same ? '' : `<div class="row-summary">${summary}</div>`}
            </div>
            <div class="row-meta">
                <span class="src">${esc(item.source || '')}</span>
                <span class="time">${esc((item.published || '').slice(5))}</span>
            </div>
        </div>`;
    }

    private _renderNews(): void {
        const rows = this._filterNewsRows(this.news);
        if (!rows.length) {
            this.list.innerHTML = this._empty();
            return;
        }
        this.list.innerHTML = rows.map((item) =>
            this._newsRowHtml(item)).join('');
        this._bindRows();
    }

    private _renderSideFlash(): void {
        const rows = this._filterNewsRows(this.flash);
        const html = rows.length
            ? rows.map((item) => this._newsRowHtml(item,
                'data-flash-id')).join('')
            : '<div class="desk-info-empty">暂无快讯</div>';
        this.side.innerHTML = `<div class="desk-info-side-title">快讯`
            + ` <span>${rows.length}</span></div>`
            + `<div class="desk-info-side-list">${html}</div>`;
        const nodes = Array.from(this.side.querySelectorAll<HTMLElement>(
            '.desk-info-row'));
        for (const node of nodes) {
            const id = node.dataset.flashId || '';
            const item = this.flash.find((row) => row.id === id);
            if (!item) continue;
            node.addEventListener('dblclick', () => {
                if (item.url) {
                    this.options.onCommand('open_url', { url: item.url });
                } else {
                    this.options.onToast?.('info', '这条资讯没有原文链接');
                }
            });
            node.addEventListener('contextmenu', (event) => {
                event.preventDefault();
                this._showNewsMenu(item, event.clientX, event.clientY);
            });
        }
    }

    private _renderCalendar(): void {
        const filtered = this._filterCalendarRows(this.calendar);
        if (!filtered.length) {
            this.list.innerHTML = this.calendar.length
                ? '<div class="desk-info-empty">没有符合筛选条件的日历事件，'
                    + '试试放宽时间 / 地区 / 重要度 / 数据源。</div>'
                : this._empty();
            this._renderSideFlash();
            return;
        }
        const groups = new Map<string, CalendarItem[]>();
        for (const item of filtered) {
            const day = String(item.day || '');
            if (!groups.has(day)) groups.set(day, []);
            groups.get(day)!.push(item);
        }
        const rows: string[] = [];
        for (const [day, items] of groups) {
            rows.push(`<div class="desk-info-day">${esc(day)}</div>`);
            for (const item of items.slice(0, 120)) {
                const level = Number(item.importance || 0);
                const levelKey = String(item.importance_level || '')
                    .toLowerCase() || this._levelOf(level);
                const mark = levelKey === 'high' ? '●'
                    : (levelKey === 'medium' ? '◐' : '○');
                const sourceTitle = [item.source, item.category]
                    .filter(Boolean).join(' · ');
                rows.push(`<div class="desk-info-row cal l${level}"`
                    + ` title="${esc(sourceTitle)}">`
                    + `<span class="cal-time">${esc(item.time || '')}</span>`
                    + `<span class="cal-region">${esc(item.region || '')}</span>`
                    + `<span class="cal-imp ${levelKey}">${mark}</span>`
                    + `<span class="cal-event">${esc(item.event
                        || item.title || '')}</span>`
                    + `<span class="cal-values">${esc(item.actual || '')}`
                    + `${item.forecast ? p8T('（预期 {v1}）',
                        { v1: esc(item.forecast) }) : ''}`
                    + `${item.previous ? p8T('（前值 {v1}）',
                        { v1: esc(item.previous) }) : ''}`
                    + '</span></div>');
            }
        }
        this.list.innerHTML = rows.join('');
        this._renderSideFlash();
    }

    private _empty(): string {
        if (this.status.installed === false) {
            return '<div class="desk-info-empty">还没安装 AkShare：'
                + '<code>pip install "minibt[news]"</code>'
                + '<br>装好后点右上角「刷新」。</div>';
        }
        if (this.notice) {
            return `<div class="desk-info-empty">${
            p8T('刷新失败：{v1}', { v1: esc(this.notice) })}
                <br>${p8T('可以先用已缓存的内容，或稍后再点「刷新」。')}</div>`;
        }
        if (this.kind === 'futures') {
            return '<div class="desk-info-empty">还没有这个标的的资料：'
                + '点「刷新」抓一次（约 1 秒）</div>';
        }
        return '<div class="desk-info-empty">还没有数据：点右上角「刷新」'
            + '（首次抓取约 1 秒）</div>';
    }

    private _bindRows(): void {
        const nodes = Array.from(
            this.list.querySelectorAll<HTMLElement>('.desk-info-row'));
        for (const node of nodes) {
            const id = node.dataset.id || '';
            const item = this.news.find((row) => row.id === id);
            if (!item) continue;
            // ★ v1.3.7-72：**左键不动作**；双击打开原文；右键菜单 ✓
            node.addEventListener('dblclick', () => {
                if (item.url) {
                    this.options.onCommand('open_url', { url: item.url });
                } else {
                    this.options.onToast?.('info', '这条资讯没有原文链接');
                }
            });
            node.addEventListener('contextmenu', (event) => {
                event.preventDefault();
                this._showNewsMenu(item, event.clientX, event.clientY);
            });
            node.addEventListener('contextmenu', (event: MouseEvent) => {
                // 旧的右键菜单已并进 `_showNewsMenu`（打开原文 / 打开图表 ✓）
                event.preventDefault();
                event.stopPropagation();
            });
        }
    }
}
