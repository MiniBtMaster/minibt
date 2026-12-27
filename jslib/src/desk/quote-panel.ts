/**
 * QuotePanel — the right-side 「二级报价」 of a chart tab (miniqt `quote_panel.py`).
 *
 *   ┌ SHFE.ag2612        5档 ▾ ┐
 *   │ 卖5 13852.00      19     │
 *   │ …                        │
 *   │ 卖1 13836.00       5     │
 *   │ 买1 13836.00       1     │
 *   │ …                        │
 *   │ 买5 13830.00       19    │
 *   ├──────────────────────────┤
 *   │ 最新 / 涨跌 / 涨跌幅 …    │
 *   ├──────────────────────────┤
 *   │ 时间   价格   手数  方向  │
 *   └──────────────────────────┘
 *
 * P2 = 只读（下单按钮 P4 才启用）。
 */
export interface BookLevel {
    price: number | null;
    volume: number | null;
}

export interface BookInfo {
    last?: number | null;
    chg?: number | null;
    chg_pct?: number | null;
    pre_settlement?: number | null;
    settlement?: number | null;
    open?: number | null;
    high?: number | null;
    low?: number | null;
    volume?: number | null;
    open_interest?: number | null;
    amount?: number | null;
}

export interface BookTick {
    time: string;
    price: number | null;
    volume: number | null;
    direction?: string;
}

import { KeyedList } from './keyed-list';
import { scheduleFrame, setClass, setText } from './schedule-frame';
import { getAppLanguage } from './app-language';
import { registerUiEnBundle } from './ui-i18n-client';
import { QUOTE_PANEL_EN, quotePanelT } from './i18n/quote-panel-dict';

registerUiEnBundle(QUOTE_PANEL_EN);

let QUOTE_PANEL_SEQ = 0;

export interface BookSummary {
    bid_total?: number | null;
    ask_total?: number | null;
    imbalance?: number | null;
    spread?: number | null;
    tick_delta?: number | null;
    bid_levels?: number;
    ask_levels?: number;
}

export interface BookData {
    volume_multiple?: number;
    margin_rate?: number;
    symbol: string;
    levels?: number;
    asks?: BookLevel[];
    bids?: BookLevel[];
    info?: BookInfo;
    ticks?: BookTick[];
    summary?: BookSummary;
    /** 1 = 股票（只有买卖一），5 = 期货 ✓ */
    depth?: number;
    trading?: boolean;
}

const INFO_FIELDS: Array<[keyof BookInfo, string]> = [
    ['last', '最新'], ['chg', '涨跌'], ['chg_pct', '涨跌幅'],
    ['pre_settlement', '昨结'], ['settlement', '结算'],
    ['open', '今开'], ['high', '最高'], ['low', '最低'],
    ['volume', '成交量'], ['open_interest', '持仓量'],
    ['amount', '额'],
];

function compact(value: unknown): string {
    const number = Number(value);
    if (value === null || value === undefined || !Number.isFinite(number)) {
        return '--';
    }
    const abs = Math.abs(number);
    if (getAppLanguage() === 'en') {
        if (abs >= 1e9) return `${(number / 1e9).toFixed(2)}B`;
        if (abs >= 1e6) return `${(number / 1e6).toFixed(2)}M`;
        if (abs >= 1e3) return `${(number / 1e3).toFixed(2)}K`;
        return number.toLocaleString('en-US', { maximumFractionDigits: 0 });
    }
    if (abs >= 1e8) return quotePanelT('{v1}亿', { v1: (number / 1e8).toFixed(2) });
    if (abs >= 1e4) return quotePanelT('{v1}万', { v1: (number / 1e4).toFixed(2) });
    return number.toLocaleString('en-US', { maximumFractionDigits: 0 });
}

function num(value: unknown, digits = 3): string {
    const number = Number(value);
    if (value === null || value === undefined || !Number.isFinite(number)) {
        return '--';
    }
    return number.toLocaleString('en-US', {
        minimumFractionDigits: 0, maximumFractionDigits: digits,
    });
}

function levelTip(price: number, side: 'ask' | 'bid'): string {
    return quotePanelT(
        side === 'ask'
            ? '点一下：把 {v1} 填到下单价格框（卖出价 → 买入）'
            : '点一下：把 {v1} 填到下单价格框（买入价 → 卖出）',
        { v1: price },
    );
}

/** 分笔方向 → 蜡烛图涨/跌色（买 = 上涨色，卖 = 下跌色 ✓） */
function tickClass(direction: unknown): 'buy' | 'sell' | '' {
    const text = String(direction || '').trim().toUpperCase();
    if (!text) return '';
    if (text.includes('买') || text === 'BUY' || text === 'B'
        || text === 'LONG') return 'buy';
    if (text.includes('卖') || text === 'SELL' || text === 'S'
        || text === 'SHORT') return 'sell';
    return '';
}

