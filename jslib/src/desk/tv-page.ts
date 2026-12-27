/**
 * 「指标和策略」列表页（仿 TradingView 的 Indicators & Strategies ✓）
 *
 * 只针对 **minibt 自带的 TradingView 指标**（后端 `tv_list` 给的 `tv:` 组）：
 *
 *  - 大标题 + 胶囊标签（热门 / 收藏）+ 分组筛选 + 搜索 + 卡片网格 + 分页；
 *  - 卡片：缩略图（本地没有就**自动截图**）+ 名称 + 简介 + 参数数 + 收藏 ⭐；
 *  - 卡片可 **「＋ 在图表上使用」**（加到当前图表）；
 *  - **点卡片 → 新开一个页签**（指标图表页，多开互不影响 ✓），
 *    不在本页里嵌详情（用户 2026-11-02 要求 ✓）。
 */
import { showMenu, showMenuBelow } from './menu';
import { SymbolSearch } from '../panels/symbol-search';
import { themeMode } from './theme-mode';
import { TV_EN, tvCount, tvT } from './i18n/tv-dict';
import { registerUiEnBundle } from './ui-i18n-client';

registerUiEnBundle(TV_EN);

function esc(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch] || ch));
}

export interface TvPageOptions {
    id: string;
    theme: 'light' | 'dark';
    onCommand: (cmd: string, payload?: Record<string, unknown>) => void;
    onToast?: (level: string, text: string) => void;
    /** 「在图表上使用」→ 让主界面弹出图表列表（在鼠标位置 ✓） */
    onApply?: (key: string, position?: { x: number; y: number }) => void;
    /** 点卡片 → 新开一个指标图表页（多开 ✓） */
    onOpen?: (key: string, name: string, kind?: string) => void;
    /** 当前打开的**本地图表 / 实时图表**（卡片右键「在图表上使用」子菜单 ✓） */
    charts?: () => Array<{ id: string; label: string }>;
    /** 右键「在图表上使用」→ 加到指定图表 ✓ */
    onApplyToChart?: (key: string, targetId: string) => void;
    /**
     * **默认本地数据**（这些指标 / 策略画在哪个数据集上）✓
     * 用户 2026-12-26：像本地图表那样，在分组下拉右边能搜 / 选本地数据 ✓
     */
    dataset?: string;
    /** 选了新的默认本地数据 → app.ts 记住并用于之后打开的指标 / 策略 ✓ */
    onPickDataset?: (name: string) => void;
}

interface TvCard {
    key: string; name: string; group: string; desc: string;
    params: number; overlap: boolean; star: boolean; comments: number;
    card: string;
    /** 用户自己的指标 / 策略（`file:<路径>` ✓） */
    user?: boolean;
    kind?: string;
    rel?: string;
}

interface TvGroup { key: string; label: string; user: boolean; count: number }

interface TvState {
    items: TvCard[]; total: number; page: number; pages: number;
    groups: TvGroup[]; group: string; star: boolean;
}

/** 下拉框里的两个「动作」项（不是分组 ✓） */
const GROUP_ADD = '__add__';
const GROUP_REMOVE = '__remove__';

/** 一页 24 个（最大化 3 行 × 8 ✓ 用户要求 8） */
const PAGE_SIZE = 24;

export class TvPage {
    public readonly element: HTMLDivElement;
    public readonly id: string;
    private readonly options: TvPageOptions;
    private state: TvState = {
        items: [], total: 0, page: 1, pages: 1,
        groups: [{ key: '', label: 'TradingView', user: false, count: 0 }],
        group: '', star: false,
    };
    private query = '';
    /** 默认本地数据名（`🔍 数据集` 按钮上显示 ✓） */
    private datasetName = 'test';
    /** 后端 `local_data` 推来的本地数据集列表 ✓ */
    private localItems: Array<Record<string, unknown>> = [];
    /** 本地数据搜索弹窗（和本地图表同一个组件 ✓） */
    private datasetSearch: SymbolSearch | null = null;
    /** 后端 `local_data.tdx`（通达信周期 / 条数 / 根目录）✓ */
    private localTdx: Record<string, unknown> = {};
    /** 当前搜索的市场：'' = 本地 CSV；`tdx-<period>` = 通达信某周期 ✓ */
    private datasetMarket = '';
    private datasetTdxLoaded = 0;
    private datasetTdxHasMore = false;
    private group = '';
    private starOnly = false;
    private page = 1;
    private scrollTimer = 0;
    private focusTimer = 0;
    /** 光标最后停留的卡片（下次打开定位到它 ✓） */
    private focusedKey = '';
    /** 打开时要定位的卡片 key（`setFocusKey()` 设置，`setList` 消费 ✓） */
    private pendingFocus = '';

    /** 打开时：优先定位到这个卡片（没有则用滚动位置 ✓） */
    setFocusKey(key: string): void {
        this.pendingFocus = String(key || '');
    }

    /** 上一次滚动位置（**按分组**记，切分组回来也能对上 ✓ 用户 2026-11-18） */
    private readonly scrollMemory = new Map<string, number>();

    /** 缩略图缓存：key → data URI ✓ */
    private readonly cards = new Map<string, string>();
    private readonly pendingCards = new Set<string>();
    /** 「回到顶部」按钮（页面能滚动、且滚过筛选行才出现 ✓） */
    private readonly topButton: HTMLButtonElement;

    constructor(options: TvPageOptions) {
        this.options = options;
        this.id = options.id;
        this.datasetName = String(options.dataset || 'test').trim() || 'test';
        this.element = document.createElement('div');
        this.element.className = 'desk-tv';
        this.topButton = document.createElement('button');
        this.topButton.type = 'button';
        this.topButton.className = 'desk-tv-top';
        // ★ 用 **SVG 箭头**（20px、线条更粗）而不是文字 `↑`：
        //   文字字形大小受字体影响、垂直居中也不稳（用户反馈"箭头太小"✗）
        this.topButton.innerHTML = (
            '<svg viewBox="0 0 24 24" width="20" height="20" fill="none"'
            + ' stroke="currentColor" stroke-width="2.6"'
            + ' stroke-linecap="round" stroke-linejoin="round">'
            + '<path d="M12 19V6"/><path d="M6 12l6-6 6 6"/></svg>');
        this.topButton.title = tvT('回到顶部');
        this.topButton.setAttribute('aria-label', tvT('回到顶部'));
        this.topButton.addEventListener('click', () => {
            this.element.scrollTo?.({ top: 0, behavior: 'smooth' });
            this.element.scrollTop = 0;      // 老内核不支持 scrollTo 选项时兜底 ✓
        });
        // ★ 记住「光标停在哪个指标卡上」→ 下次打开定位到它（用户 2026-11-18）
        this.element.addEventListener('mouseover', (event) => {
            const target = event.target as HTMLElement | null;
            const card = target?.closest?.<HTMLElement>('[data-tv-open]');
            const key = card?.dataset?.tvOpen || '';
            if (key) this._noteFocus(key);
        });
        this.element.addEventListener('scroll', () => {
            this._syncTopButton();
            // ★ 记住"上次看到的指标位置"（下次打开同一分组滚回去 ✓）
            window.clearTimeout(this.scrollTimer);
            this.scrollTimer = window.setTimeout(() => {
                this.scrollMemory.set(this._scrollKey(),
                                      Number(this.element.scrollTop) || 0);
            }, 300);
        });
        try {
            window.addEventListener('resize', () => this._syncTopButton());
        } catch {
            /* 测试 stub / 老内核没有 window.addEventListener ✓ */
        }
        this._bind();
        this._render();
    }

    /**
     * 「回到顶部」按钮的显隐 + 位置 ✓
     *
     * * 只有**页面真能滚动**（卡片超过一屏）时才可能出现；
     * * 滚到「全部分组」那一行**以下**才出现（在上面时它在视口外，没意义）；
     * * 固定在页面右下角（`position: fixed`，坐标按页面矩形算）。
     */
    private _syncTopButton(): void {
        const button = this.topButton;
        if (!button.isConnected) {
            this.element.appendChild(button);
        }
        const scrollable = this.element.scrollHeight
            - this.element.clientHeight > 8;
        const filter = this.element.querySelector<HTMLElement>(
            '.desk-tv-filter');
        const rect = this.element.getBoundingClientRect();
        const passedHeader = !filter || filter.getBoundingClientRect().bottom
            < rect.top + 4;
        const show = scrollable && passedHeader && this.element.scrollTop > 0;
        button.classList.toggle('on', show);
        // ★ 位置交给 CSS（`position: fixed; right/bottom: 22px`）：
        //   以前按 `getBoundingClientRect()` 算 left/top —— 设置里调过
        //   **界面缩放**（`ui_zoom ≠ 1`，desk 根节点带 `transform: scale()`）时，
        //   `position: fixed` 的定位基准是**那个被缩放过的根节点**，
        //   视口坐标再被缩放一次 → 圆钮跑到窗口右下角外面被切掉一半 ✗
        //   （用户实测 2026-11-03：按钮没有完全显示）
    }

    // ------------------------------------------------------------ 生命周期
    show(): void {
        this.element.style.display = 'flex';
        // ★ 从文件指标 / 策略卡片切回来 → 把这卡片完整滚进可视区
        if (this.pendingFocus) {
            const key = this.pendingFocus;
            window.setTimeout(() => {
                if (this.pendingFocus !== key) return;
                if (this.revealKey(key)) this.pendingFocus = '';
            }, 30);
        }
    }