export interface OrderRequest {
    side: 'buy' | 'sell' | 'close';
    volume: number;
    price: number | null;
}

export class QuotePanel {
    /** 档位点击 →（`ask` 买入 / `bid` 卖出）✓ */
    public onLevelClick: ((side: 'ask' | 'bid', price: number) => void) | null
        = null;

    public readonly element: HTMLDivElement;

    private readonly title: HTMLSpanElement;
    private readonly levels: HTMLDivElement;
    private readonly depthBid: HTMLSpanElement;
    private readonly depthMid: HTMLSpanElement;
    private readonly depthAsk: HTMLSpanElement;
    private readonly info: HTMLDivElement;
    private readonly tickBody: HTMLTableSectionElement;
    private collapsed = false;
    private depth = 5;
    private trading = false;
    private real = false;
    private lastPriceValue: number | null = null;
    /** 价格小数位（`book.decimals`，由合约 price_tick 推 ✓） */
    private decimals = 3;
    /** P0-3：同一帧内多个 book 补丁合并成一次排版 ✓ */
    private readonly frameKey: string;
    private pendingBook: BookData | null = null;
    private levelList: KeyedList<{
        key: string; label: string; level: BookLevel | undefined;
        side: 'ask' | 'bid'; pct: number;
    }> | null = null;
    private infoList: KeyedList<{
        key: string; label: string; value: unknown;
        digits: number; text: string; cls: string;
    }> | null = null;
    private tickRows: HTMLTableRowElement[] = [];

    constructor() {
        this.frameKey = `book-${++QUOTE_PANEL_SEQ}`;
        this.element = document.createElement('div');
        this.element.className = 'desk-book';

        const head = document.createElement('div');
        head.className = 'desk-book-head';
        this.title = document.createElement('span');
        this.title.className = 'desk-book-title';
        this.title.textContent = quotePanelT('二级报价');
        const collapse = document.createElement('button');
        collapse.className = 'desk-book-toggle';
        collapse.textContent = '▾';
        collapse.title = quotePanelT('收起 / 展开 5 档买卖');
        collapse.addEventListener('click', () => {
            this.collapsed = !this.collapsed;
            this.element.classList.toggle('collapsed', this.collapsed);
            collapse.textContent = this.collapsed ? '▸' : '▾';
        });
        head.append(this.title, collapse);

        this.levels = document.createElement('div');
        this.levels.className = 'desk-book-levels';
        const depth = document.createElement('div');
        depth.className = 'desk-book-depth';
        this.depthBid = document.createElement('span');
        this.depthBid.className = 'bid';
        this.depthMid = document.createElement('span');
        this.depthMid.className = 'mid';
        this.depthAsk = document.createElement('span');
        this.depthAsk.className = 'ask';
        depth.append(this.depthBid, this.depthMid, this.depthAsk);

        this.info = document.createElement('div');
        this.info.className = 'desk-book-info';

        const tickWrap = document.createElement('div');
        tickWrap.className = 'desk-book-ticks';
        const table = document.createElement('table');
        const thead = document.createElement('thead');
        thead.innerHTML = `<tr><th>${quotePanelT('时间')}</th><th>${quotePanelT('价格')}</th>`
            + `<th>${quotePanelT('手数')}</th><th>${quotePanelT('方向')}</th></tr>`;
        this.tickBody = document.createElement('tbody');
        table.append(thead, this.tickBody);
        tickWrap.appendChild(table);

        this.element.append(head, this.levels, depth, this.info, tickWrap);
    }

    /** 最新价（预警输入框默认值 ✓） */
    get lastPrice(): number | null {
        return this.lastPriceValue;
    }

    /** 点档位 → 把价格填进**统一交易面板**的价格框（host 负责 ✓） */
    onPricePick: ((price: number) => void) | null = null;

    /** 当前合约（标题用 ✓） */
    setSymbol(symbol: string): void {
        if (!symbol) return;
        this.title.textContent = symbol;
    }

    /** 交易开关 / 是否实盘（统一交易面板据此做二次确认 ✓） */
    setTrading(enabled: boolean, real = false): void {
        this.trading = !!enabled;
        this.real = !!real;
    }

    /** 是否实盘账户（交易面板的确认框用 ✓） */
    get isReal(): boolean {
        return this.real;
    }

    /** 是否能交易（未连接交易接口 → 面板按钮禁用 ✓） */
    get canTrade(): boolean {
        return this.trading;
    }

    setBook(data: BookData): void {
        this.pendingBook = data || { symbol: '' };
        // P0-3：多格 / 多补丁同帧到达时只排版一次 ✓
        scheduleFrame(this.frameKey, () => {
            const book = this.pendingBook;
            this.pendingBook = null;
            if (!book) return;
            this._applyBook(book);
        });
    }