    hide(): void { this.element.style.display = 'none'; }

    applyTheme(theme: 'light' | 'dark'): void {
        theme = themeMode(theme) as 'light' | 'dark';
        if (theme === this.options.theme) return;
        this.options.theme = themeMode(theme);
        this.cards.clear();
        this.pendingCards.clear();       // 旧主题的请求作废 ✓
        this._reload();
    }

    setList(patch: Record<string, any>): void {
        this.state = {
            items: (patch.items || []) as TvCard[],
            total: Number(patch.total) || 0,
            page: Number(patch.page) || 1,
            pages: Number(patch.pages) || 1,
            groups: (patch.groups || []) as TvGroup[],
            group: String(patch.group || ''),
            star: !!patch.star,
        };
        this.group = this.state.group;
        this.page = this.state.page;
        this.starOnly = this.state.star;
        this._render();
        // ★ 回到**上次看到的指标位置**（同分组 / 同星标才恢复 ✓）
        const remembered = this.scrollMemory.get(this._scrollKey());
        if (this.pendingFocus && this.revealKey(this.pendingFocus)) {
            this.pendingFocus = '';                 // 定位成功 → 不用滚动位置 ✓
        } else if (remembered) {
            const apply = () => {
                try { this.element.scrollTop = remembered; } catch { /* ignore */ }
            };
            apply();
            window.requestAnimationFrame?.(apply);
            window.setTimeout(apply, 120);
        }
        // 卡片缩略图：缺 data URI 就按需请求（**用户自己的也自动生成** ✓）
        for (const item of this.state.items) this._ensureCard(item.key);
    }

    setSnapshot(patch: Record<string, any>): void {
        const key = String(patch.key || '');
        const url = String(patch.dataUrl || '');
        this.pendingCards.delete(key);
        if (!key || !url) return;
        // ★ 主题对不上的图**不要**（深色截图不能覆盖浅色卡片 ✓）
        const theme = String(patch.theme || '');
        if (theme && theme !== this.options.theme) return;
        this.cards.set(key, url);
        const img = this.element.querySelector<HTMLImageElement>(
            `img[data-tv-card="${CSS.escape(key)}"]`);
        if (img) img.src = url;
        const empty = this.element.querySelector<HTMLElement>(
            `[data-tv-thumb="${CSS.escape(key)}"]`);
        if (empty) {
            const image = document.createElement('img');
            image.className = 'desk-tv-card-img';
            image.dataset.tvCard = key;
            image.alt = key;
            image.src = url;
            empty.replaceWith(image);
        }
    }

    /** 收藏变化 → 刷新列表（保持 ⭐ 同步 ✓） */
    refresh(): void { this._reload(); }

    // ---------------------------------------------------------------- 渲染
    private _render(): void {
        this.element.innerHTML = this._listHtml();
        this.element.appendChild(this.topButton);   // 重新挂上（innerHTML 清过 ✓）
        this.element.querySelectorAll<HTMLImageElement>('img[data-tv-card]')
            .forEach((img) => {
                const url = this.cards.get(img.dataset.tvCard || '');
                if (url) img.src = url;
            });
        this._syncTopButton();
    }

    private _cardHtml(item: TvCard): string {
        const img = this.cards.get(item.key);
        const kind = item.kind === 'strategy' ? tvT('策略') : tvT('指标');
        const cardName = tvT(item.name);
        const userBadge = tvT('我的{v1}', { v1: kind });
        // ★ 用户自己的指标 / 策略也**自动生成缩略图**（和 TradingView 一样 ✓）
        const thumb = (img || item.card)
            ? `<img class="desk-tv-card-img" data-tv-card="${esc(item.key)}"
                   src="${esc(img || '')}" alt="${esc(item.name)}">`
            : `<div class="desk-tv-card-img is-empty${item.user ? ' is-file' : ''}"
                   data-tv-thumb="${esc(item.key)}">
                   ${item.user
        ? `<span class="desk-tv-file-badge">${esc(userBadge)}</span>
                       <span class="desk-tv-file-path">${esc(item.rel || item.name)}</span>
                       <span class="desk-tv-file-note">${esc(tvT('缩略图生成中…'))}</span>`
        : `<span>${esc(tvT('截图生成中…'))}</span>`}
               </div>`;
        // ★ 右上角「指标 / 策略」标记用 **HTML** 画（不再烘焙进 SVG）：
        //   手动截图会把封面换成 PNG（没有这个标记），HTML 标记始终在 ✓
        //   （用户实测 2026-11-03：截图后卡片标记不见了 ✗）
        const tag = item.user ? userBadge : kind;
        const descText = item.desc ? tvT(item.desc) : tvT('（暂无简介）');
        const useTitle = tvT('把「{v1}」加到当前图表', { v1: cardName });
        const starTitle = item.star ? tvT('取消收藏') : tvT('加入收藏');
        return `<article class="desk-tv-card" data-tv-open="${esc(item.key)}"
                    data-tv-name="${esc(cardName)}"
                    data-tv-kind="${esc(item.kind || 'indicator')}">
            ${thumb}
            <span class="desk-tv-card-tag">${esc(tag)}</span>
            <button class="desk-tv-card-use" data-tv-use="${esc(item.key)}"
                title="${esc(useTitle)}">${esc(tvT('＋ 在图表上使用'))}</button>
            <div class="desk-tv-card-body">
                <div class="desk-tv-card-title">${esc(cardName)}</div>
                <div class="desk-tv-card-desc">${esc(descText)}</div>
                <div class="desk-tv-card-foot">
                    <span class="desk-tv-card-author">minibt · ${esc(item.group)}</span>
                    <span class="desk-tv-card-stats">
                        <span title="${esc(tvT('参数个数'))}">⚙ ${item.params}</span>
                        <span class="${item.star ? 'on' : ''}"
                              title="${esc(starTitle)}"
                              data-tv-star="${esc(item.key)}">${item.star ? '★' : '☆'}</span>
                    </span>
                </div>
            </div>
        </article>`;
    }

    private _listHtml(): string {
        const groups = this.state.groups.length ? this.state.groups
            : [{ key: '', label: 'TradingView', user: false, count: 0 }];
        const totalGroups = groups.reduce(
            (sum, group) => sum + Number(group.count || 0), 0) || this.state.total;
        const options = [`<option value="">${esc(tvT('全部分组（{v1}）', {
            v1: totalGroups,
        }))}</option>`]
            .concat(groups.map((group) => {
                const label = group.user ? group.label : tvT(group.label);
                const suffix = (group.user ? '' : ` · ${tvT('默认')}`)
                    + (group.count !== undefined
                        ? tvT('（{v1}）', { v1: group.count }) : '');
                return `<option value="${esc(group.key)}"${
                    group.key === this.group ? ' selected' : ''
                }>${esc(label + suffix)}</option>`;
            }))
            .concat([
                `<option value="${GROUP_ADD}">${esc(tvT('＋ 添加指标和策略'))}</option>`,
                `<option value="${GROUP_REMOVE}">${esc(tvT('－ 删除指标和策略'))}</option>`,
            ]);
        const cards = this.state.items.length
            ? this.state.items.map((item) => this._cardHtml(item)).join('')
            : `<div class="desk-tv-empty">${esc(tvT('没有匹配的指标（换个关键词试试）'))}</div>`;
        return `<div class="desk-tv-head">
            <div class="desk-tv-title-row">
                <h1>${esc(tvT('指标和策略'))}</h1>
                <div class="desk-tv-tabs">
                    <button class="desk-tv-pill${this.starOnly ? '' : ' on'}"
                        data-tv-tab="hot">${esc(tvT('热门'))}</button>
                    <button class="desk-tv-pill${this.starOnly ? ' on' : ''}"
                        data-tv-tab="star">${esc(tvT('收藏'))}</button>
                </div>
            </div>
            <div class="desk-tv-filter">
                <select data-tv-group>${options.join('')}</select>
                <button class="desk-tv-btn desk-tv-dataset" data-tv-dataset
                    title="${esc(tvT('默认本地数据：这些指标 / 策略画在哪个数据集上（点这里搜索 / 更换）'))}">🔍 ${esc(this.datasetName || 'test')}</button>
                <input class="desk-tv-search" data-tv-search
                    placeholder="${esc(tvT('搜索指标（名称 / 分组 / 简介）…'))}"
                    value="${esc(this.query)}">
                <button class="desk-tv-btn" data-tv-refresh
                    title="${esc(tvT('重新拉取列表'))}">${esc(tvT('刷新'))}</button>
                <button class="desk-tv-btn" data-tv-reload
                    title="${esc(tvT('重新计算指标 / 策略并重新生成卡片截图'))}">${esc(tvT('重载图表'))}</button>
                <span class="desk-tv-count">${esc(tvCount(this.state.total))}</span>
            </div>
        </div>
        <div class="desk-tv-grid">${cards}</div>
        ${this._pagerHtml()}`;
    }