    private _applyBook(data: BookData): void {
        this.depth = Number(data.depth || (data.levels === 1 ? 1 : 5));
        if (data.symbol) this.setSymbol(data.symbol);
        const decimals = Number((data as unknown as { decimals?: number })
            .decimals);
        if (Number.isFinite(decimals) && decimals >= 0) {
            this.decimals = Math.min(6, Math.round(decimals));
        }
        this._renderLevels(data.asks || [], data.bids || []);
        this._renderSummary(data.summary || {});
        this._renderInfo(data.info || {});
        this._renderTicks(data.ticks || []);
        this.setTrading(!!data.trading, !!(data as never as {
            real?: boolean }).real);
        if (data.info?.last !== undefined && data.info?.last !== null) {
            this.lastPriceValue = Number(data.info.last);
        }
    }

    // ------------------------------------------------------------ render
    private _renderLevels(asks: BookLevel[], bids: BookLevel[]): void {
        const depth = this.depth;
        let maxVolume = 0;
        for (let index = 0; index < depth; index += 1) {
            const askVolume = Number(asks[index]?.volume);
            const bidVolume = Number(bids[index]?.volume);
            if (Number.isFinite(askVolume)) maxVolume = Math.max(maxVolume, askVolume);
            if (Number.isFinite(bidVolume)) maxVolume = Math.max(maxVolume, bidVolume);
        }
        const pctOf = (level: BookLevel | undefined): number => {
            const volume = Number(level?.volume);
            if (!Number.isFinite(volume) || volume <= 0 || maxVolume <= 0) return 0;
            return Math.min(100, Math.max(0, (volume / maxVolume) * 100));
        };
        const items: Array<{
            key: string; label: string; level: BookLevel | undefined;
            side: 'ask' | 'bid'; pct: number;
        }> = [];
        // 卖 N … 卖1（价格自上而下递减）
        for (let index = depth - 1; index >= 0; index -= 1) {
            const level = asks[index];
            if (!level && depth > 1) continue;
            items.push({
                key: `ask${index + 1}`,
                label: quotePanelT('卖{v1}', { v1: index + 1 }),
                level, side: 'ask', pct: pctOf(level),
            });
        }
        for (let index = 0; index < depth; index += 1) {
            const level = bids[index];
            if (!level && depth > 1) continue;
            items.push({
                key: `bid${index + 1}`,
                label: quotePanelT('买{v1}', { v1: index + 1 }),
                level, side: 'bid', pct: pctOf(level),
            });
        }
        if (!this.levelList) {
            this.levelList = new KeyedList(this.levels, {
                key: (item) => item.key,
                create: (item) => this._levelRow(
                    item.label, item.level, item.side, item.pct),
                update: (node, item) => this._updateLevelRow(
                    node as HTMLDivElement, item.label, item.level, item.side,
                    item.pct),
            });
        }
        this.levelList.sync(items);
    }

    private _renderSummary(summary: BookSummary): void {
        const bid = Number(summary.bid_total);
        const ask = Number(summary.ask_total);
        const imbalance = Number(summary.imbalance);
        const spread = Number(summary.spread);
        const tickDelta = Number(summary.tick_delta);
        setText(this.depthBid, quotePanelT('买 {v1}', {
            v1: Number.isFinite(bid) ? compact(bid) : '--',
        }));
        setText(this.depthAsk, quotePanelT('卖 {v1}', {
            v1: Number.isFinite(ask) ? compact(ask) : '--',
        }));
        const parts: string[] = [];
        if (Number.isFinite(imbalance)) {
            parts.push(quotePanelT('失衡 {v1}{v2}%', {
                v1: imbalance >= 0 ? '+' : '',
                v2: (imbalance * 100).toFixed(1),
            }));
        }
        if (Number.isFinite(spread) && spread > 0) {
            parts.push(quotePanelT('点差 {v1}', { v1: num(spread, this.decimals) }));
        }
        if (Number.isFinite(tickDelta)) {
            parts.push(`Δ ${tickDelta >= 0 ? '+' : ''}${compact(tickDelta)}`);
        }
        setText(this.depthMid, parts.join(' · ') || '--');
        setClass(this.depthMid, 'up', Number.isFinite(imbalance) && imbalance > 0);
        setClass(this.depthMid, 'down', Number.isFinite(imbalance) && imbalance < 0);
    }