    /**
     * 分页条：**页数很多也只占一行** ✓
     *
     * 1 … 4 5 [6] 7 8 … 42
     * 首尾页始终保留，当前页左右各 2 页，中间用省略号；
     * 另有上一页 / 下一页和「第 x / y 页」提示，不会像以前一样把
     * 所有页码铺开、把窗口撑出可视区 ✗（用户 2026-12-11）
     */
    private _pagerHtml(): string {
        const pages = Math.max(1, Number(this.state.pages) || 1);
        if (pages <= 1) return '';
        const current = Math.max(1, Math.min(pages, Number(this.page) || 1));
        const wanted = new Set<number>([1, pages, current,
                                        current - 1, current + 1,
                                        current - 2, current + 2]);
        if (current <= 4) {
            for (let index = 2; index <= Math.min(6, pages); index += 1) {
                wanted.add(index);
            }
        }
        if (current >= pages - 3) {
            for (let index = Math.max(1, pages - 5); index < pages;
                 index += 1) {
                wanted.add(index);
            }
        }
        const numbers = [...wanted].filter((index) => index >= 1
            && index <= pages).sort((left, right) => left - right);
        const parts: string[] = [];
        let previous = 0;
        for (const index of numbers) {
            if (previous && index - previous > 1) {
                parts.push('<span class="desk-tv-page-gap">…</span>');
            }
            parts.push(`<button class="desk-tv-page${index === current
                ? ' on' : ''}" data-tv-page="${index}">${index}</button>`);
            previous = index;
        }
        return `<div class="desk-tv-pager">
            <button class="desk-tv-page desk-tv-page-step"
                data-tv-page-step="-1" ${current <= 1 ? 'disabled' : ''}
                title="${esc(tvT('上一页'))}">‹</button>
            ${parts.join('')}
            <button class="desk-tv-page desk-tv-page-step"
                data-tv-page-step="1" ${current >= pages ? 'disabled' : ''}
                title="${esc(tvT('下一页'))}">›</button>
            <span class="desk-tv-page-count">${esc(tvT('第 {v1} / {v2} 页', {
                v1: current, v2: pages,
            }))}</span>
        </div>`;
    }