    private _updateLevelRow(row: HTMLDivElement, label: string,
                            level: BookLevel | undefined,
                            side: 'ask' | 'bid', pct = 0): void {
        row.className = `desk-book-level ${side}`;
        const key = row.children[0] as HTMLElement | undefined;
        const priceNode = row.children[1] as HTMLElement | undefined;
        const volumeNode = row.children[2] as HTMLElement | undefined;
        setText(key, label);
        setText(priceNode, num(level?.price, this.decimals));
        setText(volumeNode, num(level?.volume, 0));
        row.style.setProperty('--depth', String(Math.round(pct * 10) / 10));
        const price = Number(level?.price);
        if (Number.isFinite(price) && price > 0) {
            row.dataset.price = String(price);
            row.style.cursor = 'pointer';
            row.title = levelTip(price, side);
        } else {
            row.dataset.price = '';
            row.style.cursor = '';
            row.title = '';
        }
    }

    private _levelRow(label: string, level: BookLevel | undefined,
                      side: 'ask' | 'bid', pct = 0): HTMLDivElement {
        const row = document.createElement('div');
        row.className = `desk-book-level ${side}`;
        row.style.setProperty('--depth', String(Math.round(pct * 10) / 10));
        // 骨架只建一次；后续 tick 只改 `.p` / `.v` 的 textContent ✓
        row.innerHTML = `<span class="k">${label}</span>`
            + `<b class="p">${num(level?.price, this.decimals)}</b>`
            + `<span class="v">${num(level?.volume, 0)}</span>`;
        const price = Number(level?.price);
        if (Number.isFinite(price) && price > 0) {
            row.dataset.price = String(price);
            row.style.cursor = 'pointer';
            row.title = levelTip(price, side);
        }
        row.addEventListener('click', () => {
            const price = Number(row.dataset.price);
            if (!Number.isFinite(price) || price <= 0) return;
            // ★ 点 10 档 → 价格填进**统一交易面板**（用户要求 ✓）
            this.onPricePick?.(price);
            this.onLevelClick?.(side, price);
        });
        return row;
    }

    private _infoCellHtml(label: string, value: unknown, digits: number,
                          text: string, cls: string): string {
        return `<span class="desk-muted">${label}</span>`
            + `<b class="${cls}" title="${num(value, digits)}">`
            + `${text}</b>`;
    }

    private _renderInfo(info: BookInfo): void {
        const items: Array<{
            key: string; label: string; value: unknown;
            digits: number; text: string; cls: string;
        }> = [];
        for (const [key, label] of INFO_FIELDS) {
            const value = info[key];
            if (value === null || value === undefined) continue;
            const digits = key === 'chg_pct' ? 2 : 3;
            const text = key === 'amount' ? compact(value)
                : (key === 'volume' || key === 'open_interest'
                    ? compact(value) : num(value, digits));
            const cls = (key === 'chg' || key === 'chg_pct')
                ? (Number(value) > 0 ? 'up' : (Number(value) < 0 ? 'down' : ''))
                : '';
            items.push({ key, label: quotePanelT(label), value, digits, text, cls });
        }
        if (!this.infoList) {
            this.infoList = new KeyedList(this.info, {
                key: (item) => item.key,
                create: (item) => {
                    const cell = document.createElement('div');
                    cell.className = 'desk-book-info-cell';
                    cell.innerHTML = this._infoCellHtml(
                        item.label, item.value, item.digits,
                        item.text, item.cls);
                    return cell;
                },
                update: (node, item) => {
                    const labelNode = node.children[0] as HTMLElement;
                    const valueNode = node.children[1] as HTMLElement;
                    setText(labelNode, item.label);
                    setText(valueNode, item.text);
                    setClass(valueNode, 'up', item.cls === 'up');
                    setClass(valueNode, 'down', item.cls === 'down');
                    const title = num(item.value, item.digits);
                    if (valueNode.title !== title) valueNode.title = title;
                },
            });
        }
        this.infoList.sync(items);
    }

    private _renderTicks(ticks: BookTick[]): void {
        const list = ticks.slice(0, 14);
        while (this.tickRows.length > list.length) {
            const row = this.tickRows.pop();
            row?.remove();
        }
        while (this.tickRows.length < list.length) {
            const row = document.createElement('tr');
            for (let col = 0; col < 4; col += 1) {
                row.appendChild(document.createElement('td'));
            }
            this.tickBody.appendChild(row);
            this.tickRows.push(row);
        }
        list.forEach((tick, index) => {
            const row = this.tickRows[index];
            if (!row) return;
            const cls = tickClass(tick.direction);
            row.className = cls;                  // 整行跟蜡烛涨/跌色 ✓
            const cells = row.children;
            setText(cells[0] as HTMLElement, tick.time || '');
            setText(cells[1] as HTMLElement, num(tick.price, this.decimals));
            setText(cells[2] as HTMLElement, num(tick.volume, 0));
            setText(cells[3] as HTMLElement, quotePanelT(tick.direction || ''));
        });
    }
}