    // ---------------------------------------------------------------- 事件
    private _bind(): void {
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement;
            const use = target.closest<HTMLElement>('[data-tv-use]');
            if (use) {
                event.stopPropagation();
                const key = use.dataset.tvUse || '';
                if (key && this.options.onApply) {
                    // ★ 菜单要弹在**鼠标点的位置**（以前跑到左下角 ✗）
                    this.options.onApply(key, {
                        x: event.clientX, y: event.clientY,
                    });
                }
                return;
            }
            const star = target.closest<HTMLElement>('[data-tv-star]');
            if (star) {
                event.stopPropagation();
                const key = star.dataset.tvStar || '';
                this.options.onCommand('tv_star', {
                    id: this.id, key, on: !star.classList.contains('on'),
                });
                return;
            }
            const card = target.closest<HTMLElement>('[data-tv-open]');
            if (card) {
                const key = card.dataset.tvOpen || '';
                const name = card.dataset.tvName || '';
                const kind = card.dataset.tvKind || 'indicator';
                if (key && this.options.onOpen) {
                    this.options.onOpen(key, name, kind);
                }
                return;
            }
            const tab = target.closest<HTMLElement>('[data-tv-tab]');
            if (tab) {
                this.starOnly = tab.dataset.tvTab === 'star';
                this.page = 1;
                this._reload();
                return;
            }
            const step = target.closest<HTMLElement>('[data-tv-page-step]');
            if (step) {
                const pages = Math.max(1, Number(this.state.pages) || 1);
                this.page = Math.max(1, Math.min(pages,
                    (Number(this.page) || 1)
                    + (Number(step.dataset.tvPageStep) || 0)));
                this._reload();
                return;
            }
            const page = target.closest<HTMLElement>('[data-tv-page]');
            if (page) {
                this.page = Number(page.dataset.tvPage) || 1;
                this._reload();
                return;
            }
            if (target.closest('[data-tv-refresh]')) this._reload();
            if (target.closest('[data-tv-reload]')) {
                // ★ 重载：重算当前页卡片的指标 / 策略 + 重新截图 ✓
                this.options.onCommand('tv_reload', {
                    id: this.id, theme: this.options.theme,
                    group: this.group, query: this.query,
                    star: this.starOnly, page: this.page, size: PAGE_SIZE,
                });
                this.options.onToast?.('info', tvT('正在重新计算并生成卡片截图…'));
                return;
            }
        });
        // ★ 卡片右键菜单：「在图表上使用」（二级菜单）+「重载图表」（单张 ✓）
        //   页面其它地方的原生右键菜单一律禁用（需求 3 ✓）
        this.element.addEventListener('contextmenu', (event) => {
            const target = event.target as HTMLElement;
            const card = target.closest<HTMLElement>('[data-tv-open]');
            event.preventDefault();
            if (!card) return;
            const key = card.dataset.tvOpen || '';
            if (!key) return;
            const cardName = card.dataset.tvName || '';
            const cardKind = card.dataset.tvKind || 'indicator';
            const charts = this.options.charts?.() || [];
            const submenu = charts.length
                ? charts.map((chart) => ({
                    label: chart.label,
                    run: () => this.options.onApplyToChart?.(key, chart.id),
                }))
                : [{ label: tvT('（没有打开的本地 / 实时图表）'), disabled: true }];
            showMenu(event.clientX, event.clientY, [
                {
                    // ★ 和左键点卡片一样（已打开就直接跳过去 ✓）
                    label: cardKind === 'strategy' ? tvT('打开策略') : tvT('打开指标'),
                    run: () => this.options.onOpen?.(
                        key, cardName, cardKind),
                },
                { label: tvT('在图表上使用'), submenu, separator: true },
                {
                    label: tvT('重载图表'), separator: true,
                    run: () => this.options.onCommand('tv_card_reload', {
                        id: this.id, key, theme: this.options.theme,
                    }),
                },
            ] as never);
        });

        this.element.addEventListener('click', (event) => {
            const dataset = (event.target as HTMLElement)
                ?.closest?.<HTMLElement>('[data-tv-dataset]');
            if (!dataset) return;
            event.stopPropagation();
            this.openDatasetSearch();
        });
        this.element.addEventListener('change', (event) => {
            const select = (event.target as HTMLElement)
                .closest<HTMLSelectElement>('[data-tv-group]');
            if (!select) return;
            const value = select.value;
            if (value === GROUP_ADD) {
                select.value = this.group;      // 选完恢复（不是真的分组 ✓）
                this.options.onCommand('tv_group_add', { id: this.id });
                return;
            }
            if (value === GROUP_REMOVE) {
                select.value = this.group;
                this._removeGroupMenu(select);
                return;
            }
            this.group = value;
            this.page = 1;
            this._reload();
        });
        this.element.addEventListener('input', (event) => {
            const input = (event.target as HTMLElement)
                .closest<HTMLInputElement>('[data-tv-search]');
            if (!input) return;
            this.query = input.value;
        });
        this.element.addEventListener('keydown', (event) => {
            const input = (event.target as HTMLElement)
                .closest<HTMLInputElement>('[data-tv-search]');
            if (input && event.key === 'Enter') {
                this.page = 1;
                this._reload();
            }
        });
    }

    // -------------------------------------------------- 默认本地数据（🔍 按钮）
    /** app.ts：当前默认本地数据变了 → 按钮文字跟着改 ✓ */
    setDataset(name: string): void {
        const value = String(name || '').trim();
        if (!value || value === this.datasetName) return;
        this.datasetName = value;
        const button = this.element.querySelector<HTMLElement>(
            '.desk-tv-dataset');
        if (button) button.textContent = `🔍 ${value}`;
        else this._render();       // 还没渲染 / 找不到按钮 → 整页重画 ✓
    }

    /** app.ts：后端 `local_data` 推来的数据集列表（含通达信信息）✓ */
    setLocalItems(items: Array<Record<string, unknown>>,
                  tdx: Record<string, unknown> = {}): void {
        this.localItems = Array.isArray(items) ? items : [];
        if (tdx && typeof tdx === 'object') this.localTdx = tdx;
        // ★ 搜索面板已经开着（第一次点开时 `local_list` 还在路上）→ 数据到了
        //   立刻刷新市场 chips + 列表；否则就停在空白页，要关掉重开才正常
        //   （用户 2026-12-26 ✗）
        if (this.datasetSearch?.visible) {
            const periods = ((this.localTdx?.periods || []) as
                Array<Record<string, unknown>>);
            const markets = [{ key: '', label: tvT('本地 CSV') }];
            for (const item of periods) {
                const key = String(item.key || '');
                const count = Number(item.count || 0);
                markets.push({
                    key: `tdx-${key}`,
                    label: `通达信${String(item.label || key)}`
                        + (count ? `（${count}）` : ''),
                });
            }
            this.datasetSearch.setMarkets?.(markets as never,
                this.datasetMarket as never);
            if (!this._datasetTdxMode()) {
                const input = (this.datasetSearch as unknown as {
                    input?: HTMLInputElement }).input;
                this._filterLocalItems(String(input?.value || ''));
            }
        }
    }

    /** 是否在「通达信」分页（chip 以 `tdx-` 开头）✓ */
    private _datasetTdxMode(): boolean {
        return this.datasetMarket.startsWith('tdx-');
    }

    /** 后端 `{type:'local_tdx'}`：通达信分页结果（第一页替换 / 后续追加）✓ */
    setTdxList(payload: Record<string, unknown>): void {
        if (!this._datasetTdxMode() || !this.datasetSearch) return;
        const items = (payload.items || []) as Array<Record<string, unknown>>;
        const offset = Number(payload.offset || 0);
        const rows = items.map((row) => ({
            symbol: String(row.key || row.symbol || ''),
            name: String(row.label || row.code || ''),
            exchange: String(row.market || ''),
            type: 'TDX',
            type_label: '通达信',
            market: String(row.period || ''),
        }));
        if (offset <= 0) this.datasetSearch?.setItems(rows as never);
        else this.datasetSearch?.appendItems?.(rows as never);
        this.datasetTdxLoaded = offset + rows.length;
        this.datasetTdxHasMore = payload.has_more === true;
        const total = Number(payload.total || 0);
        this.datasetSearch?.setHint(
            tvT('通达信：已加载 {v1} / {v2} 个', {
                v1: this.datasetTdxLoaded, v2: total,
            }) + (this.datasetTdxHasMore
                ? tvT('（往下滑动加载更多）') : ''));
    }

    /** 「🔍 本地数据」按钮：和本地图表一样搜 / 选本地数据集 ✓ */
    openDatasetSearch(): void {
        // 先让后端再刷一次列表（刚加的数据文件夹也能看到 ✓）
        this.options.onCommand('local_list', {});
        if (!this.datasetSearch) {
            this.datasetSearch = new SymbolSearch({
                placeholder: tvT('搜索本地数据（CSV 名称）…'),
                remote: true,
                addLabel: tvT('＋ 数据文件夹'),
                theme: this.options.theme,
            });
            this.datasetSearch.onQueryCallback = (text: string) => {
                // 通达信分页 → 后端分页查；本地 CSV → 前端过滤 ✓
                if (!this._datasetTdxMode()) {
                    this._filterLocalItems(text);
                    return;
                }
                this.datasetTdxLoaded = 0;
                this.options.onCommand('local_tdx_list', {
                    text, period: this.datasetMarket.slice(4) || 'day',
                    offset: 0, limit: 50,
                });
            };
            this.datasetSearch.onMoreCallback = () => {
                if (!this._datasetTdxMode() || !this.datasetTdxHasMore) return;
                this.options.onCommand('local_tdx_list', {
                    text: String((this.datasetSearch as unknown as {
                        input?: HTMLInputElement }).input?.value || ''),
                    period: this.datasetMarket.slice(4) || 'day',
                    offset: this.datasetTdxLoaded,
                    limit: 50,
                });
            };
            this.datasetSearch.onMarketCallback = (market: string) => {
                const key = String(market || '');
                this.datasetMarket = key.startsWith('tdx-') ? key : '';
                this.datasetTdxLoaded = 0;
                this.datasetTdxHasMore = false;
                const text = String((this.datasetSearch as unknown as {
                    input?: HTMLInputElement }).input?.value || '');
                if (!this._datasetTdxMode()) {
                    this._filterLocalItems(text);
                    return;
                }
                this.options.onCommand('local_tdx_list', {
                    text, period: this.datasetMarket.slice(4) || 'day',
                    offset: 0, limit: 50,
                });
            };
            this.datasetSearch.onPickCallback = (item) => {
                const name = String(item?.symbol || '').trim();
                if (name) this.options.onPickDataset?.(name);
            };
            this.datasetSearch.onAddCallback = () =>
                this.options.onCommand('local_add_folder', {});
        }
        this.datasetSearch.setTheme(this.options.theme);
        // ★ 市场 chips：本地 CSV + 通达信各周期（和本地图表一致 ✓ 用户 2026-12-26）
        const periods = ((this.localTdx?.periods || []) as
            Array<Record<string, unknown>>);
        const markets = [{ key: '', label: tvT('本地 CSV') }];
        for (const item of periods) {
            const key = String(item.key || '');
            const count = Number(item.count || 0);
            markets.push({
                key: `tdx-${key}`,
                label: `通达信${String(item.label || key)}`
                    + (count ? `（${count}）` : ''),
            });
        }
        this.datasetSearch.setMarkets?.(markets as never, '' as never);
        this.datasetSearch.setMarket?.('');
        this.datasetMarket = '';
        this.datasetTdxLoaded = 0;
        this.datasetTdxHasMore = false;
        this._filterLocalItems('');
        this.datasetSearch.open('');
    }

    /** 本地数据集列表按关键词过滤 → 给 SymbolSearch 的 items ✓ */
    private _filterLocalItems(text: string): void {
        const needle = String(text || '').trim().toLowerCase();
        const rows = this.localItems
            .filter((row) => !needle
                || String(row.name || '').toLowerCase().includes(needle)
                || String(row.source || '').toLowerCase().includes(needle))
            .map((row) => ({
                symbol: String(row.name || ''),
                name: [String(row.source || ''),
                       Number(row.rows) ? `${Number(row.rows)} 根`
                           : String(row.size_text || '')]
                    .filter(Boolean).join(' · '),
                exchange: String(row.source || ''),
                type: 'CSV',
                type_label: 'CSV',
                market: String(row.source || ''),
            }));
        this.datasetSearch?.setItems(rows as never);
        this.datasetSearch?.setHint(tvT('共 {v1} 个本地 CSV · ↑↓ 选择 · Enter 确认 · Esc 关闭',
            { v1: rows.length })
            + (Number((this.localTdx?.total) || 0) > 0
                ? tvT(' · 顶部可切到通达信分页') : ''));
    }

    /** 「删除指标和策略」：弹菜单列出已添加的分组 ✓ */
    private _removeGroupMenu(anchor: HTMLElement): void {
        const users = this.state.groups.filter((group) => group.user);
        if (!users.length) {
            this.options.onToast?.('info', tvT('还没有添加过指标 / 策略分组'));
            return;
        }
        showMenuBelow(anchor, users.map((group) => ({
            label: tvT('{v1}（{v2}）', {
                v1: group.label, v2: group.count,
            }),
            run: () => this.options.onCommand('tv_group_remove', {
                id: this.id, path: group.key,
            }),
        })));
    }

    /** 分组增删的结果：刷新下拉框 + 列表 ✓ */
    setGroups(patch: Record<string, any>): void {
        if (Array.isArray(patch.groups)) {
            this.state.groups = patch.groups as TvGroup[];
        }
        const paths = new Set((patch.groups || [])
            .map((group: TvGroup) => group.key));
        const added = String(patch.path || '');
        if (patch.ok && added && paths.has(added)) {
            // ★ 刚「添加指标和策略」的文件夹 → **立刻切过去**（用户要求 ✓）：
            //   以前只是把分组加进下拉框、列表还停在原来的分组，
            //   用户选完文件夹看不到任何变化 ✗
            this.group = added;
            this.page = 1;
            this.query = '';            // 清掉旧搜索词，否则新分组可能被过滤空
            this.starOnly = false;      // 回到「热门」，不然收藏页可能是空列表
        } else if (this.group && !paths.has(this.group)) {
            this.group = '';
        }
        this._reload();
    }

    /** 语言切换后刷新静态标题 / 重渲染列表 ✓ */
    refreshForLanguage(): void {
        this.topButton.title = tvT('回到顶部');
        this.topButton.setAttribute('aria-label', tvT('回到顶部'));
        this._render();
    }

    /** 光标停留的卡片 key（宿主持久化用 ✓） */
    get focusKey(): string {
        return this.focusedKey;
    }

    /** 光标停留变了（宿主可以记住 ✓） */
    onFocusCallback: ((key: string) => void) | null = null;

    private _noteFocus(key: string): void {
        if (!key || key === this.focusedKey) return;
        this.focusedKey = key;
        window.clearTimeout(this.focusTimer);
        this.focusTimer = window.setTimeout(() => {
            this.onFocusCallback?.(this.focusedKey);
        }, 300);
    }

    /** 定位到某个指标卡（滚到中间 + 高亮闪一下）；找不到 → false ✓ */
    revealKey(key: string): boolean {
        const target = String(key || '');
        if (!target) return false;
        const cards = Array.from(
            this.element.querySelectorAll<HTMLElement>('[data-tv-open]'));
        const card = cards.find((item) => item.dataset.tvOpen === target);
        if (!card) return false;
        try {
            card.scrollIntoView?.({ block: 'center' });
        } catch {
            card.scrollIntoView?.();
        }
        card.classList.add('desk-tv-card-focus');
        window.setTimeout(() => card.classList.remove('desk-tv-card-focus'),
                          1600);
        return true;
    }

    /** 滚动记忆的键：分组 + 星标 + 搜索词 ✓ */
    private _scrollKey(): string {
        return `${this.group}|${this.starOnly ? 'star' : ''}|${this.query}`;
    }

    private _reload(): void {
        this.options.onCommand('tv_list', {
            id: this.id, query: this.query, group: this.group,
            star: this.starOnly, page: this.page, size: PAGE_SIZE,
            theme: this.options.theme,
        });
    }

    /** 缺缩略图 → 让后端现场截图（串行，避免一次性算 20 个 ✓） */
    private _ensureCard(key: string): void {
        if (!key || this.cards.has(key) || this.pendingCards.has(key)) return;
        this.pendingCards.add(key);
        this.options.onCommand('tv_snapshot', {
            id: this.id, key, theme: this.options.theme,
        });
    }
}
