/**
 * 扩展功能页：交易工作台 / 策略研究 / 数据平台 / 运维。
 *
 * 这些页面只负责「收集参数 + 显示后端补丁」，不直接下单 / 跑回测：
 * 所有动作都通过 `onCommand(cmd, payload)` 回到 Python。
 */
import type { DeskTheme } from './theme';
import { p7T } from './i18n/phase7-i18n';

export function esc(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch] as string));
}

export function num(value: unknown, digits = 2): string {
    if (value === null || value === undefined || value === '') return '—';
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return '—';
    return parsed.toLocaleString(undefined, {
        minimumFractionDigits: 0, maximumFractionDigits: digits,
    });
}

function stabilityScore(summary: Record<string, any>, direction = 1): number | null {
    const mean = Number(summary?.mean);
    if (!Number.isFinite(mean)) return null;
    const std = Number(summary?.std) || 0;
    const rate = Number(summary?.positive_rate) || 0;
    const dir = direction === -1 ? -1 : 1;
    const score = 50 + mean * 100 * dir - std * 80 + (rate - 0.5) * 40;
    return Math.max(0, Math.min(100, score));
}

function when(value: unknown): string {
    const parsed = Number(value);
    if (!Number.isFinite(parsed) || parsed <= 0) return '—';
    const date = new Date(parsed * 1000);
    return date.toLocaleString(undefined, { hour12: false });
}

export function table(headers: string[], rows: string[][], empty = '暂无数据'): string {
    if (!rows.length) return `<div class="desk-suite-empty">${esc(empty)}</div>`;
    return `<table class="desk-suite-table"><thead><tr>${
        headers.map((item) => `<th>${esc(item)}</th>`).join('')
    }</tr></thead><tbody>${rows.map((row) => `<tr>${
        row.map((cell) => `<td>${cell}</td>`).join('')
    }</tr>`).join('')}</tbody></table>`;
}

const STATUS_TEXT: Record<string, string> = {
    PENDING: '已提交', ALIVE: '挂单中', PARTIAL: '部分成交',
    FINISHED: '已成交', CANCELLED: '已撤单', REJECTED: '已拒绝',
    ARMED: '条件待触发', TRIGGERED: '已触发',
};

function stateBadge(status: unknown): string {
    const key = String(status || '').toUpperCase();
    const cls = key === 'REJECTED' ? 'bad' : (
        key === 'FINISHED' ? 'good' : (
            key === 'CANCELLED' ? 'muted' : 'live'));
    return `<span class="desk-suite-state ${cls}">${
        esc(STATUS_TEXT[key] || key || '—')}</span>`;
}

export function shell(kind: string, theme: DeskTheme, title: string,
               subtitle: string, body: string): HTMLDivElement {
    const element = document.createElement('div');
    element.className = `desk-suite-page desk-suite-${kind} theme-${theme}`;
    element.innerHTML = `
        <div class="desk-suite-head">
            <div><h2>${esc(title)}</h2><p class="desk-muted">${esc(subtitle)}</p></div>
            <div class="desk-suite-actions" data-suite-actions></div>
        </div>
        ${body}`;
    return element;
}

export interface PageOptions {
    theme: DeskTheme;
    onCommand: (cmd: string, payload?: unknown) => void;
    /** 轻提示（可选；运维页新建任务校验用 ✓ v1.3.7-79） */
    onToast?: (kind: string, text: string) => void;
    /** 打开声明式模块管理（运维页入口）✓ */
    onOpenModuleManager?: () => void;
}

// ================================================================ 交易工作台
export class WorkbenchPage {
    public readonly element: HTMLDivElement;
    private readonly options: PageOptions;
    private theme: DeskTheme;

    constructor(options: PageOptions) {
        this.options = options;
        this.theme = options.theme;
        this.element = shell('workbench', this.theme, '交易工作台',
            '订单票 / 条件单 / 风控 / 对账 / 审计。所有下单仍然走 desk 的同一个交易执行器。',
            this.skeleton());
        this.element.addEventListener('click', (event) => {
            this.onClick(event);
        });
        this.element.addEventListener('change', (event) => {
            const target = event.target as HTMLElement;
            if (target.closest('[data-wb="orderType"]')) this.syncType();
        });
    }

    show(): void { this.element.style.display = 'block'; }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-suite-page desk-suite-workbench theme-${theme}`;
    }

    private skeleton(): string {
        return `
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>订单票</h3>
                <div class="desk-suite-form">
                    <label>合约<input data-wb="symbol" placeholder="SHFE.ag2612"></label>
                    <label>方向<select data-wb="side">
                        <option value="buy">买入 / 开多</option>
                        <option value="sell">卖出 / 开空</option>
                        <option value="close">平仓</option>
                    </select></label>
                    <label>类型<select data-wb="orderType">
                        <option value="market">市价</option>
                        <option value="limit">限价</option>
                        <option value="stop">止损（触发市价）</option>
                        <option value="conditional">条件单</option>
                    </select></label>
                    <label>价格<input data-wb="price" type="number" step="0.01" placeholder="限价 / 触发后限价"></label>
                    <label>触发价<input data-wb="trigger" type="number" step="0.01" placeholder="止损 / 条件单"></label>
                    <label>条件<select data-wb="condition">
                        <option value=">=">价格 ≥ 触发</option>
                        <option value="<=">价格 ≤ 触发</option>
                        <option value="cross_up">上穿</option>
                        <option value="cross_down">下穿</option>
                    </select></label>
                    <label>数量<input data-wb="volume" type="number" min="1" value="1"></label>
                    <label>TIF<select data-wb="tif">
                        <option value="GFD">GFD（当日有效）</option>
                        <option value="IOC">IOC（立即成交否则撤）</option>
                        <option value="FOK">FOK（全部成交否则撤）</option>
                    </select></label>
                    <label class="wide">备注<input data-wb="note" placeholder="可选"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-wb-submit>下单</button>
                    <button class="desk-tool" data-wb-reconcile>对账</button>
                    <button class="desk-tool" data-wb-export-orders>导出委托</button>
                    <button class="desk-tool" data-wb-export-audit>导出审计</button>
                    <button class="desk-tool danger" data-wb-cancel-all>全撤</button>
                </div>
                <div class="desk-suite-hint" id="wb-note"></div>
            </section>
            <section class="desk-suite-card">
                <h3>风控</h3>
                <div class="desk-suite-form">
                    <label class="inline"><input type="checkbox" data-wb="riskEnabled"> 启用风控</label>
                    <label>单笔最多（手/股）<input data-wb="maxVolume" type="number" min="0"></label>
                    <label>单笔最大金额<input data-wb="maxNotional" type="number" min="0"></label>
                    <label>单日最多委托<input data-wb="maxOrders" type="number" min="0"></label>
                    <label>单日最大亏损<input data-wb="maxLoss" type="number" min="0"></label>
                    <label>净持仓上限<input data-wb="maxPosition" type="number" min="0"></label>
                    <label class="inline"><input type="checkbox" data-wb="allowShort" checked> 允许开空</label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-wb-save-limits>保存风控</button>
                </div>
                <div class="desk-suite-kv" id="wb-stats"></div>
            </section>
        </div>
        <section class="desk-suite-card">
            <h3>委托流水 <span class="desk-muted" id="wb-count"></span></h3>
            <div id="wb-orders"></div>
        </section>
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>条件单</h3>
                <div id="wb-conditional"></div>
            </section>
            <section class="desk-suite-card">
                <h3>对账</h3>
                <div id="wb-reconcile"></div>
            </section>
        </div>
        <section class="desk-suite-card">
            <h3>审计日志</h3>
            <div id="wb-audit"></div>
        </section>`;
    }

    private input(name: string): HTMLInputElement | HTMLSelectElement | null {
        return this.element.querySelector(
            `[data-wb="${name}"]`) as HTMLInputElement | HTMLSelectElement | null;
    }

    private value(name: string): string {
        return String(this.input(name)?.value ?? '').trim();
    }

    private checked(name: string): boolean {
        return !!(this.input(name) as HTMLInputElement | null)?.checked;
    }

    private syncType(): void {
        const type = this.value('orderType');
        const price = this.input('price');
        const trigger = this.input('trigger');
        if (price) price.disabled = type === 'market';
        if (trigger) trigger.disabled = !(type === 'stop' || type === 'conditional');
    }

    private onClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        const click = (selector: string) => !!target.closest(selector);
        if (click('[data-wb-reconcile]')) {
            this.options.onCommand('workbench_reconcile', {});
            return;
        }
        if (click('[data-wb-export-orders]')) {
            this.options.onCommand('workbench_export', { table: 'orders' });
            return;
        }
        if (click('[data-wb-export-audit]')) {
            this.options.onCommand('workbench_export', { table: 'audit' });
            return;
        }
        if (click('[data-wb-cancel-all]')) {
            if (!window.confirm(p7T('确定撤销全部未成交委托？'))) return;
            this.options.onCommand('workbench_cancel',
                { all: true, symbol: this.value('symbol') });
            return;
        }
        if (click('[data-wb-save-limits]')) {
            this.options.onCommand('workbench_limits', {
                enabled: this.checked('riskEnabled'),
                max_volume: Number(this.value('maxVolume') || 0),
                max_notional: Number(this.value('maxNotional') || 0),
                max_orders_per_day: Number(this.value('maxOrders') || 0),
                max_daily_loss: Number(this.value('maxLoss') || 0),
                max_position: Number(this.value('maxPosition') || 0),
                allow_short: this.checked('allowShort'),
            });
            return;
        }
        if (click('[data-wb-submit]')) {
            const type = this.value('orderType');
            const payload: Record<string, unknown> = {
                symbol: this.value('symbol'), side: this.value('side'),
                volume: Number(this.value('volume') || 1),
                order_type: type, tif: this.value('tif'),
                note: this.value('note'),
            };
            if (type !== 'market') payload.price = Number(this.value('price') || 0) || null;
            if (type === 'stop' || type === 'conditional') {
                payload.trigger_price = Number(this.value('trigger') || 0) || null;
                payload.condition = this.value('condition');
            }
            if (!String(payload.symbol || '')) {
                window.alert(p7T('请先填合约'));
                return;
            }
            this.options.onCommand('workbench_submit', payload);
            return;
        }
        const cancel = target.closest<HTMLElement>('[data-wb-cancel]');
        if (cancel) {
            this.options.onCommand('workbench_cancel', {
                order_id: cancel.dataset.orderId || '',
                symbol: cancel.dataset.symbol || '',
                id: Number(cancel.dataset.localId || 0),
            });
            return;
        }
        const modify = target.closest<HTMLElement>('[data-wb-modify]');
        if (modify) {
            const price = window.prompt(p7T('新的限价'), modify.dataset.price || '');
            if (!price) return;
            this.options.onCommand('workbench_modify', {
                order_id: modify.dataset.orderId || '',
                symbol: modify.dataset.symbol || '',
                id: Number(modify.dataset.localId || 0),
                side: modify.dataset.side || 'buy',
                volume: Number(modify.dataset.volume || 1),
                price: Number(price),
            });
            return;
        }
        const cond = target.closest<HTMLElement>('[data-wb-cond-cancel]');
        if (cond) {
            this.options.onCommand('workbench_conditional_cancel',
                { id: cond.dataset.id || '' });
        }
    }

    apply(patch: Record<string, any>): void {
        if (patch.type !== 'workbench') return;
        const stats = patch.stats || {};
        const account = String(patch.account || '—');
        const statsBox = this.element.querySelector('#wb-stats');
        if (statsBox) {
            statsBox.innerHTML = `
                <span>账户 <b>${esc(account)}</b></span>
                <span>委托 <b>${esc(stats.orders ?? 0)}</b></span>
                <span>未完成 <b>${esc(stats.open ?? 0)}</b></span>
                <span>失败 <b>${esc(stats.failed ?? 0)}</b></span>
                <span>当日盈亏 <b>${num(stats.daily_pnl, 2)}</b></span>
                <span>交易 <b>${patch.enabled ? '已启用' : '未启用'}</b>${
                    patch.real ? ' · <b class="warn">实盘</b>' : ''}</span>`;
        }
        const limits = patch.limits || {};
        const setValue = (name: string, value: unknown) => {
            const input = this.input(name);
            if (input) input.value = value === null || value === undefined
                ? '' : String(value);
        };
        const enabled = this.input('riskEnabled') as HTMLInputElement | null;
        if (enabled) enabled.checked = !!limits.enabled;
        const allowShort = this.input('allowShort') as HTMLInputElement | null;
        if (allowShort) allowShort.checked = limits.allow_short !== false;
        setValue('maxVolume', limits.max_volume ?? '');
        setValue('maxNotional', limits.max_notional ?? '');
        setValue('maxOrders', limits.max_orders_per_day ?? '');
        setValue('maxLoss', limits.max_daily_loss ?? '');
        setValue('maxPosition', limits.max_position ?? '');
        this.syncType();

        const orders = (patch.orders || []) as Array<Record<string, any>>;
        const orderRows = orders.map((row) => {
            const open = ['PENDING', 'ALIVE', 'PARTIAL'].includes(
                String(row.status || ''));
            const actions = open ? `
                <button class="desk-suite-link" data-wb-cancel data-order-id="${esc(row.order_id || '')}" data-symbol="${esc(row.symbol || '')}" data-local-id="${esc(row.id || '')}">撤</button>
                <button class="desk-suite-link" data-wb-modify data-order-id="${esc(row.order_id || '')}" data-symbol="${esc(row.symbol || '')}" data-side="${esc(row.side || 'buy')}" data-volume="${esc(row.volume || 1)}" data-local-id="${esc(row.id || '')}" data-price="${esc(row.price || '')}">改</button>`
                : '';
            return [
                `<span class="desk-muted">${when(row.ts)}</span>`,
                esc(row.symbol || ''), esc(row.side || ''),
                esc(row.volume ?? ''), row.price ? num(row.price, 4) : '市价',
                esc(row.order_type || ''), stateBadge(row.status),
                `<span class="desk-suite-cell">${esc(row.text || '')}</span>`,
                actions,
            ];
        });
        const ordersBox = this.element.querySelector('#wb-orders');
        if (ordersBox) {
            ordersBox.innerHTML = table(
                ['时间', '合约', '方向', '数量', '价格', '类型', '状态', '说明', '操作'],
                orderRows, '还没有委托');
        }
        const count = this.element.querySelector('#wb-count');
        if (count) count.textContent = orders.length ? `（${orders.length}）` : '';

        const conditional = (patch.conditional || []) as Array<Record<string, any>>;
        const condBox = this.element.querySelector('#wb-conditional');
        if (condBox) {
            condBox.innerHTML = table(['合约', '方向', '数量', '条件', '触发价', '状态', ''],
                conditional.map((row) => [
                    esc(row.symbol || ''), esc(row.side || ''),
                    esc(row.volume ?? ''), esc(row.condition || ''),
                    num(row.trigger_price, 4), stateBadge(row.status || 'ARMED'),
                    `<button class="desk-suite-link" data-wb-cond-cancel data-id="${esc(row.id || '')}">撤销</button>`,
                ]), '没有条件单');
        }

        const recon = patch.reconcile || {};
        const reconBox = this.element.querySelector('#wb-reconcile');
        if (reconBox) {
            const missing = (recon.missing || []) as Array<Record<string, any>>;
            const extra = (recon.extra || []) as Array<Record<string, any>>;
            reconBox.innerHTML = recon.at ? `
                <div class="desk-suite-kv">
                    <span>本地未完成 <b>${esc(recon.local_open ?? 0)}</b></span>
                    <span>券商未成交 <b>${esc(recon.broker_open ?? 0)}</b></span>
                    <span>差异 <b>${missing.length + extra.length}</b></span>
                </div>
                ${table(['差异', '合约', '委托号'], [
                    ...missing.map((row) => ['本地有 / 券商无',
                        esc(row.symbol || ''), esc(row.order_id || '')]),
                    ...extra.map((row) => ['券商有 / 本地无',
                        esc(row.symbol || ''), esc(row.order_id || '')]),
                ], '本地与券商一致')}
                ${(recon.errors || []).length
                    ? `<div class="desk-suite-hint warn">${esc((recon.errors || []).join('；'))}</div>` : ''}`
                : '<div class="desk-suite-empty">还没有对账。点「对账」比较本地流水与券商未成交委托。</div>';
        }

        const audit = (patch.audit || []) as Array<Record<string, any>>;
        const auditBox = this.element.querySelector('#wb-audit');
        if (auditBox) {
            auditBox.innerHTML = table(['时间', '类型', '合约', '方向', '数量', '价格', '状态', '说明'],
                audit.map((row) => [
                    `<span class="desk-muted">${when(row.ts)}</span>`,
                    esc(row.kind || ''), esc(row.symbol || ''),
                    esc(row.side || ''), esc(row.volume ?? ''),
                    row.price === null || row.price === undefined ? '' : num(row.price, 4),
                    stateBadge(row.status || ''), esc(row.text || ''),
                ]), '还没有审计记录');
        }
    }
}

// ================================================================ 研究平台
export class ResearchPage {
    public readonly element: HTMLDivElement;
    private readonly options: PageOptions;
    private theme: DeskTheme;
    private data: Record<string, any> = {};
    private selected = 0;

    constructor(options: PageOptions) {
        this.options = options;
        this.theme = options.theme;
        this.element = shell('research', this.theme, '策略研究平台',
            'Walk-forward / 批量回测 / 参数网格；结果自动写进实验库，可导出 Markdown + CSV。',
            this.skeleton());
        this.element.addEventListener('click', (event) => {
            this.onClick(event);
        });
        this.element.addEventListener('change', (event) => {
            const target = event.target as HTMLElement;
            if (target.closest('[data-rs="heatMetric"]')) this.renderHeatmap();
        });
    }

    show(): void { this.element.style.display = 'block'; }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-suite-page desk-suite-research theme-${theme}`;
    }

    private skeleton(): string {
        return `
        <section class="desk-suite-card">
            <h3>新实验</h3>
            <div class="desk-suite-form">
                <label>模式<select data-rs="mode">
                    <option value="walk_forward">Walk-forward（滚动训练/测试）</option>
                    <option value="batch">批量回测（多数据文件）</option>
                    <option value="grid">参数网格</option>
                </select></label>
                <label>策略文件<input data-rs="file" placeholder="C:/.../my_strategy.py"></label>
                <label class="wide">数据文件（LocalDatas 名 / CSV 路径）
                    <input data-rs="data" list="rs-data-names"
                           placeholder="留空 = 按策略里的 LocalDatas 自动识别；如 test / l2609_60">
                    <datalist id="rs-data-names"></datalist>
                </label>
                <label>训练根数<input data-rs="train" type="number" value="240"></label>
                <label>测试根数<input data-rs="test" type="number" value="60"></label>
                <label>步长<input data-rs="step" type="number" value="60"></label>
                <label>实验名<input data-rs="name" placeholder="可选"></label>
                <label>指标 1<select data-rs="metric0"></select></label>
                <label>指标 2<select data-rs="metric1"><option value="">（不使用）</option></select></label>
                <label>指标 3<select data-rs="metric2"><option value="">（不使用）</option></select></label>
                <label class="wide">参数（JSON）<textarea data-rs="params" rows="3" placeholder='{"length":[10,20],"std":[1,2]}'></textarea></label>
            </div>
            <div class="desk-suite-buttons">
                <button class="desk-tool primary" data-rs-run>开始</button>
                <button class="desk-tool" data-rs-cancel>取消</button>
                <button class="desk-tool" data-rs-refresh>刷新实验库</button>
            </div>
            <div class="desk-suite-hint" id="rs-status"></div>
        </section>
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>稳定性摘要</h3>
                <div id="rs-summary"></div>
            </section>
            <section class="desk-suite-card">
                <h3>Pareto 前沿</h3>
                <div id="rs-pareto"></div>
            </section>
        </div>
        <section class="desk-suite-card">
            <h3>参数热力图
                <select data-rs="heatMetric" class="desk-suite-inline-select"></select>
                <span class="desk-muted" id="rs-heat-title"></span></h3>
            <div id="rs-heatmap"></div>
        </section>
        <section class="desk-suite-card">
            <h3>窗口 / Trial</h3>
            <div id="rs-windows"></div>
        </section>
        <section class="desk-suite-card">
            <h3>实验库</h3>
            <div id="rs-experiments"></div>
        </section>`;
    }

    private input(name: string): HTMLInputElement | HTMLSelectElement
        | HTMLTextAreaElement | null {
        return this.element.querySelector(
            `[data-rs="${name}"]`) as HTMLInputElement | HTMLSelectElement
            | HTMLTextAreaElement | null;
    }

    private value(name: string): string {
        return String(this.input(name)?.value ?? '').trim();
    }

    private onClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        if (target.closest('[data-rs-run]')) {
            let params: Record<string, unknown> = {};
            const raw = this.value('params');
            if (raw) {
                try {
                    params = JSON.parse(raw);
                } catch {
                    window.alert(p7T('参数不是合法 JSON'));
                    return;
                }
            }
            const metrics = ['metric0', 'metric1', 'metric2']
                .map((name) => this.value(name))
                .filter((name, index, all) => !!name && all.indexOf(name) === index)
                .slice(0, 3);
            this.options.onCommand('research_start', {
                mode: this.value('mode'), file: this.value('file'),
                data: this.value('data'), train: Number(this.value('train') || 240),
                test: Number(this.value('test') || 60),
                step: Number(this.value('step') || 0),
                metrics, metric: metrics[0] || 'profit_ratio',
                name: this.value('name'), params,
            });
            return;
        }
        if (target.closest('[data-rs-cancel]')) {
            this.options.onCommand('research_cancel', {});
            return;
        }
        if (target.closest('[data-rs-refresh]')) {
            this.options.onCommand('research', {});
            return;
        }
        const report = target.closest<HTMLElement>('[data-rs-report]');
        if (report) {
            this.options.onCommand('research_report', {
                experiment: Number(report.dataset.rsReport || 0),
            });
            return;
        }
        const drop = target.closest<HTMLElement>('[data-rs-delete]');
        if (drop) {
            if (!window.confirm(p7T('删除这个实验（含 trials）？'))) return;
            this.options.onCommand('research_delete', {
                experiment: Number(drop.dataset.rsDelete || 0),
            });
            return;
        }
        const row = target.closest<HTMLElement>('[data-rs-select]');
        if (row) {
            this.selected = Number(row.dataset.rsSelect || 0);
            this.renderExperiments();
        }
    }

    apply(patch: Record<string, any>): void {
        if (patch.type === 'research_state' || patch.type === 'research') {
            const status = String(patch.status || this.data.status || 'idle');
            const statusBox = this.element.querySelector('#rs-status');
            if (statusBox) {
                const error = String(patch.error || this.data.error || '');
                statusBox.innerHTML = status === 'running'
                    ? `运行中… ${esc(this.data.progress_text || '')}`
                    : (error ? `<span class="warn">${esc(error)}</span>`
                        : `状态：${esc(status)}`);
            }
            if (patch.result) this.data.result = patch.result;
            if (patch.experiments) this.data.experiments = patch.experiments;
            if (patch.metrics) this.data.metricOptions = patch.metrics;
            if (patch.metric_directions) {
                this.data.metricDirections = patch.metric_directions;
            }
            if (patch.data_names) this.data.dataNames = patch.data_names;
            if (patch.status) this.data.status = patch.status;
            if (patch.error !== undefined) this.data.error = patch.error;
            this.fillSelectors();
            this.renderAll();
            return;
        }
        if (patch.type === 'research_progress') {
            this.data.progress_text = `${patch.current}/${patch.total} ${patch.text || ''}`;
            const statusBox = this.element.querySelector('#rs-status');
            if (statusBox) {
                statusBox.textContent = `运行中… ${this.data.progress_text}`;
            }
            return;
        }
        if (patch.type === 'research_error') {
            this.data.error = patch.message;
            const statusBox = this.element.querySelector('#rs-status');
            if (statusBox) {
                statusBox.innerHTML = `<span class="warn">${esc(patch.message)}</span>`;
            }
            return;
        }
        if (patch.type === 'research_result') {
            this.data.result = patch;
            this.data.status = 'ready';
            this.fillSelectors();
            this.renderAll();
        }
    }

    private fillSelectors(): void {
        const options = (this.data.metricOptions || []) as string[];
        if (options.length) {
            const previous = ['metric0', 'metric1', 'metric2'].map(
                (name) => this.value(name));
            ['metric0', 'metric1', 'metric2'].forEach((name, index) => {
                const select = this.input(name) as HTMLSelectElement | null;
                if (!select) return;
                const blank = index === 0 ? '' : '<option value="">（不使用）</option>';
                const chosen = previous[index] || (index === 0 ? 'profit_ratio' : '');
                select.innerHTML = blank + options.map((item) =>
                    `<option value="${esc(item)}">${esc(item)}</option>`).join('');
                select.value = options.includes(chosen) ? chosen
                    : (index === 0 ? (options.includes('profit_ratio')
                        ? 'profit_ratio' : options[0]) : '');
            });
        }
        const names = (this.data.dataNames || []) as string[];
        const list = this.element.querySelector('#rs-data-names');
        if (list) {
            list.innerHTML = names.map((name) =>
                `<option value="${esc(name)}"></option>`).join('');
        }
        const result = this.data.result || {};
        const heatOptions = (result.metrics || options) as string[];
        const heatSelect = this.input('heatMetric') as HTMLSelectElement | null;
        if (heatSelect && heatOptions.length) {
            const chosen = heatSelect.value || result.metric || heatOptions[0];
            heatSelect.innerHTML = heatOptions.map((item) =>
                `<option value="${esc(item)}">${esc(item)}</option>`).join('');
            heatSelect.value = heatOptions.includes(chosen) ? chosen : heatOptions[0];
        }
    }

    private renderHeatmap(): void {
        const result = this.data.result || {};
        const select = this.input('heatMetric') as HTMLSelectElement | null;
        const metric = select?.value || result.metric || 'profit_ratio';
        const heat = ((result.heatmaps || {}) as Record<string, any>)[metric]
            || result.heatmap || {};
        const title = this.element.querySelector('#rs-heat-title');
        if (title) {
            title.textContent = heat.x ? `${heat.x} × ${heat.y}` : '';
        }
        const heatBox = this.element.querySelector('#rs-heatmap');
        if (!heatBox) return;
        const xs = (heat.x_values || []) as string[];
        const ys = (heat.y_values || []) as string[];
        const grid = (heat.grid || []) as Array<Array<number | null>>;
        heatBox.innerHTML = xs.length && ys.length ? `
            <table class="desk-suite-table heatmap">
                <thead><tr><th>${esc(heat.y || '')} | ${esc(heat.x || '')}</th>${
                    xs.map((x) => `<th>${esc(x)}</th>`).join('')}</tr></thead>
                <tbody>${ys.map((y, yi) => `<tr><th>${esc(y)}</th>${
                    xs.map((_x, xi) => {
                        const value = grid[yi]?.[xi];
                        if (value === null || value === undefined) {
                            return '<td class="muted">—</td>';
                        }
                        const ratio = Math.max(-1, Math.min(1, value * 5));
                        const color = ratio >= 0
                            ? `rgba(38,166,154,${0.15 + ratio * 0.55})`
                            : `rgba(239,83,80,${0.15 + (-ratio) * 0.55})`;
                        return `<td style="background:${color}">${num(value, 4)}</td>`;
                    }).join('')}</tr>`).join('')}</tbody>
            </table>` : '<div class="desk-suite-empty">参数网格 / Walk-forward 结果会显示在这里。</div>';
    }

    private renderAll(): void {
        const result = this.data.result || {};
        const summaries = (result.summaries || (
            result.summary ? { [result.metric || 'profit_ratio']: result.summary } : {}
        )) as Record<string, Record<string, any>>;
        const directions = (this.data.metricDirections || {}) as Record<string, number>;
        const summaryBox = this.element.querySelector('#rs-summary');
        if (summaryBox) {
            const rows = Object.keys(summaries).map((name) => {
                const item = summaries[name] || {};
                const dir = directions[name] === -1 ? '越小越好' : '越大越好';
                return [
                    esc(name), `<span class="desk-muted">${dir}</span>`,
                    esc(item.count ?? 0), num(item.mean, 4), num(item.std, 4),
                    `${num((item.positive_rate || 0) * 100, 1)}%`,
                    num(item.worst, 4), num(item.best, 4),
                    num(stabilityScore(item, directions[name]), 1),
                ];
            });
            summaryBox.innerHTML = rows.length ? `
                <div class="desk-suite-kv">
                    <span>总稳定性 <b>${num(result.score, 1)}</b></span>
                    <span>指标 <b>${esc((result.metrics || []).join(' / '))}</b></span>
                </div>
                ${table(['指标', '方向', '样本', '均值', '标准差', '胜率', '最差', '最好', '稳定性'],
                    rows, '还没有结果')}`
                : '<div class="desk-suite-empty">跑一次 walk-forward / 网格就会出现。</div>';
        }
        const paretoBox = this.element.querySelector('#rs-pareto');
        if (paretoBox) {
            const rows = (result.pareto || []) as Array<Record<string, any>>;
            paretoBox.innerHTML = table(['#', '参数 / 窗口', '目标'],
                rows.map((row, index) => [
                    String(index + 1),
                    esc(JSON.stringify(row.params || row.name || row.window || {})),
                    esc(JSON.stringify(row._objectives || row.metrics || {})),
                ]), '没有可比较的结果');
        }
        this.renderHeatmap();
        const windows = (result.windows || result.grid_rows
            || result.batch_rows || []) as Array<Record<string, any>>;
        const winBox = this.element.querySelector('#rs-windows');
        if (winBox) {
            winBox.innerHTML = table(['#', '训练 / 数据', '测试 / 参数', '指标'],
                windows.map((row, index) => [
                    String(index + 1), esc(row.train || row.name || ''),
                    esc(row.test || JSON.stringify(row.params || {})),
                    esc(JSON.stringify(row.metrics || {})),
                ]), '还没有窗口结果');
        }
        this.renderExperiments();
    }

    private renderExperiments(): void {
        const experiments = (this.data.experiments || []) as Array<Record<string, any>>;
        const box = this.element.querySelector('#rs-experiments');
        if (!box) return;
        box.innerHTML = table(['ID', '名称', '模式', '分数', '创建', '操作'],
            experiments.map((row) => {
                const id = Number(row.id || 0);
                return [
                    `<button class="desk-suite-link" data-rs-select="${id}">#${id}</button>`,
                    esc(row.name || ''), esc(row.mode || ''),
                    num(row.score, 1), `<span class="desk-muted">${when(row.created)}</span>`,
                    `<button class="desk-suite-link" data-rs-report="${id}">报告</button>
                     <button class="desk-suite-link" data-rs-delete="${id}">删除</button>`,
                ];
            }), '实验库还是空的');
        if (this.selected) {
            const hit = experiments.find((row) => Number(row.id) === this.selected);
            if (hit && hit.windows) {
                const winBox = this.element.querySelector('#rs-windows');
                if (winBox) {
                    winBox.innerHTML = table(['#', '训练 / 数据', '测试 / 参数', '指标'],
                        (hit.windows as Array<Record<string, any>>).map((row, index) => [
                            String(index + 1), esc(row.train || row.name || ''),
                            esc(row.test || JSON.stringify(row.params || {})),
                            esc(JSON.stringify(row.metrics || {})),
                        ]), '这个实验没有窗口明细');
                }
            }
        }
    }
}

// ================================================================ 数据管理
// B1：统一数据管理页 —— Library / Sources / Get data ✓
export interface DataPageOptions extends PageOptions {
    initialTab?: string;
}

export class DataPage {
    public readonly element: HTMLDivElement;
    private readonly options: DataPageOptions;
    private theme: DeskTheme;
    private activeTab: 'library' | 'sources' | 'get' = 'library';
    private snapshot: Record<string, any> = {};
    private selected = '';
    private quality: Record<string, any> = {};
    private coverage: Record<string, any> = {};
    private governance: Record<string, any> = {};
    private estimate: Record<string, any> = {};
    private busy = false;
    private progress: Record<string, any> = {};
    private lastJob: Record<string, any> = {};
    private market: Record<string, any> = {};
    private marketFilled = false;
    private resolveResult: Record<string, any> = {};
    private instruments: Record<string, any> = {};
    private instrumentResult: Record<string, any> = {};
    private sidecars: Array<Record<string, any>> = [];
    private sidecarProviders: Array<Record<string, any>> = [];
    private sidecarResult: Record<string, any> | null = null;
    private sidecarErrors: Array<Record<string, any>> = [];

    constructor(options: DataPageOptions) {
        this.options = options;
        this.theme = options.theme;
        const initial = String(options.initialTab || '');
        if (initial === 'sources' || initial === 'get') this.activeTab = initial;
        this.element = shell('data', this.theme, '数据管理',
            '统一数据管理：Library 行情库 / Sources 数据源与治理 / Get data 取数估算与后台任务状态。',
            this.skeleton());
        this.element.addEventListener('click', (event) => {
            this.onClick(event);
        });
        this.element.addEventListener('change', (event) => {
            this.onChange(event);
        });
        this.syncTab();
    }

    show(): void {
        this.element.style.display = 'block';
        this.syncTab();
        if (this.activeTab === 'sources') {
            this.options.onCommand('datahub_sidecar', { action: 'status' });
        }
    }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-suite-page desk-suite-data theme-${theme}`;
    }

    /** 外部路由直接打开某个分区（library / sources / get）✓ */
    setTab(tab: string): void {
        this.activeTab = (tab === 'sources' || tab === 'get') ? tab : 'library';
        this.syncTab();
    }

    private syncTab(): void {
        this.element.querySelectorAll<HTMLElement>('[data-dh-tab]')
            .forEach((button) => {
                button.classList.toggle('on',
                    button.dataset.dhTab === this.activeTab);
            });
        this.element.querySelectorAll<HTMLElement>('[data-dh-panel]')
            .forEach((panel) => {
                panel.style.display = panel.dataset.dhPanel === this.activeTab
                    ? '' : 'none';
            });
    }

    private skeleton(): string {
        return `
        <div class="desk-suite-tabs">
            <button class="desk-suite-tab on" data-dh-tab="library">Library</button>
            <button class="desk-suite-tab" data-dh-tab="sources">Sources</button>
            <button class="desk-suite-tab" data-dh-tab="get">Get data</button>
        </div>
        <div class="desk-suite-panel" data-dh-panel="library">
            <section class="desk-suite-card">
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-dh-refresh>扫描数据目录</button>
                    <input data-dh="folder" class="desk-suite-input" placeholder="额外目录（可选）">
                    <span class="desk-muted" id="dh-engine"></span>
                </div>
                <div id="dh-summary"></div>
                <div id="dh-items"></div>
            </section>
            <div class="desk-suite-grid">
                <section class="desk-suite-card">
                    <h3>数据集详情 / 质检 / 覆盖</h3>
                    <div id="dh-detail"><div class="desk-suite-empty">在 Library 里点一个数据集查看详情</div></div>
                    <div class="desk-suite-form">
                        <label>数据 name<input data-dh="name" placeholder="从上面选一个 name"></label>
                        <label>周期 rule<input data-dh="rule" value="5min"></label>
                        <label>Tick 秒数<input data-dh="seconds" type="number" value="60"></label>
                    </div>
                    <div class="desk-suite-buttons">
                        <button class="desk-tool" data-dh-quality>数据质检</button>
                        <button class="desk-tool" data-dh-coverage>覆盖 / 缺口</button>
                        <button class="desk-tool" data-dh-resample>重采样</button>
                        <button class="desk-tool" data-dh-ticks>Tick → K 线</button>
                        <button class="desk-tool" data-dh-export>导出 Parquet</button>
                    </div>
                    <div id="dh-quality"></div>
                    <div id="dh-coverage"></div>
                    <div id="dh-result"></div>
                </section>
                <section class="desk-suite-card">
                    <h3>主力换月 / 复权</h3>
                    <div class="desk-suite-form">
                        <label class="wide">合约 names<input data-dh="names" placeholder="rb2610, rb2701（按时间拼接）"></label>
                        <label>复权<select data-dh="mode">
                            <option value="ratio">比例</option>
                            <option value="difference">价差</option>
                            <option value="none">不复权</option>
                        </select></label>
                    </div>
                    <div class="desk-suite-buttons">
                        <button class="desk-tool primary" data-dh-roll>拼接连续合约</button>
                    </div>
                    <div id="dh-roll-result"></div>
                </section>
            </div>
            <section class="desk-suite-card">
                <h3>只读 SQL（DuckDB）</h3>
                <textarea data-dh="sql" rows="4" class="desk-suite-sql">SELECT * FROM ag2612_60 LIMIT 20</textarea>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-dh-query>执行 SELECT</button>
                    <span class="desk-muted">只允许 SELECT / WITH；直接查文件名（非字母数字换成 _）</span>
                </div>
                <div id="dh-query"></div>
            </section>
        </div>
        <div class="desk-suite-panel" data-dh-panel="sources" style="display:none">
            <section class="desk-suite-card">
                <h3>市场 / 交易日历</h3>
                <div class="desk-suite-form">
                    <label>市场<select data-dh="market-market">
                        <option value="cn">cn · A 股</option>
                        <option value="cn_futures">cn_futures · 中国期货</option>
                        <option value="hk">hk · 港股</option>
                        <option value="us">us · 美股</option>
                        <option value="jp">jp · 日股</option>
                        <option value="uk">uk · 英股</option>
                        <option value="crypto">crypto · 加密货币</option>
                    </select></label>
                    <label>时区 timezone<input data-dh="market-timezone" placeholder="Asia/Shanghai"></label>
                    <label>日切小时 day_start_hour<input data-dh="market-cut" type="number" min="0" max="23" placeholder="0"></label>
                    <label class="wide">节假日 holidays（逗号或换行分隔）<input data-dh="market-holidays" placeholder="2024-01-01, 2024-02-10"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-dh-market-save>保存市场配置</button>
                </div>
                <div class="desk-suite-hint">日切用于夜盘归属（如期货 20:00）；周末 / 节假日参与缺口与交易日历判断。</div>
                <div id="dh-market"></div>
            </section>
            <section class="desk-suite-card">
                <h3>品种主数据 / 别名映射</h3>
                <div id="dh-instruments-summary"></div>
                <div id="dh-instruments"></div>
                <div class="desk-suite-form">
                    <label>ID（可留空自动生成）<input data-dh="inst-id" placeholder="DCE.l2609"></label>
                    <label>名称<input data-dh="inst-name" placeholder="塑料2609"></label>
                    <label>市场<select data-dh="inst-market">
                        <option value="futures">futures</option>
                        <option value="stocks">stocks</option>
                        <option value="crypto">crypto</option>
                    </select></label>
                    <label>交易所<input data-dh="inst-exchange" placeholder="DCE"></label>
                    <label>代码<input data-dh="inst-code" placeholder="l2609"></label>
                    <label>真实合约<input data-dh="inst-real" placeholder="DCE.l2609"></label>
                    <label>别名 aliases<input data-dh="inst-aliases" placeholder="l2609, 塑料"></label>
                    <label>本地 CSV local_names<input data-dh="inst-local" placeholder="l2609_60, l2609_300"></label>
                    <label>状态<select data-dh="inst-status">
                        <option value="active">active</option>
                        <option value="renamed">renamed</option>
                        <option value="delisted">delisted</option>
                    </select></label>
                    <label>改名目标<input data-dh="inst-renamed-to" placeholder="新品种 id（可选）"></label>
                    <label class="wide">备注<input data-dh="inst-note"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-dh-inst-save>保存品种</button>
                </div>
                <div class="desk-suite-form">
                    <label>绑定本地 CSV<input data-dh="inst-link-local" placeholder="my_l60"></label>
                    <label>到品种（id / 合约 / 别名；留空自动建）<input data-dh="inst-link-target" placeholder="DCE.l2609"></label>
                    <label class="inline"><input type="checkbox" data-dh-inst-replace> 允许改绑（replace）</label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-dh-inst-link>绑定本地数据</button>
                </div>
                <div class="desk-suite-form">
                    <label>旧品种<input data-dh="inst-rename-old" placeholder="旧 id / 旧代码"></label>
                    <label>新品种<input data-dh="inst-rename-new" placeholder="新 id / 新代码"></label>
                    <label>生效日期<input data-dh="inst-rename-date" placeholder="2026-01-01"></label>
                </div>
                <div class="desk-suite-form">
                    <label class="wide">解析查询（id / 合约 / 别名 / 本地名）<input data-dh="inst-query" placeholder="l2609"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-dh-inst-rename>登记改名</button>
                    <button class="desk-tool" data-dh-inst-resolve>解析品种</button>
                    <button class="desk-tool" data-dh-inst-refresh>刷新品种主数据</button>
                </div>
                <div class="desk-suite-hint">同一品种的本地 CSV / 真实合约 / 别名 / 旧代码挂在同一 id；一个本地 CSV 只能绑定一个品种；复权因子元数据随记录保存。</div>
                <div id="dh-instruments-result"></div>
            </section>
            <section class="desk-suite-card">
                <h3>派生数据 Sidecar</h3>
                <div class="desk-suite-hint">派生字段（持仓量 / 资金费率 / 标记价 / 指数价）可放在主 CSV 旁的 <code>&lt;name&gt;.&lt;field&gt;.csv</code>；默认只读本地，不联网。外部 provider 需显式允许网络，付费源还需确认。</div>
                <div class="desk-suite-form">
                    <label>数据集 name<input data-dh="sidecar-name" placeholder="从 Library 选择或填 name"></label>
                    <label>字段<select data-dh="sidecar-field">
                        <option value="open_interest">open_interest（持仓量）</option>
                        <option value="funding_rate">funding_rate（资金费率）</option>
                        <option value="mark_price">mark_price（标记价）</option>
                        <option value="index_price">index_price（指数价）</option>
                    </select></label>
                    <label class="wide">导入源 CSV<input data-dh="sidecar-source" placeholder="C:/.../oi.csv（含时间列 + 字段列）"></label>
                    <label>外部 provider<select data-dh="sidecar-provider"></select></label>
                    <label>provider symbol<input data-dh="sidecar-symbol" placeholder="默认用数据集 name"></label>
                    <label>开始日期<input data-dh="sidecar-start" placeholder="2026-01-01"></label>
                    <label>结束日期<input data-dh="sidecar-end" placeholder="2026-12-31"></label>
                    <label class="inline"><input type="checkbox" data-dh-sidecar-network> 允许网络（allow_network）</label>
                    <label class="inline"><input type="checkbox" data-dh-sidecar-paid> 已确认付费（confirm_paid）</label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-dh-sidecar-refresh>刷新 sidecar 状态</button>
                    <button class="desk-tool primary" data-dh-sidecar-import>导入 CSV → sidecar</button>
                    <button class="desk-tool" data-dh-sidecar-generate>外部 provider 生成</button>
                </div>
                <div id="dh-sidecar-result"></div>
                <div id="dh-sidecars"></div>
            </section>
            <section class="desk-suite-card">
                <h3>数据治理状态</h3>
                <div id="dh-sources-summary"></div>
            </section>
            <div class="desk-suite-grid">
                <section class="desk-suite-card">
                    <h3>数据源（Sources）</h3>
                    <div id="dh-sources"></div>
                </section>
                <section class="desk-suite-card">
                    <h3>数据集来源登记</h3>
                    <div id="dh-series"></div>
                </section>
            </div>
        </div>
        <div class="desk-suite-panel" data-dh-panel="get" style="display:none">
            <section class="desk-suite-card">
                <h3>取数策略</h3>
                <div class="desk-suite-form">
                    <label class="inline"><input type="checkbox" data-dh-auto-update> 自动补齐（autoUpdate）</label>
                </div>
                <div class="desk-suite-hint">自动补齐默认关闭；付费源需显式确认；估算只做 dry-run，不发起网络请求。</div>
                <div id="dh-policy"></div>
            </section>
            <section class="desk-suite-card">
                <h3>本地解析 / 缺口补齐（Fill gaps）</h3>
                <div class="desk-suite-form">
                    <label>数据集 name<input data-dh="resolve-name" placeholder="从 Library 选择或直接填 name"></label>
                    <label>周期 period（秒）<input data-dh="resolve-period" type="number" min="1" value="60"></label>
                    <label>长度 length<input data-dh="resolve-length" type="number" min="1" max="20000" value="10000"></label>
                    <label>来源 source（可选）<input data-dh="resolve-source" list="dh-source-list" placeholder="默认取行情源通道"></label>
                    <label class="inline"><input type="checkbox" data-dh-resolve-fill> 补齐缺口（fill_gaps）</label>
                    <label class="inline"><input type="checkbox" data-dh-resolve-persist> 写回本地（persist）</label>
                    <label class="inline"><input type="checkbox" data-dh-resolve-confirm> 已确认付费（confirm_paid）</label>
                    <label class="inline"><input type="checkbox" data-dh-resolve-mix> 允许混合来源（allow_mix）</label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-dh-resolve>本地解析 / 补齐</button>
                </div>
                <div class="desk-suite-hint">默认只读本地并提示缺口，不联网；勾选「补齐缺口」才会按周期 / 长度经 guarded_fetch 获取并合并。</div>
                <div id="dh-resolve-result"></div>
            </section>
            <div class="desk-suite-grid">
                <section class="desk-suite-card">
                    <h3>取数估算（dry-run）</h3>
                    <div class="desk-suite-form">
                        <label>数据源 source<input data-dh="plan-source" list="dh-source-list" placeholder="local / tushare / ..."></label>
                        <label>类型 kind<select data-dh="plan-kind">
                            <option value="bars">bars</option>
                            <option value="ticks">ticks</option>
                            <option value="quotes">quotes</option>
                            <option value="events">events</option>
                        </select></label>
                        <label>行数 rows<input data-dh="plan-rows" type="number" min="0" value="1000"></label>
                        <label>开始 start<input data-dh="plan-start" placeholder="2026-01-01"></label>
                        <label>结束 end<input data-dh="plan-end" placeholder="2026-01-31"></label>
                        <label>周期 period（秒）<input data-dh="plan-period" type="number" min="1" placeholder="60"></label>
                        <label class="inline"><input type="checkbox" data-dh-plan-confirm> 已确认付费（confirm_paid）</label>
                    </div>
                    <div class="desk-suite-buttons">
                        <button class="desk-tool primary" data-dh-estimate>估算取数</button>
                    </div>
                    <datalist id="dh-source-list"></datalist>
                    <div id="dh-estimate-result"></div>
                </section>
                <section class="desk-suite-card">
                    <h3>后台任务状态</h3>
                    <div id="dh-get-status"></div>
                </section>
            </div>
        </div>`;
    }

    private input(name: string): HTMLInputElement | HTMLSelectElement
        | HTMLTextAreaElement | null {
        return this.element.querySelector(
            `[data-dh="${name}"]`) as HTMLInputElement | HTMLSelectElement
            | HTMLTextAreaElement | null;
    }

    private value(name: string): string {
        return String(this.input(name)?.value ?? '').trim();
    }

    private onClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        const tab = target.closest<HTMLElement>('[data-dh-tab]');
        if (tab) {
            this.setTab(String(tab.dataset.dhTab || 'library'));
            if (this.activeTab === 'sources') {
                this.options.onCommand('datahub_sidecar', { action: 'status' });
            }
            return;
        }
        if (target.closest('[data-dh-sidecar-refresh]')) {
            this.options.onCommand('datahub_sidecar', { action: 'status' });
            return;
        }
        if (target.closest('[data-dh-sidecar-import]')) {
            this.options.onCommand('datahub_sidecar', {
                action: 'import', name: this.value('sidecar-name'),
                field: this.value('sidecar-field') || 'open_interest',
                source: this.value('sidecar-source'),
            });
            return;
        }
        if (target.closest('[data-dh-sidecar-generate]')) {
            const network = this.element.querySelector(
                '[data-dh-sidecar-network]') as HTMLInputElement | null;
            const paid = this.element.querySelector(
                '[data-dh-sidecar-paid]') as HTMLInputElement | null;
            this.options.onCommand('datahub_sidecar', {
                action: 'generate', name: this.value('sidecar-name'),
                field: this.value('sidecar-field') || 'open_interest',
                provider: this.value('sidecar-provider'),
                symbol: this.value('sidecar-symbol'),
                start: this.value('sidecar-start'),
                end: this.value('sidecar-end'),
                allow_network: !!network?.checked,
                confirm_paid: !!paid?.checked,
            });
            return;
        }
        if (target.closest('[data-dh-refresh]')) {
            this.options.onCommand('datahub_refresh',
                { folder: this.value('folder') });
            return;
        }
        if (target.closest('[data-dh-quality]')) {
            this.selectName(this.value('name'));
            this.options.onCommand('datahub_quality', { name: this.value('name') });
            return;
        }
        if (target.closest('[data-dh-coverage]')) {
            this.selectName(this.value('name'));
            this.options.onCommand('datahub_coverage', { name: this.value('name') });
            return;
        }
        if (target.closest('[data-dh-resample]')) {
            this.options.onCommand('datahub_resample',
                { name: this.value('name'), rule: this.value('rule') });
            return;
        }
        if (target.closest('[data-dh-ticks]')) {
            this.options.onCommand('datahub_ticks', {
                name: this.value('name'),
                seconds: Number(this.value('seconds') || 60),
            });
            return;
        }
        if (target.closest('[data-dh-roll]')) {
            this.options.onCommand('datahub_roll', {
                names: this.value('names'), mode: this.value('mode'),
            });
            return;
        }
        if (target.closest('[data-dh-export]')) {
            this.options.onCommand('datahub_export', { name: this.value('name') });
            return;
        }
        if (target.closest('[data-dh-query]')) {
            this.options.onCommand('datahub_query', { sql: this.value('sql') });
            return;
        }
        if (target.closest('[data-dh-market-save]')) {
            const holidaysRaw = this.value('market-holidays');
            const holidays = holidaysRaw
                .split(/[\n,，]+/).map((item) => item.trim())
                .filter(Boolean);
            const payload: Record<string, unknown> = {
                market: this.value('market-market'),
                timezone: this.value('market-timezone'),
                holidays,
            };
            const cutRaw = this.value('market-cut');
            if (cutRaw !== '') {
                const cut = Number(cutRaw);
                if (Number.isFinite(cut)) payload.day_start_hour = cut;
            }
            this.options.onCommand('datahub_set_market', payload);
            return;
        }
        if (target.closest('[data-dh-inst-refresh]')) {
            this.options.onCommand('instruments', {});
            return;
        }
        if (target.closest('[data-dh-inst-save]')) {
            const listValue = (name: string): string[] =>
                this.value(name).split(/[\n,，;；]+/)
                    .map((item) => item.trim()).filter(Boolean);
            const payload: Record<string, unknown> = {};
            const id = this.value('inst-id');
            if (id) payload.id = id;
            for (const [field, key] of [
                ['inst-name', 'name'], ['inst-market', 'market'],
                ['inst-exchange', 'exchange'], ['inst-code', 'code'],
                ['inst-real', 'real_symbol'], ['inst-status', 'status'],
                ['inst-renamed-to', 'renamed_to'], ['inst-note', 'note'],
            ] as Array<[string, string]>) {
                const value = this.value(field);
                if (value) payload[key] = value;
            }
            const aliases = listValue('inst-aliases');
            if (aliases.length) payload.aliases = aliases;
            const localNames = listValue('inst-local');
            if (localNames.length) payload.local_names = localNames;
            if (!Object.keys(payload).length) return;
            this.options.onCommand('instrument_save', payload);
            return;
        }
        if (target.closest('[data-dh-inst-link]')) {
            const localName = this.value('inst-link-local');
            if (!localName) return;
            const targetName = this.value('inst-link-target');
            const replace = !!this.element.querySelector<HTMLInputElement>(
                '[data-dh-inst-replace]')?.checked;
            this.options.onCommand('instrument_link_local', {
                local_name: localName,
                instrument_id: targetName,
                replace,
                create: !targetName,
            });
            return;
        }
        if (target.closest('[data-dh-inst-rename]')) {
            const oldName = this.value('inst-rename-old');
            const newName = this.value('inst-rename-new');
            if (!oldName || !newName) return;
            this.options.onCommand('instrument_rename', {
                old: oldName, new: newName,
                effective_date: this.value('inst-rename-date'),
            });
            return;
        }
        if (target.closest('[data-dh-inst-resolve]')) {
            const query = this.value('inst-query');
            if (!query) return;
            this.options.onCommand('instrument_resolve', { query });
            return;
        }
        if (target.closest('[data-dh-resolve]')) {
            const checked = (selector: string): boolean =>
                !!this.element.querySelector<HTMLInputElement>(selector)?.checked;
            const payload: Record<string, unknown> = {
                name: this.value('resolve-name'),
                fill_gaps: checked('[data-dh-resolve-fill]'),
                persist: checked('[data-dh-resolve-persist]'),
                confirm_paid: checked('[data-dh-resolve-confirm]'),
                allow_mix: checked('[data-dh-resolve-mix]'),
            };
            const period = Number(this.value('resolve-period') || 0);
            if (Number.isFinite(period) && period > 0) {
                payload.period_seconds = period;
            }
            const length = Number(this.value('resolve-length') || 0);
            if (Number.isFinite(length) && length > 0) {
                payload.length = Math.min(20000, Math.round(length));
            }
            const source = this.value('resolve-source');
            if (source) payload.source = source;
            this.options.onCommand('datahub_resolve', payload);
            return;
        }
        if (target.closest('[data-dh-estimate]')) {
            const plan: Record<string, unknown> = {
                source: this.value('plan-source'),
                kind: this.value('plan-kind') || 'bars',
            };
            const rows = Number(this.value('plan-rows') || 0);
            if (Number.isFinite(rows) && rows > 0) plan.rows = rows;
            const start = this.value('plan-start');
            const end = this.value('plan-end');
            const period = Number(this.value('plan-period') || 0);
            if (start) plan.start = start;
            if (end) plan.end = end;
            if (Number.isFinite(period) && period > 0) plan.period = period;
            const confirm = this.element.querySelector(
                '[data-dh-plan-confirm]') as HTMLInputElement | null;
            if (confirm?.checked) plan.confirm_paid = true;
            this.options.onCommand('datahub_estimate_fetch', { plan });
            return;
        }
        const pick = target.closest<HTMLElement>('[data-dh-pick]');
        if (pick) {
            const name = pick.dataset.dhPick || '';
            this.selectName(name);
            this.options.onCommand('datahub_quality', { name });
        }
    }

    private selectName(name: string): void {
        this.selected = String(name || '').trim();
        const input = this.input('name') as HTMLInputElement | null;
        if (input && this.selected) input.value = this.selected;
        this.renderDetail();
    }

    private onChange(event: Event): void {
        const target = event.target as HTMLInputElement | HTMLSelectElement;
        if (target.matches('[data-dh="market-market"]')) {
            const defaults: Record<string, { timezone: string; cut: number }> = {
                cn: { timezone: 'Asia/Shanghai', cut: 0 },
                cn_futures: { timezone: 'Asia/Shanghai', cut: 20 },
                hk: { timezone: 'Asia/Hong_Kong', cut: 0 },
                us: { timezone: 'America/New_York', cut: 0 },
                jp: { timezone: 'Asia/Tokyo', cut: 0 },
                uk: { timezone: 'Europe/London', cut: 0 },
                crypto: { timezone: 'UTC', cut: 0 },
            };
            const preset = defaults[String(target.value || '')];
            if (preset) {
                const tz = this.element.querySelector(
                    '[data-dh="market-timezone"]') as HTMLInputElement | null;
                if (tz) tz.value = preset.timezone;
                const cut = this.element.querySelector(
                    '[data-dh="market-cut"]') as HTMLInputElement | null;
                if (cut) cut.value = String(preset.cut);
            }
            return;
        }
        if (!target.matches('[data-dh-auto-update]')) return;
        const enabled = !!(target as HTMLInputElement).checked;
        this.snapshot = { ...this.snapshot, auto_update: enabled };
        this.governance = { ...this.governance, auto_update: enabled };
        this.options.onCommand('set_setting', {
            key: 'auto_update', value: enabled,
        });
        this.renderGetStatus();
    }

    apply(patch: Record<string, any>): void {
        const type = String(patch.type || '');
        if (type === 'datahub_progress') {
            this.busy = true;
            this.progress = { ...patch };
            this.renderEngine();
            this.renderGetStatus();
            return;
        }
        if (type === 'datahub') {
            this.snapshot = { ...this.snapshot, ...patch };
            if (patch.quality && typeof patch.quality === 'object') {
                this.quality = { ...patch.quality };
            }
            if (patch.governance && typeof patch.governance === 'object') {
                this.governance = { ...patch.governance };
            }
            this.busy = patch.busy === true;
            this.progress = (patch.progress && typeof patch.progress === 'object')
                ? { ...patch.progress } : {};
            this.lastJob = (patch.last_job && typeof patch.last_job === 'object')
                ? { ...patch.last_job } : {};
            const lastEstimate = patch.last_estimate;
            if (lastEstimate && typeof lastEstimate === 'object'
                    && lastEstimate.estimate) {
                this.estimate = { ...lastEstimate };
            }
            this.renderAll();
            return;
        }
        if (type === 'datahub_quality') {
            const name = String(patch.name || '');
            const report = patch.report || {};
            if (name) this.quality[name] = report;
            this.selected = name || this.selected;
            this.renderItems();
            this.renderDetail();
            this.renderQuality();
            return;
        }
        if (type === 'datahub_coverage') {
            const name = String(patch.name || '');
            const report = patch.report || {};
            if (name) this.coverage[name] = report;
            this.selected = name || this.selected;
            this.renderDetail();
            this.renderCoverage();
            return;
        }
        if (type === 'datahub_governance') {
            this.governance = (patch.snapshot && typeof patch.snapshot === 'object')
                ? { ...patch.snapshot } : this.governance;
            if (typeof patch.auto_update === 'boolean') {
                this.snapshot = { ...this.snapshot, auto_update: patch.auto_update };
            }
            this.renderMarket();
            this.renderSources();
            this.renderGetStatus();
            return;
        }
        if (type === 'datahub_market') {
            const market = (patch.market || patch.config || {}) as Record<string, any>;
            this.market = { ...market };
            this.governance = { ...this.governance, market: { ...market } };
            this.renderMarket(true);
            this.renderSources();
            this.renderGetStatus();
            return;
        }
        if (type === 'datahub_resolve') {
            this.resolveResult = { ...patch };
            const name = String(patch.name || '');
            if (name && patch.coverage && typeof patch.coverage === 'object') {
                this.coverage[name] = patch.coverage;
            }
            this.renderResolve();
            this.renderCoverage();
            return;
        }
        if (type === 'instruments') {
            const snapshot = (patch.snapshot && typeof patch.snapshot === 'object')
                ? patch.snapshot : this.instruments;
            this.instruments = { ...snapshot };
            this.instrumentResult = { ...patch };
            this.renderInstruments();
            return;
        }
        if (type === 'datahub_estimate') {
            this.estimate = { plan: patch.plan || {}, estimate: patch.estimate || {} };
            this.renderEstimate();
            this.renderGetStatus();
            return;
        }
        if (type === 'datahub_result') {
            const bars = (patch.bars || []) as Array<Record<string, any>>;
            const first = bars[0] || {};
            const last = bars[bars.length - 1] || {};
            const box = this.element.querySelector(
                patch.action === 'roll' ? '#dh-roll-result' : '#dh-result');
            if (box) {
                box.innerHTML = `
                    <div class="desk-suite-kv">
                        <span>${esc(patch.action || '')}</span>
                        <span>根数 <b>${esc(patch.rows ?? bars.length)}</b></span>
                        <span>首根 <b>${esc(first.time || '')}</b></span>
                        <span>末根 <b>${esc(last.time || '')}</b></span>
                        <span>末收 <b>${num(last.close, 4)}</b></span>
                        ${patch.rule ? `<span>周期 <b>${esc(patch.rule)}</b></span>` : ''}
                        ${patch.seconds ? `<span>秒数 <b>${esc(patch.seconds)}</b></span>` : ''}
                    </div>`;
            }
            return;
        }
        if (type === 'datahub_query') {
            const box = this.element.querySelector('#dh-query');
            if (!box) return;
            if (!patch.ok) {
                box.innerHTML = `<div class="desk-suite-hint warn">${esc(patch.message || '查询失败')}</div>`;
                return;
            }
            const rows = (patch.rows || []) as Array<Record<string, any>>;
            const keys = rows.length ? Object.keys(rows[0]) : [];
            box.innerHTML = `${table(keys, rows.slice(0, 200).map(
                (row) => keys.map((key) => esc(row[key]))),
                '查询没有结果')}
                <div class="desk-suite-hint">${esc(patch.message || '')}（最多显示 200 行）</div>`;
        }
    }

    private renderAll(): void {
        this.renderEngine();
        this.renderSummary();
        this.renderItems();
        this.renderDetail();
        this.renderQuality();
        this.renderCoverage();
        this.renderMarket();
        this.renderInstruments();
        this.renderSources();
        this.renderSidecars();
        this.renderEstimate();
        this.renderResolve();
        this.renderGetStatus();
    }

    private renderEngine(): void {
        const engine = this.element.querySelector('#dh-engine');
        if (!engine) return;
        const progress = this.progress || {};
        const name = String(progress.name || '');
        if (this.busy && progress.done !== undefined) {
            engine.textContent = name
                ? `正在处理 ${name} … ${progress.done}/${progress.total}`
                : `正在处理 … ${progress.done}/${progress.total}`;
            return;
        }
        engine.textContent = this.snapshot.duckdb
            ? `DuckDB 已启用 · ${(this.snapshot.items || []).length} 个文件`
            : `未安装 DuckDB（CSV/Parquet 仍可用）· ${(this.snapshot.items || []).length} 个文件`;
    }

    private renderSummary(): void {
        const box = this.element.querySelector('#dh-summary');
        if (!box) return;
        const items = (this.snapshot.items || []) as Array<Record<string, any>>;
        const rows = items.reduce((sum, item) =>
            sum + (Number(item.rows) || 0), 0);
        const bytes = items.reduce((sum, item) =>
            sum + (Number(item.size) || 0), 0);
        const folders = (this.snapshot.folders || []) as unknown[];
        const series = Object.keys(this.governance.series || {}).length;
        const auto = this.snapshot.auto_update === true;
        const job = this.lastJob || {};
        box.innerHTML = `
            <div class="desk-suite-kv">
                <span>目录 <b>${folders.length}</b></span>
                <span>文件 <b>${items.length}</b></span>
                <span>总行数 <b>${num(rows, 0)}</b></span>
                <span>占用 <b>${(bytes / 1024 / 1024).toFixed(2)} MB</b></span>
                <span>DuckDB <b>${this.snapshot.duckdb ? '已启用' : '未安装'}</b></span>
                <span>autoUpdate <b>${auto ? '开' : '关'}</b></span>
                <span>登记数据集 <b>${series}</b></span>
                ${job.kind ? `<span>上次任务 <b>${esc(job.kind)} · ${job.ok ? '成功' : '失败'}</b></span>` : ''}
            </div>
            ${folders.length ? `<div class="desk-suite-hint">扫描目录：${
                folders.map((folder) => esc(folder)).join(' · ')}</div>` : ''}`;
    }

    private renderItems(): void {
        const box = this.element.querySelector('#dh-items');
        if (!box) return;
        const items = (this.snapshot.items || []) as Array<Record<string, any>>;
        const series = (this.governance.series || {}) as Record<string, any>;
        box.innerHTML = table(
            ['名称', '格式', '行数', '区间', '大小', '来源', '质检', '状态'],
            items.map((row) => {
                const name = String(row.name || '');
                const record = series[name] || {};
                const report = this.quality[name]
                    || (this.snapshot.quality || {})[name] || {};
                return [
                    `<button class="desk-suite-link" data-dh-pick="${esc(name)}">${esc(name)}</button>`,
                    esc(row.format || ''),
                    row.error ? `<span class="warn">${esc(row.error)}</span>`
                        : num(row.rows, 0),
                    `<span class="desk-muted">${esc(row.from || '')}${
                        row.to ? ' → ' + esc(row.to) : ''}</span>`,
                    row.size ? `${(Number(row.size) / 1024).toFixed(0)} KB` : '',
                    esc(record.source || row.source || '—'),
                    report.score !== undefined && report.score !== null
                        ? num(report.score, 1)
                        : '<span class="desk-muted">—</span>',
                    row.error ? '<span class="desk-suite-state bad">错误</span>'
                        : '<span class="desk-suite-state good">可读</span>',
                ];
            }), '没有扫描到数据文件');
    }

    private renderDetail(): void {
        const box = this.element.querySelector('#dh-detail');
        if (!box) return;
        const name = this.selected
            || String(this.value('name') || '');
        if (!name) {
            box.innerHTML = '<div class="desk-suite-empty">在 Library 里点一个数据集查看详情</div>';
            return;
        }
        const item = ((this.snapshot.items || []) as Array<Record<string, any>>)
            .find((row) => String(row.name || '') === name) || {};
        const record = (this.governance.series || {})[name] || {};
        const report = this.quality[name] || {};
        const cover = this.coverage[name] || {};
        box.innerHTML = `
            <div class="desk-suite-kv">
                <span>数据集 <b>${esc(name)}</b></span>
                <span>来源 <b>${esc(record.source || item.source || '—')}</b></span>
                <span>格式 <b>${esc(item.format || '—')}</b></span>
                <span>行数 <b>${num(item.rows, 0)}</b></span>
                <span>区间 <b>${esc(item.from || '—')} → ${esc(item.to || '—')}</b></span>
                ${record.revision ? `<span>版本 <b>${esc(record.revision)}</b></span>` : ''}
                ${record.price_basis ? `<span>价格口径 <b>${esc(record.price_basis)}</b></span>` : ''}
                ${report.score !== undefined ? `<span>质检分 <b>${num(report.score, 1)}</b></span>` : ''}
                ${cover.complete !== undefined ? `<span>覆盖 <b>${cover.complete ? '完整' : `缺口 ${cover.missing ?? 0}`}</b></span>` : ''}
            </div>
            ${item.path ? `<div class="desk-suite-hint">路径：${esc(item.path)}</div>` : ''}`;
    }

    private renderQuality(): void {
        const box = this.element.querySelector('#dh-quality');
        if (!box) return;
        const name = this.selected || String(this.value('name') || '');
        const report = this.quality[name] || {};
        if (!report || report.score === undefined) {
            box.innerHTML = '';
            return;
        }
        box.innerHTML = `
            <div class="desk-suite-kv">
                <span>文件 <b>${esc(name)}</b></span>
                <span>分数 <b>${num(report.score, 1)}</b></span>
                <span>行数 <b>${num(report.rows, 0)}</b></span>
                <span>状态 <b>${report.ok ? '通过' : '有错误'}</b></span>
            </div>
            ${table(['级别', '问题', '数量', '说明'],
                (report.issues || []).map((row: any) => [
                    esc(row.level || ''), esc(row.kind || ''),
                    esc(row.count ?? ''), esc(row.detail || ''),
                ]), '没有发现问题')}`;
    }

    private renderCoverage(): void {
        const box = this.element.querySelector('#dh-coverage');
        if (!box) return;
        const name = this.selected || String(this.value('name') || '');
        const report = this.coverage[name] || {};
        if (!report || report.rows === undefined) {
            box.innerHTML = '';
            return;
        }
        box.innerHTML = `
            <div class="desk-suite-kv">
                <span>覆盖 <b>${esc(name)}</b></span>
                <span>行数 <b>${num(report.rows, 0)}</b></span>
                <span>周期 <b>${num(report.period_seconds, 0)} 秒</b></span>
                <span>缺口 <b>${report.complete ? '无' : `${report.missing ?? 0} 处`}</b></span>
                <span>状态 <b>${report.complete ? '完整' : '有缺口'}</b></span>
            </div>
            ${table(['前一点', '后一点', '首个缺失', '末个缺失', '缺失数'],
                (report.gaps || []).slice(0, 50).map((row: any) => [
                    esc(row.after || ''), esc(row.before || ''),
                    esc(row.first_missing || ''), esc(row.last_missing || ''),
                    esc(row.missing ?? ''),
                ]), '没有缺口')}`;
    }

    private renderSidecars(): void {
        const select = this.input('sidecar-provider') as HTMLSelectElement | null;
        if (select) {
            const current = select.value;
            const options = ['<option value="">不联网（仅本地导入）</option>'];
            for (const item of this.sidecarProviders) {
                const name = String(item?.name || '');
                if (!name) continue;
                const billing = String(item?.billing || 'free');
                options.push(`<option value="${esc(name)}">${esc(name)} · ${billing === 'paid' ? '付费' : '免费'}${item?.requires_network ? '（需网络）' : ''}</option>`);
            }
            select.innerHTML = options.join('');
            if (current) select.value = current;
        }
        const box = this.element.querySelector('#dh-sidecars');
        if (!box) return;
        const items = this.sidecars as Array<Record<string, any>>;
        box.innerHTML = table(
            ['数据集', '已有派生字段', 'Sidecar 文件', '缺失提示'],
            items.map((row) => {
                const fields = Array.isArray(row.sidecar_fields)
                    ? (row.sidecar_fields as string[]) : [];
                const sidecars = (row.sidecars || {}) as Record<string, string>;
                const missing = Array.isArray(row.missing)
                    ? (row.missing as string[]) : [];
                const sidecarText = Object.keys(sidecars).length
                    ? Object.entries(sidecars).map(([field, path]) =>
                        `${field} → ${String(path).replace(/^.*[\\/]/, '')}`)
                        .join(' / ')
                    : '—';
                const missingText = fields.length >= 4
                    ? '无'
                    : (missing.length ? missing.join(', ') : '—');
                return [
                    esc(row.name || row.path || ''),
                    esc(fields.join(', ') || '—'),
                    esc(sidecarText),
                    fields.length >= 4 ? '无'
                        : `<span class="desk-suite-state bad">${esc(missingText)}</span>`,
                ];
            }), '还没有 CSV 或 sidecar 数据');
        this.renderSidecarResult();
    }

    private renderSidecarResult(): void {
        const box = this.element.querySelector('#dh-sidecar-result');
        if (!box) return;
        const parts: string[] = [];
        const result = this.sidecarResult;
        if (result) {
            if (result.ok) {
                parts.push(`<div class="desk-suite-hint">✓ ${esc(result.action || '')} ${esc(result.name || '')} · ${esc(result.field || '')} · ${esc(result.rows ?? 0)} 行 · ${esc(result.path || '')}</div>`);
            } else {
                parts.push(`<div class="desk-suite-hint warn">${esc(result.error || 'sidecar 操作失败')}</div>`);
            }
        }
        if (this.sidecarErrors.length) {
            parts.push('<div class="desk-suite-hint warn">近期 sidecar 错误（最近 5 条）</div>');
            parts.push(this.sidecarErrors.map((row) =>
                `<div class="desk-suite-hint warn">${esc(row.time || '')} · ${esc(row.action || '')} ${esc(row.name || '')} · ${esc(row.error || '')}</div>`)
                .join(''));
        }
        box.innerHTML = parts.join('');
    }

    private renderSources(): void {
        const summary = this.element.querySelector('#dh-sources-summary');
        const sourcesBox = this.element.querySelector('#dh-sources');
        const seriesBox = this.element.querySelector('#dh-series');
        const gov = this.governance || {};
        const sources = (gov.sources || {}) as Record<string, any>;
        const series = (gov.series || {}) as Record<string, any>;
        const names = Object.keys(sources).sort();
        if (summary) {
            const market = (gov.market || {}) as Record<string, any>;
            summary.innerHTML = `
                <div class="desk-suite-kv">
                    <span>数据源 <b>${names.length}</b></span>
                    <span>已登记数据集 <b>${Object.keys(series).length}</b></span>
                    <span>市场 <b>${esc(market.market || '—')} · ${esc(market.timezone || '—')}</b></span>
                    <span>autoUpdate <b>${this.snapshot.auto_update === true ? '开' : '关'}</b></span>
                    <span>治理文件 <b>${esc(gov.path || '—')}</b></span>
                </div>
                <div class="desk-suite-hint">本地优先：本地命中不发远端请求；单序列单源：同一数据集换源默认拒绝（需显式 allow_mix）；未登记源按付费保守处理。</div>`;
        }
        if (sourcesBox) {
            sourcesBox.innerHTML = table(
                ['数据源', '计费', '单价', '说明'],
                names.map((key) => {
                    const row = sources[key] || {};
                    const cost = row.cost_per_row
                        ? `${num(row.cost_per_row, 6)} ${esc(row.currency || 'USD')}/行`
                        : (row.cost_per_gb
                            ? `${num(row.cost_per_gb, 6)} ${esc(row.currency || 'USD')}/GB`
                            : '—');
                    const billing = String(row.billing || 'paid');
                    return [
                        esc(key),
                        `<span class="desk-suite-state ${
                            billing === 'free' ? 'good' : 'bad'}">${
                            billing === 'free' ? '免费' : '付费'}</span>`,
                        cost,
                        esc(row.unregistered ? (row.note || '未登记') : (row.note || '')),
                    ];
                }), '没有数据源');
        }
        if (seriesBox) {
            const rows = Object.keys(series).sort().map((name) => {
                const row = series[name] || {};
                const srcs = Array.isArray(row.sources) ? row.sources : [];
                return [
                    esc(name),
                    esc(row.source || '—'),
                    srcs.length ? esc(srcs.join(' / ')) : '—',
                    row.mixed ? '<span class="desk-suite-state bad">混合</span>'
                        : '<span class="desk-suite-state good">单源</span>',
                    esc(row.revision || '—'),
                    esc(row.price_basis || '—'),
                    esc(row.updated_at || '—'),
                ];
            });
            seriesBox.innerHTML = table(
                ['数据集', '主来源', '来源记录', '单源校验', '版本', '价格口径', '更新时间'],
                rows, '还没有登记数据集来源');
        }
        const list = this.element.querySelector('#dh-source-list');
        if (list) {
            list.innerHTML = names.map((key) =>
                `<option value="${esc(key)}"></option>`).join('');
        }
    }

    private renderMarket(fill = false): void {
        const market = (this.governance.market
            || this.market || {}) as Record<string, any>;
        this.market = { ...market };
        const shouldFill = fill || !this.marketFilled;
        if (shouldFill) {
            const select = this.element.querySelector(
                '[data-dh="market-market"]') as HTMLSelectElement | null;
            if (select && market.market) {
                select.value = String(market.market);
            }
            const tz = this.element.querySelector(
                '[data-dh="market-timezone"]') as HTMLInputElement | null;
            if (tz && market.timezone) tz.value = String(market.timezone);
            const cut = this.element.querySelector(
                '[data-dh="market-cut"]') as HTMLInputElement | null;
            if (cut && market.day_start_hour !== undefined) {
                cut.value = String(market.day_start_hour);
            }
            const holidays = this.element.querySelector(
                '[data-dh="market-holidays"]') as HTMLInputElement | null;
            if (holidays && Array.isArray(market.holidays)) {
                holidays.value = market.holidays.join(', ');
            }
            if (market.market) this.marketFilled = true;
        }
        const box = this.element.querySelector('#dh-market');
        if (!box) return;
        if (!market.market) {
            box.innerHTML = '';
            return;
        }
        const weekdays = Array.isArray(market.weekdays) ? market.weekdays : [];
        const labels = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];
        box.innerHTML = `
            <div class="desk-suite-kv">
                <span>市场 <b>${esc(market.market)}</b></span>
                <span>时区 <b>${esc(market.timezone || '—')}</b></span>
                <span>日切 <b>${esc(market.day_start_hour ?? 0)}:00</b></span>
                <span>交易日 <b>${weekdays.map((day: unknown) => labels[Number(day)] || String(day)).join(' / ') || '—'}</b></span>
                <span>节假日 <b>${(market.holidays || []).length}</b></span>
            </div>
            ${market.note ? `<div class="desk-suite-hint">${esc(market.note)}</div>` : ''}`;
    }

    private renderResolve(): void {
        const box = this.element.querySelector('#dh-resolve-result');
        if (!box) return;
        const result = this.resolveResult || {};
        if (!Object.keys(result).length) {
            box.innerHTML = '';
            return;
        }
        const status = String(result.fetch_status || '');
        const cls = result.fetched || status === 'local_complete'
            ? 'good' : (status === 'gap_hint' ? 'live' : 'bad');
        const coverage = (result.coverage || {}) as Record<string, any>;
        const gaps = Array.isArray(result.gaps) ? result.gaps : [];
        box.innerHTML = `
            <div class="desk-suite-kv">
                <span>数据集 <b>${esc(result.name || '')}</b></span>
                <span>状态 <span class="desk-suite-state ${cls}">${esc(status || '—')}</span></span>
                <span>本地命中 <b>${result.local_hit ? '是' : '否'}</b></span>
                <span>行数 <b>${num(result.rows ?? coverage.rows, 0)}</b></span>
                <span>缺口 <b>${num(result.missing ?? 0, 0)}</b></span>
                <span>已补齐 <b>${result.fetched ? '是' : '否'}</b></span>
                <span>已写回 <b>${result.persisted ? '是' : '否'}</b></span>
                ${result.source ? `<span>来源 <b>${esc(result.source)}</b></span>` : ''}
            </div>
            ${result.hint ? `<div class="desk-suite-hint">${esc(result.hint)}</div>` : ''}
            ${result.reason ? `<div class="desk-suite-hint warn">${esc(result.reason)}</div>` : ''}
            ${table(['前一点', '后一点', '首个缺失', '末个缺失', '缺失数'],
                gaps.slice(0, 50).map((row: any) => [
                    esc(row.after || ''), esc(row.before || ''),
                    esc(row.first_missing || ''), esc(row.last_missing || ''),
                    esc(row.missing ?? ''),
                ]), '没有缺口')}`;
    }

    private renderInstruments(): void {
        const snapshot = this.instruments || {};
        const records = (snapshot.instruments || []) as Array<Record<string, any>>;
        const audit = (snapshot.audit || {}) as Record<string, any>;
        const summary = this.element.querySelector('#dh-instruments-summary');
        if (summary) {
            const counts = (audit.counts || {}) as Record<string, any>;
            const duplicates = (audit.duplicates || []).length;
            const orphan = (audit.orphan_local_names || []).length;
            const broken = (audit.broken_renames || []).length
                + (audit.rename_cycles || []).length;
            summary.innerHTML = `
                <div class="desk-suite-kv">
                    <span>品种 <b>${num(snapshot.count ?? records.length, 0)}</b></span>
                    <span>本地名 <b>${num(counts.local_names, 0)}</b></span>
                    <span>别名 <b>${num(counts.aliases, 0)}</b></span>
                    <span>查重 <span class="desk-suite-state ${duplicates ? 'bad' : 'good'}">${duplicates ? `${duplicates} 冲突` : '通过'}</span></span>
                    <span>断链 / 环 <b>${broken}</b></span>
                    <span>未绑定本地 <b>${orphan}</b></span>
                    ${snapshot.path ? `<span>文件 <b>${esc(snapshot.path)}</b></span>` : ''}
                </div>`;
        }
        const box = this.element.querySelector('#dh-instruments');
        if (box) {
            box.innerHTML = table(
                ['ID', '名称', '市场', '交易所', '代码', '真实合约', '别名', '本地 CSV', '状态', '改名到', '复权元数据'],
                records.map((row) => {
                    const adjust = (row.adjust && Object.keys(row.adjust).length)
                        ? Object.entries(row.adjust).map(([key, value]) =>
                            `${key}=${value}`).join(', ')
                        : '—';
                    const status = String(row.status || 'active');
                    const cls = status === 'active' ? 'good'
                        : (status === 'renamed' ? 'live' : 'bad');
                    return [
                        esc(row.id || ''),
                        esc(row.name || ''),
                        esc(row.market || ''),
                        esc(row.exchange || ''),
                        esc(row.code || ''),
                        esc(row.real_symbol || ''),
                        esc((row.aliases || []).join(', ')),
                        esc((row.local_names || []).join(', ')),
                        `<span class="desk-suite-state ${cls}">${esc(status)}</span>`,
                        esc(row.renamed_to || '—'),
                        esc(adjust),
                    ];
                }), '还没有品种主数据');
        }
        const resultBox = this.element.querySelector('#dh-instruments-result');
        if (!resultBox) return;
        const result = this.instrumentResult || {};
        if (!Object.keys(result).length) {
            resultBox.innerHTML = '';
            return;
        }
        const data = (result.result || {}) as Record<string, any>;
        const message = String(result.message || '');
        const record = (data.record || {}) as Record<string, any>;
        const conflicts = (data.conflicts || []) as Array<Record<string, any>>;
        const localNames = (data.local_names || []) as unknown[];
        const conflictText = conflicts.map((row) =>
            `${row.kind || ''}:${row.token || ''}`).join('; ');
        resultBox.innerHTML = `
            <div class="desk-suite-kv">
                <span>结果 <span class="desk-suite-state ${result.ok ? 'good' : 'bad'}">${result.ok ? '成功' : '失败'}</span></span>
                ${message ? `<span>${esc(message)}</span>` : ''}
                ${data.id ? `<span>当前品种 <b>${esc(data.id)}</b></span>` : ''}
                ${record.id ? `<span>记录 <b>${esc(record.id)}</b></span>` : ''}
                ${data.renamed ? '<span>已改名 <b>是</b></span>' : ''}
                ${localNames.length ? `<span>本地名 <b>${esc(localNames.map((item) => String(item)).join(', '))}</b></span>` : ''}
            </div>
            ${conflictText ? `<div class="desk-suite-hint warn">冲突：${esc(conflictText)}</div>` : ''}`;
    }

    private renderEstimate(): void {
        const box = this.element.querySelector('#dh-estimate-result');
        if (!box) return;
        const est = (this.estimate && (this.estimate.estimate
            || this.estimate)) as Record<string, any>;
        if (!est || !Object.keys(est).length) {
            box.innerHTML = '';
            return;
        }
        const plan = (this.estimate.plan || {}) as Record<string, any>;
        const status = String(est.status || '');
        const cls = status === 'free' || status === 'confirmed' || status === 'done'
            ? 'good' : (status === 'confirm_required' ? 'bad' : 'live');
        box.innerHTML = `
            <div class="desk-suite-kv">
                <span>来源 <b>${esc(est.source || plan.source || '—')}</b></span>
                <span>状态 <span class="desk-suite-state ${cls}">${esc(status || '—')}</span></span>
                <span>计费 <b>${esc(est.billing || '—')}</b></span>
                <span>预计行数 <b>${num(est.estimated_rows, 0)}</b></span>
                <span>预计体积 <b>${est.estimated_bytes ? `${(Number(est.estimated_bytes) / 1024).toFixed(1)} KB` : '—'}</b></span>
                <span>预计费用 <b>${est.estimated_cost !== null && est.estimated_cost !== undefined ? `${num(est.estimated_cost, 6)} ${esc(est.currency || '')}` : '—'}</b></span>
                <span>允许取数 <b>${est.can_fetch ? '是' : '否'}</b></span>
            </div>
            ${est.note ? `<div class="desk-suite-hint warn">${esc(est.note)}</div>` : ''}`;
    }

    private renderGetStatus(): void {
        const checkbox = this.element.querySelector(
            '[data-dh-auto-update]') as HTMLInputElement | null;
        if (checkbox) checkbox.checked = this.snapshot.auto_update === true;
        const policy = this.element.querySelector('#dh-policy');
        if (policy) {
            policy.innerHTML = `
                <div class="desk-suite-kv">
                    <span>autoUpdate <b>${this.snapshot.auto_update === true ? '开启' : '关闭（默认）'}</b></span>
                    <span>计算模式 <b>${this.snapshot.duckdb ? 'DuckDB' : 'Pandas'}</b></span>
                    <span>已登记数据集 <b>${Object.keys(this.governance.series || {}).length}</b></span>
                    <span>数据源 <b>${Object.keys(this.governance.sources || {}).length}</b></span>
                </div>`;
        }
        const box = this.element.querySelector('#dh-get-status');
        if (!box) return;
        const progress = this.progress || {};
        const job = this.lastJob || {};
        const est = (this.estimate && (this.estimate.estimate
            || this.estimate)) as Record<string, any>;
        const lines: string[] = [];
        if (this.busy) {
            lines.push(`<span>任务 <b>运行中</b></span>`);
            lines.push(`<span>进度 <b>${esc(progress.done ?? 0)}/${esc(progress.total ?? 0)}</b></span>`);
            if (progress.name) {
                lines.push(`<span>当前 <b>${esc(progress.name)}</b></span>`);
            }
        } else {
            lines.push('<span>任务 <b>空闲</b></span>');
        }
        if (job.kind) {
            lines.push(`<span>上次任务 <b>${esc(job.kind)} · ${job.ok ? '成功' : '失败'}</b></span>`);
            if (job.error) {
                lines.push(`<span>错误 <b class="warn">${esc(job.error)}</b></span>`);
            }
            if (job.at) {
                lines.push(`<span>时间 <b>${esc(when(job.at))}</b></span>`);
            }
        }
        if (est && est.status) {
            lines.push(`<span>上次估算 <b>${esc(est.source || '')} · ${esc(est.status)}</b></span>`);
        }
        box.innerHTML = `<div class="desk-suite-kv">${lines.join('')}</div>
            <div class="desk-suite-hint">取数估算为 dry-run；勾选「补齐缺口 / Fill gaps」才会经 guarded_fetch 抓取，付费源始终需要显式确认。</div>`;
    }
}

// ================================================================ 告警中心
/** 告警中心（v1.3.7-97）：命中的告警做成**时间轴列表**，能回看 / 搜索 / 筛选 ✓
 *
 * 数据源：`ops.AlertLog`（SQLite `alerts_log.db`，保留 180 天）；
 * 每条包含 时间 / 等级 / 规则 / 标题 / 正文 / 发到哪些通道（含被静默压制的）。
 */
export class AlertLogPage {
    public readonly element: HTMLDivElement;
    private readonly options: PageOptions & {
        /** 一键复现：打开某个合约的图表 ✓ v1.3.7-98 */
        onOpen?: (symbol: string) => void;
    };
    private theme: DeskTheme;
    private items: Array<Record<string, any>> = [];
    private stats: Record<string, any> = {};
    private catalog: Array<Record<string, any>> = [];
    private queryText = '';
    private level = '';
    private rule = '';
    private total = 0;
    private limit = 60;
    private daily: Array<Record<string, any>> = [];

    constructor(options: AlertLogPage['options']) {
        this.options = options;
        this.theme = options.theme;
        this.element = shell('alertlog', this.theme, '告警中心',
            '所有命中过的告警（含被静默压制的）：按时间倒序，可搜索 / 按等级或规则筛选。'
            + '记录保留 180 天。',
            this.skeleton());
        this.element.addEventListener('click', (event) => {
            const target = event.target as HTMLElement;
            if (target.closest('[data-log-refresh]')) {
                this.reload();
                return;
            }
            if (target.closest('[data-log-clear]')) {
                this.options.onCommand('ops_alert_log_clear', {});
                return;
            }
            if (target.closest('[data-log-more]')) {
                this.limit += 60;
                this.reload();
            }
            // ★ 一键复现：点「打开图表」或整行 → 打开该合约 ✓
            const open = target.closest<HTMLElement>('[data-log-open]');
            if (open) {
                this.options.onOpen?.(String(open.dataset.logOpen || ''));
                return;
            }
            const row = target.closest<HTMLElement>('[data-log-row-symbol]');
            if (row) {
                this.options.onOpen?.(
                    String(row.dataset.logRowSymbol || ''));
            }
        });
        this.element.addEventListener('change', (event) => {
            const target = event.target as HTMLInputElement;
            if (target.matches('[data-log-level]')) {
                this.level = String(target.value || '');
                this.reload();
            }
            if (target.matches('[data-log-rule]')) {
                this.rule = String(target.value || '');
                this.reload();
            }
        });
        this.element.addEventListener('input', (event) => {
            const target = event.target as HTMLInputElement;
            if (!target.matches('[data-log-query]')) return;
            this.queryText = String(target.value || '');
            // 输入即搜（后端 LIKE，很轻）；节流 300ms 防连打 ✓
            window.clearTimeout(this._timer);
            this._timer = window.setTimeout(() => this.reload(), 300);
        });
        this.reload();
    }

    private _timer = 0;

    show(): void { this.element.style.display = 'block'; }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-suite-page desk-suite-alertlog theme-${theme}`;
        this.render();
    }

    private skeleton(): string {
        return `
        <div class="desk-suite-card">
            <div class="desk-suite-form">
                <label class="wide">搜索（标题 / 正文 / 规则）<input data-log-query placeholder="例如：拒单 / 保证金 / SHFE.ag"></label>
                <label>等级<select data-log-level>
                    <option value="">全部</option>
                    <option value="error">严重</option>
                    <option value="warning">重要</option>
                    <option value="info">一般</option>
                </select></label>
                <label>规则<select data-log-rule>
                    <option value="">全部</option>
                </select></label>
            </div>
            <div class="desk-suite-buttons">
                <button class="desk-tool primary" data-log-refresh>刷新</button>
                <button class="desk-tool danger" data-log-clear>清空记录</button>
                <span class="desk-suite-hint" id="op-log-stats"></span>
            </div>
            <div class="desk-suite-hint">近 14 天（柱高 = 条数，颜色 = 等级）</div>
            <div id="op-log-daily"></div>
            <div id="op-log-list"></div>
        </div>`;
    }

    apply(patch: Record<string, any>): void {
        if (patch.type !== 'ops_alert_log') return;
        this.items = (patch.items || []) as Array<Record<string, any>>;
        this.stats = patch.stats || {};
        if (Array.isArray(patch.daily)) this.daily = patch.daily;
        this.total = Number(patch.total || 0);
        if (Array.isArray(patch.catalog) && patch.catalog.length) {
            this.catalog = patch.catalog;
        }
        this.render();
    }

    private reload(): void {
        this.options.onCommand('ops_alert_log', {
            query: this.queryText, level: this.level, rule: this.rule,
            limit: this.limit, offset: 0,
        });
    }

    private render(): void {
        const ruleSelect = this.element
            .querySelector<HTMLSelectElement>('[data-log-rule]');
        if (ruleSelect) {
            const keep = this.rule;
            ruleSelect.innerHTML = '<option value="">全部</option>'
                + this.catalog.map((row) => `<option value="${esc(row.id)}">${
                    esc(row.label || row.id)}（${esc(row.source || '')}）`
                    + '</option>').join('');
            ruleSelect.value = keep;
        }
        const statsBox = this.element.querySelector('#op-log-stats');
        if (statsBox) {
            const byLevel = (this.stats.by_level || {}) as Record<string, number>;
            statsBox.textContent = `共 ${this.stats.total || 0} 条`
                + `　今天 ${this.stats.today || 0} 条`
                + `　严重 ${byLevel.error || 0} / 重要 ${byLevel.warning || 0}`
                + ` / 一般 ${byLevel.info || 0}`;
        }
        this.renderDaily();
        const box = this.element.querySelector('#op-log-list');
        if (!box) return;
        if (!this.items.length) {
            box.innerHTML = '<div class="desk-suite-empty">还没有告警记录'
                + '（规则命中后才会出现；去「设置 → 告警通道」看看开关）</div>';
            return;
        }
        // 按天分组 → 时间轴（v1.3.7-97 ✓）
        const groups = new Map<string, Array<Record<string, any>>>();
        for (const row of this.items) {
            const day = this._day(row.ts);
            if (!groups.has(day)) groups.set(day, []);
            groups.get(day)!.push(row);
        }
        let html = '';
        for (const [day, rows] of groups) {
            html += `<div class="desk-log-day">${esc(day)}`
                + `<span class="desk-muted">（${rows.length} 条）</span></div>`;
            for (const row of rows) {
                const level = String(row.level || 'info');
                const mark = level === 'error' ? '严重'
                    : (level === 'warning' ? '重要' : '一般');
                const time = new Date(Number(row.ts || 0) * 1000)
                    .toLocaleTimeString('zh-CN', { hour12: false });
                const channel = String(row.channel || '');
                const failed = row.ok === false ? ' fail' : '';
                const symbol = String(row.symbol || '');
                html += `<div class="desk-log-row ${level}${failed}"${
                    symbol ? ` data-log-row-symbol="${esc(symbol)}"`
                        + ' title="点击打开这个合约的图表"' : ''}>
                    <span class="desk-log-time">${esc(time)}</span>
                    <span class="desk-log-badge ${level}">${mark}</span>
                    <div class="desk-log-text">
                        <div class="desk-log-title">${esc(row.title || '')}</div>
                        ${row.text ? `<div class="desk-log-detail">${
                            esc(row.text)}</div>` : ''}
                        <div class="desk-log-meta">${esc(row.rule || '')}
                        ${channel ? `　·　${esc(channel)}` : ''}
                        ${symbol ? `　·　<button class="desk-suite-link"
                            data-log-open="${esc(symbol)}">打开图表 ${
                            esc(symbol)}</button>` : ''}</div>
                    </div>
                </div>`;
            }
        }
        if (this.items.length < this.total) {
            html += `<div class="desk-suite-buttons">
                <button class="desk-tool" data-log-more>加载更多（还有 ${
                    this.total - this.items.length} 条）</button></div>`;
        }
        box.innerHTML = html;
    }

    /** 近 14 天柱状图（按等级堆叠 + 数字；纯 DOM，跟主题走 ✓） */
    private renderDaily(): void {
        const box = this.element.querySelector('#op-log-daily');
        if (!box) return;
        const rows = this.daily || [];
        if (!rows.length) {
            box.innerHTML = '<div class="desk-suite-hint">还没有数据</div>';
            return;
        }
        const max = Math.max(1, ...rows.map((row) => Number(row.total || 0)));
        box.innerHTML = '<div class="desk-log-bars">'
            + rows.map((row) => {
                const total = Number(row.total || 0);
                const height = Math.round(total / max * 84);
                const parts: Array<[string, number]> = [
                    ['error', Number(row.error || 0)],
                    ['warning', Number(row.warning || 0)],
                    ['info', Number(row.info || 0)]];
                const stack = parts.filter((item) => item[1] > 0)
                    .map((item) => {
                        const seg = Math.max(2, Math.round(
                            item[1] / Math.max(1, total) * height));
                        return `<span class="seg ${item[0]}" style="height:${
                            seg}px"></span>`;
                    }).join('');
                const day = String(row.day || '').slice(5);
                return `<div class="desk-log-bar" title="${
                    esc(String(row.day || ''))}：共 ${total} 条（严重 ${
                    Number(row.error || 0)} / 重要 ${Number(row.warning || 0)}`
                    + ` / 一般 ${Number(row.info || 0)}）">
                    <div class="bar-stack" style="height:${
                        Math.max(height, total ? 3 : 0)}px">${stack}</div>
                    <div class="bar-count">${total || ''}</div>
                    <div class="bar-day">${esc(day)}</div>
                </div>`;
            }).join('') + '</div>';
    }

    private _day(ts: number): string {
        const date = new Date(Number(ts || 0) * 1000);
        return date.toLocaleDateString('zh-CN');
    }
}

// ================================================================ 定时任务
/** 定时任务（v1.3.7-88 从运维页独立出来 ✓）
 *
 * 触发（每 N 秒 / 每天 HH:MM / 前置任务成功后 / 仅手动）·
 * 动作（MCP 工具 / 多步串联 / AI 提示词 / 内置）· 保护（重试 / 补跑 / 推送 /
 * 休市日 / 交易时段）· 模板库 / 导入导出 / 执行历史 / 帮助面板。
 */
export class SchedulePage {
    public readonly element: HTMLDivElement;
    private readonly options: PageOptions;
    private theme: DeskTheme;
    private data: Record<string, any> = {};

    constructor(options: PageOptions) {
        this.options = options;
        this.theme = options.theme;
        this.element = shell('schedule', this.theme, '定时任务',
            '定时把 MCP 工具 / AI 提示词 / 内置任务跑起来：每 N 秒、每天某时刻，'
            + '或「前置任务成功之后」。失败可重试、可推送微信 / 邮件。',
            this.skeleton());
        this.element.addEventListener('click', (event) => {
            this.onClick(event);
        });
        // 选「动作 / 触发」时切换对应字段 ✓
        this.element.addEventListener('change', (event) => {
            const target = event.target as HTMLElement;
            if (target.closest('[data-op="taskAction"]')
                    || target.closest('[data-op="taskTrigger"]')) {
                this.syncTaskForm();
            }
            // ★ v1.3.7-86：选工具 → 参数框填骨架 + 下面显示参数说明 ✓
            if (target.closest('[data-op="taskTool"]')) {
                this.fillToolSkeleton();
            }
            if (target.closest('[data-op="taskBuiltin"]')) {
                this.renderBuiltinDoc();
            }
        });
    }

    show(): void { this.element.style.display = 'block'; }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-suite-page desk-suite-schedule theme-${theme}`;
    }

    private skeleton(): string {
        return `
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>定时任务 <span class="desk-suite-hint" style="font-weight:400">（每 N 秒 / 每天 HH:MM；动作 = MCP 工具 / AI 提示词 / 内置）</span></h3>
                <div class="desk-suite-form">
                    <label>名称<input data-op="taskName" placeholder="开盘简报"></label>
                    <label>动作<select data-op="taskAction">
                        <option value="tool">调 MCP 工具</option>
                        <option value="sequence">多步串联</option>
                        <option value="ai">发给 AI</option>
                        <option value="builtin">内置任务</option>
                    </select></label>
                    <label class="task-tool">工具<select data-op="taskTool"></select></label>
                    <label class="wide task-tool">工具参数（JSON：{"tool":"…","args":{…}}）<input data-op="taskArgs" placeholder='{"tool":"desk_news","args":{"refresh":true}}'></label>
                    <div class="wide task-tool desk-suite-doc" id="op-task-tool-doc"></div>
                    <div class="wide task-builtin desk-suite-doc" id="op-task-builtin-doc"></div>
                    <label class="wide task-seq">步骤（JSON 数组）<textarea data-op="taskSteps" rows="3" placeholder='[{"tool":"desk_news","args":{"refresh":true}},{"tool":"desk_calendar","args":{"days":2}}]'></textarea></label>
                    <label class="wide task-ai">提示词<input data-op="taskPrompt" placeholder="汇总自选与持仓 + 隔夜资讯，给今日关注点"></label>
                    <label class="task-builtin">内置<select data-op="taskBuiltin"></select></label>
                    <label>触发<select data-op="taskTrigger">
                        <option value="interval">每 N 秒</option>
                        <option value="daily">每天某时刻</option>
                        <option value="after">前置任务成功后</option>
                        <option value="manual">仅手动</option>
                    </select></label>
                    <label class="wide task-after">前置任务（逗号分隔，全部成功后跑）<input data-op="taskAfter" placeholder="资讯刷新,收盘复盘"></label>
                    <label class="wide task-depends">前置依赖（定时任务要求它们最近成功过）<input data-op="taskDepends" placeholder="资讯刷新"></label>
                    <label class="task-interval">间隔（秒）<input data-op="taskInterval" type="number" value="300"></label>
                    <label class="task-daily">时刻（HH:MM）<input data-op="taskAt" value="08:55" placeholder="08:55"></label>
                    <label class="task-daily">周几<select data-op="taskDays">
                        <option value="mon-fri">周一到周五</option>
                        <option value="everyday">每天</option>
                        <option value="weekend">周末</option>
                    </select></label>
                    <label class="inline"><input type="checkbox" data-op="taskEnabled"> 建好就启用</label>
                    <label class="inline"><input type="checkbox" data-op="taskSkipHoliday" checked> 跳过休市日</label>
                    <label class="inline"><input type="checkbox" data-op="taskSession"> 只在交易时段</label>
                    <label>失败重试<select data-op="taskRetries">
                        <option value="0">不重试</option>
                        <option value="1">1 次</option>
                        <option value="2">2 次</option>
                    </select></label>
                    <label>结果推送<select data-op="taskNotify">
                        <option value="error">只在失败时推送</option>
                        <option value="always">成功也推送</option>
                        <option value="never">不推送</option>
                    </select></label>
                    <label class="inline"><input type="checkbox" data-op="taskCatchUp"> 停机后补跑（6 小时内）</label>
                    <label class="inline task-ai"><input type="checkbox" data-op="taskWrite"> 允许 AI 改界面</label>
                    <label class="inline task-tool"><input type="checkbox" data-op="taskDanger"> 允许危险工具（下单/实盘）</label>
                    <label class="wide task-when">前置条件（JSON，可选）<input data-op="taskWhen" placeholder='{"tool":"desk_positions","path":"positions","op":"count","cmp":">","value":0}'></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-op-task-add>添加</button>
                    <button class="desk-tool" data-op-task-reset>清空表单</button>
                    <button class="desk-tool" data-op-task-run>立即跑到期任务</button>
                    <button class="desk-tool" data-op-holiday>标记 / 取消今天休市</button>
                    <button class="desk-tool" data-op-task-help title="看可用工具 / 内置任务的说明与使用场景">帮助 ?</button>
                    <select class="desk-tool" data-op="taskTemplate" title="从模板新建">
                        <option value="">从模板新建…</option>
                    </select>
                    <button class="desk-tool" data-op-task-template>用模板</button>
                    <button class="desk-tool" data-op-tasks-export>导出任务</button>
                    <button class="desk-tool" data-op-tasks-import>导入任务</button>
                </div>
                <div id="op-tasks"></div>
                <div id="op-task-history"></div>
                <div id="op-holidays"></div>
            </section>
        </div>`;
    }

    private input(name: string): HTMLInputElement | HTMLSelectElement | null {
        return this.element.querySelector(
            `[data-op="${name}"]`) as HTMLInputElement | HTMLSelectElement | null;
    }

    private value(name: string): string {
        return String(this.input(name)?.value ?? '').trim();
    }

    private checked(name: string): boolean {
        return !!(this.input(name) as HTMLInputElement | null)?.checked;
    }

    private onClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        if (target.closest('[data-op-task-add]')) {
            const payload = this.taskPayload();
            if (!payload.name) {
                this.options.onToast?.('warning', '先给任务起个名字');
                return;
            }
            this.options.onCommand(this.editingTask ? 'ops_task_update'
                : 'ops_task_add', payload);
            this.editingTask = '';
            return;
        }
        if (target.closest('[data-op-task-reset]')) {
            this.resetTaskForm();
            return;
        }
        if (target.closest('[data-op-task-run]')) {
            this.options.onCommand('ops_task_run', {});
            return;
        }
        if (target.closest('[data-op-holiday]')) {
            this.options.onCommand('ops_holidays', { action: 'toggle' });
            return;
        }
        if (target.closest('[data-op-tasks-import]')) {
            this.options.onCommand('ops_task_import', {});
            return;
        }
        if (target.closest('[data-op-task-help]')) {
            this.openHelp();
            return;
        }
        if (target.closest('[data-op-task-template]')) {
            const template = this.value('taskTemplate');
            if (!template) {
                this.options.onToast?.('warning', '先选一个模板');
                return;
            }
            this.options.onCommand('ops_task_template', { template });
            return;
        }
        if (target.closest('[data-op-tasks-export]')) {
            this.options.onCommand('ops_task_export', {});
            return;
        }
        const editTask = target.closest<HTMLElement>('[data-op-task-edit]');
        if (editTask) {
            this.editTask(editTask.dataset.opTaskEdit || '');
            return;
        }
        const execTask = target.closest<HTMLElement>('[data-op-task-exec]');
        if (execTask) {
            this.options.onCommand('ops_task_run',
                { name: execTask.dataset.opTaskExec || '' });
            return;
        }
        const toggle = target.closest<HTMLElement>('[data-op-task-toggle]');
        if (toggle) {
            this.options.onCommand('ops_task_toggle', {
                name: toggle.dataset.opTaskToggle || '',
                enabled: toggle.dataset.enabled !== '1',
            });
            return;
        }
        const drop = target.closest<HTMLElement>('[data-op-task-remove]');
        if (drop) {
            this.options.onCommand('ops_task_remove',
                { name: drop.dataset.opTaskRemove || '' });
        }
    }

    apply(patch: Record<string, any>): void {
        const type = String(patch.type || '');
        if (type === 'ops_task_export') {
            this.download('desk-tasks.json', String(patch.json || ''));
            this.options.onToast?.('success',
                `已导出 ${patch.count || 0} 个任务`);
            return;
        }
        if (type === 'ops_task_import_result') {
            const lines = [`新增 ${(patch.added || []).length} 个`,
                `跳过 ${(patch.skipped || []).length} 个`];
            if ((patch.failed || []).length) {
                lines.push(`失败 ${patch.failed.length} 个：${
                    (patch.failed || []).join('；')}`);
            }
            this.options.onToast?.((patch.failed || []).length ? 'warning'
                : 'success', lines.join('，'));
            return;
        }
        if (type === 'ops_catalog') {
            this.catalog = { tools: patch.tools || [],
                             builtins: patch.builtins || [] };
            const kind = this.value('taskAction');
            if (kind === 'tool') this.fillToolSkeleton();
            if (kind === 'builtin') this.renderBuiltinDoc();
            return;
        }
        if (type === 'ops_task_output') {
            const box = this.element.querySelector('#op-task-history');
            if (box) {
                box.insertAdjacentHTML('afterbegin',
                    `<div class="desk-suite-hint">${esc(patch.name || '')}`
                    + ` 的输出：<pre class="desk-suite-output">${
                        esc(String(patch.text || '').slice(0, 4000))}</pre></div>`);
            }
            return;
        }
        if (type === 'ops_holidays') {
            if (patch.tasks) this.data.tasks = patch.tasks;
            this.data.holidays = patch.days || [];
            this.renderHolidays();
            if (patch.tasks) this.renderTasks();
            return;
        }
        if (type === 'ops_tasks') {
            this.data.tasks = patch.tasks;
            this.renderTasks();
            const results = (patch.results || []) as Array<Record<string, any>>;
            const box = this.element.querySelector('#op-tasks');
            if (box && results.length) {
                box.insertAdjacentHTML('afterbegin', `<div class="desk-suite-hint">${
                    results.map((row) => `${esc(row.name)}: ${
                        row.ok ? 'OK' : '失败 ' + esc(row.error)}`).join('；')
                }</div>`);
            }
        }
    }

    private download(name: string, body: string): void {
        const blob = new Blob([body], { type: 'application/json' });
        const url = URL.createObjectURL(blob);
        const link = document.createElement('a');
        link.href = url;
        link.download = name;
        document.body.appendChild(link);
        link.click();
        link.remove();
        setTimeout(() => URL.revokeObjectURL(url), 2000);
    }

    private renderTasks(): void {
        const data = this.data.tasks || {};
        const tasks = (data.tasks || []) as Array<Record<string, any>>;
        const box = this.element.querySelector('#op-tasks');
        if (box) {
            box.innerHTML = (data.enabled === false
                ? '<div class="desk-suite-hint warn">定时任务总开关是关的'
                  + '（设置 → 定时任务），任何任务都不会跑</div>' : '')
                + '<div class="desk-suite-table-wrap">'
                + table(['名称', '动作', '触发', '前置条件', '下次', '上次', '状态', '操作'],
                    tasks.map((row) => [
                        esc(row.name || ''), esc(this.taskActionText(row)),
                        esc(this.taskTriggerText(row)),
                        esc(this.whenText(row)),
                        row.enabled ? when(row.next_run) : '—',
                        row.last_run ? when(row.last_run) : '—',
                        // ★ v1.3.7-87：状态列只放**短文本**（长原因进 title），
                        //   否则整张表被撑到页面外 ✗
                        row.enabled
                            ? (row.last_status === 'error'
                                ? `<span class="desk-suite-state warn" title="${esc(row.last_error || '')}">失败</span>`
                                : (row.last_status === 'skipped'
                                    ? `<span class="muted" title="${esc(row.last_error || '')}">跳过</span>`
                                    : `<span class="desk-suite-state live">${esc(row.last_status || '待运行')}</span>`))
                            : `<span class="muted" title="${esc((row.disabled_reason || '') + ' ｜ ' + this.taskGuardText(row))}">已停用</span>`,
                        `<button class="desk-suite-link" data-op-task-exec="${esc(row.name)}">立即跑</button>
                 <button class="desk-suite-link" data-op-task-edit="${esc(row.name)}">编辑</button>
                 <button class="desk-suite-link" data-op-task-toggle="${esc(row.name)}" data-enabled="${row.enabled ? '1' : '0'}">${row.enabled ? '停用' : '启用'}</button>
                 <button class="desk-suite-link" data-op-task-remove="${esc(row.name)}">删除</button>`,
                    ]), '还没有任务')
                + '</div>';
        }
        const toolSelect = this.input('taskTool') as HTMLSelectElement | null;
        if (toolSelect && !toolSelect.options.length) {
            // ★ 后端快照带 tools；万一没带（老版本 / 别处的补丁）→ 用目录兜底 ✓
            const names = (data.tools && data.tools.length)
                ? data.tools
                : ((this.catalog.tools || []) as Array<Record<string, any>>)
                    .map((row) => row.name);
            toolSelect.innerHTML = names
                .map((name: string) => `<option value="${esc(name)}">${esc(name)}</option>`)
                .join('');
        }
        const templateSelect = this.input('taskTemplate') as HTMLSelectElement | null;
        if (templateSelect && templateSelect.options.length <= 1) {
            templateSelect.innerHTML = '<option value="">从模板新建…</option>'
                + (data.templates || []).map((row: Record<string, any>) =>
                    `<option value="${esc(row.name)}" title="${esc(row.desc || '')}">${
                        esc(row.name)}</option>`).join('');
        }
        const builtinSelect = this.input('taskBuiltin') as HTMLSelectElement | null;
        if (builtinSelect && !builtinSelect.options.length) {
            builtinSelect.innerHTML = (data.builtins || [])
                .map((name: string) => `<option value="${esc(name)}">${esc(name)}</option>`)
                .join('');
        }
        this.syncTaskForm();
        this.renderTaskHistory();
        this.renderHolidays();
        if (!this.catalogReady()) this.options.onCommand('ops_catalog', {});
        else {
            const kind = this.value('taskAction');
            if (kind === 'tool' && !this.value('taskArgs')) {
                this.fillToolSkeleton();
            }
            if (kind === 'builtin') this.renderBuiltinDoc();
        }
    }

    /** 目录（工具说明 / 参数 / 内置任务说明）由后端 `ops_catalog` 推一次 ✓ */
    private catalog: Record<string, any> = { tools: [], builtins: [] };

    private catalogReady(): boolean {
        return !!((this.catalog.tools || []).length);
    }

    private toolRow(name: string): Record<string, any> | null {
        return ((this.catalog.tools || []) as Array<Record<string, any>>)
            .find((row) => row.name === name) || null;
    }

    /** 选工具 → 参数框填「全部参数 + 默认值」的骨架 ✓ */
    private fillToolSkeleton(): void {
        const name = this.value('taskTool');
        const box = this.input('taskArgs');
        const doc = this.element.querySelector('#op-task-tool-doc');
        const row = this.toolRow(name);
        if (box && row?.skeleton) box.value = String(row.skeleton);
        if (!doc) return;
        if (!row) {
            doc.innerHTML = this.catalogReady() ? ''
                : '<span class="muted">正在读取工具说明…</span>';
            return;
        }
        const params = (row.params || []) as Array<Record<string, any>>;
        // ★ v1.3.7-94：名字一行、说明一行、每个参数两行（上下布局）；
        //   以前名字和解释挤在同一行，解释一长就完全没法看 ✗
        doc.innerHTML = `<div class="desk-suite-doc-head">${esc(row.name)}</div>`
            + `<div class="desk-suite-doc-line">${
                esc(row.description || '')}</div>`
            + (params.length
                ? params.map((item) => {
                    const def = item.default === '' || item.default === null
                        || item.default === undefined
                        ? '无默认（填空串）'
                        : `默认 ${JSON.stringify(item.default)}`;
                    return '<div class="desk-suite-doc-line">'
                        + `<code>${esc(item.name)}</code> `
                        + `<span class="muted">${esc(item.type || '')}`
                        + `${item.required ? ' · 必填' : ''}`
                        + ` · ${esc(def)}</span>`
                        + `<br>${esc(item.description || '')}</div>`;
                }).join('')
                : '<div class="desk-suite-doc-line muted">这个工具不需要参数，'
                  + '直接 {"tool":"' + esc(row.name) + '","args":{}} 就行</div>');
    }

    private renderBuiltinDoc(): void {
        const doc = this.element.querySelector('#op-task-builtin-doc');
        if (!doc) return;
        const name = this.value('taskBuiltin');
        const row = ((this.catalog.builtins || []) as Array<Record<string, any>>)
            .find((item) => item.name === name);
        if (!row) {
            doc.innerHTML = this.catalogReady() ? ''
                : '<span class="muted">正在读取内置任务说明…</span>';
            return;
        }
        doc.innerHTML = `<div class="desk-suite-doc-head">${
                esc(row.label || row.name)}（${esc(row.name)}）</div>`
            + `<div class="desk-suite-doc-line">${
                esc(row.description || '')}</div>`
            + `<div class="desk-suite-doc-line muted">什么时候用：${
                esc(row.usage || '—')}</div>`
            + `<div class="desk-suite-doc-line muted">参数：<code>${
                esc(row.payload || '{}')}</code>（内置任务不需要参数）</div>`;
    }

    /** 「帮助 ?」：列出所有 MCP 工具 + 内置任务的解释 / 参数 / 使用场景 ✓ */
    private openHelp(): void {
        const old = this.element.querySelector('.desk-suite-help');
        if (old) {
            old.remove();
            return;                      // 再点一次关掉 ✓
        }
        if (!this.catalogReady()) this.options.onCommand('ops_catalog', {});
        const mask = document.createElement('div');
        mask.className = 'desk-suite-help';
        const card = document.createElement('div');
        card.className = 'desk-suite-help-card';
        card.innerHTML = `<div class="desk-suite-help-head">
            <b>定时任务：可用工具与内置任务</b>
            <input class="desk-suite-help-search" placeholder="搜工具名 / 说明…">
            <button class="desk-tool" data-help-close>关闭</button></div>
            <div class="desk-suite-help-body"></div>`;
        mask.appendChild(card);
        const body = card.querySelector('.desk-suite-help-body') as HTMLElement;
        const search = card.querySelector<HTMLInputElement>(
            '.desk-suite-help-search');

        const render = (keyword = '') => {
            const word = keyword.trim().toLowerCase();
            const hit = (rows: Array<Record<string, any>>) => rows.filter((row) => {
                if (!word) return true;
                return `${row.name} ${row.description || ''} ${row.label || ''}`
                    .toLowerCase().includes(word);
            });
            const tools = hit((this.catalog.tools || []) as Array<
                Record<string, any>>);
            const builtins = hit((this.catalog.builtins || []) as Array<
                Record<string, any>>);
            body.innerHTML = `<h4>MCP 工具（${tools.length}）</h4>`
                + (tools.length ? tools.map((row) => {
                    const params = (row.params || []) as Array<Record<string, any>>;
                    return `<div class="desk-suite-help-row">
                        <div class="desk-suite-help-name"><code>${
                            esc(row.name)}</code></div>
                        <div class="desk-suite-help-desc">${
                            esc(row.description || '')}</div>
                        <div class="muted">参数：${params.length
                            ? params.map((item) => `${esc(item.name)}${
                                item.required ? '*' : ''}`).join(' / ')
                            : '无'}</div>
                        <div class="desk-suite-help-code">${esc(row.skeleton || '')}</div>
                    </div>`;
                }).join('') : '<div class="muted">没有匹配的工具</div>')
                + `<h4>内置任务（${builtins.length}）</h4>`
                + builtins.map((row) => `<div class="desk-suite-help-row">
                        <div class="desk-suite-help-name"><code>${
                            esc(row.name)}</code>
                        <b>${esc(row.label || '')}</b></div>
                        <div class="desk-suite-help-desc">${
                            esc(row.description || '')}</div>
                        <div class="muted">什么时候用：${esc(row.usage || '—')}</div>
                    </div>`).join('');
        };
        render('');
        search?.addEventListener('input', () => render(search?.value || ''));
        mask.addEventListener('click', (event) => {
            const node = event.target as HTMLElement;
            if (node === mask || node.closest('[data-help-close]')) mask.remove();
        });
        this.element.appendChild(mask);
    }

    private taskActionText(row: Record<string, any>): string {
        const action = row.action || {};
        if (action.kind === 'tool') return `工具 · ${action.tool || '?'}`;
        if (action.kind === 'sequence') {
            const count = (action.steps || []).length;
            return `多步 · ${count} 步`;
        }
        if (action.kind === 'ai') {
            return `AI · ${action.allow_write ? '可改界面' : '只读'}`;
        }
        return `内置 · ${action.name || '?'}`;
    }

    /** 保护项摘要（悬停看：重试 / 推送 / 回补 ✓） */
    private taskGuardText(row: Record<string, any>): string {
        const guard = row.guard || {};
        const parts: string[] = [];
        if (guard.retries) parts.push(`失败重试 ${guard.retries} 次`);
        if (row.notify && row.notify !== 'error') parts.push(`推送：${row.notify}`);
        if (guard.catch_up) parts.push('停机补跑');
        if (guard.max_errors) parts.push(`连续失败 ${guard.max_errors} 次自动停用`);
        return parts.join(' / ') || '默认保护';
    }

    /** 前置条件（`when`）显示成人话；老数据是字符串也照显示 ✓ */
    private whenText(row: Record<string, any>): string {
        const when = row.when;
        if (!when) return '—';
        if (typeof when === 'string') return when;
        if (!when.tool) return '—';
        const op = when.op === 'count' ? (when.cmp || '>') : (when.op || '>');
        const target = when.op === 'count'
            ? `${when.path || ''} 个数` : `${when.path || '值'}`;
        return `${when.tool} · ${target} ${op} ${when.value ?? ''}`;
    }

    private taskTriggerText(row: Record<string, any>): string {
        const trigger = row.trigger || {};
        if (trigger.kind === 'daily') {
            return `每天 ${trigger.at || '?'}（${trigger.days || 'everyday'}）`;
        }
        if (trigger.kind === 'manual') return '仅手动';
        if (trigger.kind === 'after') {
            return `前置成功后：${(trigger.after || []).join('、') || '？'}`;
        }
        const deps = (row.guard && row.guard.depends_on) || [];
        return deps.length
            ? `每 ${trigger.every || row.interval || 60}s ← ${deps.join('、')}`
            : `每 ${trigger.every || row.interval || 60}s`;
    }

    private renderTaskHistory(): void {
        const box = this.element.querySelector('#op-task-history');
        if (!box) return;
        const rows = ((this.data.tasks || {}).history || []) as Array<Record<string, any>>;
        if (!rows.length) {
            box.innerHTML = '';
            return;
        }
        box.innerHTML = `<div class="desk-suite-hint">执行历史（最近 ${
            rows.length} 条）</div><div class="desk-suite-table-wrap">`
            + table(['时间', '任务', '结果', '耗时', '摘要'], rows.map((row) => [
                when(row.at), esc(row.name || ''),
                row.skipped ? `跳过：${esc(row.skipped)}`
                    : (row.ok ? '<span class="desk-suite-state live">成功</span>'
                        : '<span class="desk-suite-state warn">失败</span>'),
                `${row.ms ?? 0}ms`,
                `<span class="desk-suite-cell" title="${
                    esc(String(row.error || row.summary || ''))}">${
                    esc(String(row.error || row.summary || '').slice(0, 60))}</span>`,
            ]), '') + '</div>';
    }

    private renderHolidays(): void {
        const box = this.element.querySelector('#op-holidays');
        if (!box) return;
        const days = ((this.data.tasks || {}).holidays
            || this.data.holidays || []) as string[];
        box.innerHTML = `<div class="desk-suite-hint">手工休市日（任务勾了「跳过休市日」就跳过）：${
            days.length ? days.map((day) => esc(day)).join('、') : '（无）'}</div>`;
    }

    // ---------------------------------------------------------- 表单
    private editingTask = '';

    private syncTaskForm(): void {
        const kind = this.value('taskAction');
        const trigger = this.value('taskTrigger');
        this.element.querySelectorAll('.task-tool').forEach((node) => {
            (node as HTMLElement).style.display = kind === 'tool' ? '' : 'none';
        });
        this.element.querySelectorAll('.task-ai').forEach((node) => {
            (node as HTMLElement).style.display = kind === 'ai' ? '' : 'none';
        });
        this.element.querySelectorAll('.task-seq').forEach((node) => {
            (node as HTMLElement).style.display = kind === 'sequence' ? '' : 'none';
        });
        this.element.querySelectorAll('.task-after').forEach((node) => {
            (node as HTMLElement).style.display = trigger === 'after' ? '' : 'none';
        });
        this.element.querySelectorAll('.task-when').forEach((node) => {
            (node as HTMLElement).style.display = kind === 'manual' ? 'none' : '';
        });
        this.element.querySelectorAll('.task-builtin').forEach((node) => {
            (node as HTMLElement).style.display = kind === 'builtin' ? '' : 'none';
        });
        this.element.querySelectorAll('.task-interval').forEach((node) => {
            (node as HTMLElement).style.display = trigger === 'interval' ? '' : 'none';
        });
        this.element.querySelectorAll('.task-daily').forEach((node) => {
            (node as HTMLElement).style.display = trigger === 'daily' ? '' : 'none';
        });
    }

    private taskPayload(): Record<string, unknown> {
        const kind = this.value('taskAction');
        const trigger = this.value('taskTrigger');
        const payload: Record<string, unknown> = {
            name: this.value('taskName'),
            action_kind: kind,
            trigger_kind: trigger,
            interval: Number(this.value('taskInterval') || 300),
            at: this.value('taskAt') || '08:55',
            days: this.value('taskDays') || 'mon-fri',
            enabled: this.checked('taskEnabled'),
            skip_holidays: this.checked('taskSkipHoliday'),
            only_trading_hours: this.checked('taskSession'),
            after: this.value('taskAfter'),
            depends_on: this.value('taskDepends'),
            retries: Number(this.value('taskRetries') || 0),
            catch_up: this.checked('taskCatchUp'),
            notify: this.value('taskNotify') || 'error',
        };
        const whenRaw = this.value('taskWhen');
        if (whenRaw) payload.when = whenRaw;
        if (kind === 'tool') {
            payload.tool = this.value('taskTool');
            payload.args = this.value('taskArgs') || '{}';
            payload.allow_dangerous = this.checked('taskDanger');
        } else if (kind === 'sequence') {
            payload.steps = this.value('taskSteps') || '[]';
        } else if (kind === 'ai') {
            payload.prompt = this.value('taskPrompt');
            payload.allow_write = this.checked('taskWrite');
        } else {
            payload.builtin = this.value('taskBuiltin');
        }
        return payload;
    }

    private resetTaskForm(): void {
        const name = this.input('taskName');
        if (name) name.value = '';
        const prompt = this.input('taskPrompt');
        if (prompt) prompt.value = '';
        const args = this.input('taskArgs');
        if (args) args.value = '';
        const steps = this.input('taskSteps');
        if (steps) steps.value = '';
        const when = this.input('taskWhen');
        if (when) when.value = '';
        const after = this.input('taskAfter');
        if (after) after.value = '';
        const depends = this.input('taskDepends');
        if (depends) depends.value = '';
        this.editingTask = '';
        const button = this.element.querySelector('[data-op-task-add]');
        if (button) button.textContent = '添加';
    }

    private editTask(name: string): void {
        const tasks = ((this.data.tasks || {}).tasks || []) as Array<Record<string, any>>;
        const row = tasks.find((item) => String(item.name) === name);
        if (!row) return;
        const action = row.action || {};
        const trigger = row.trigger || {};
        const guard = row.guard || {};
        const set = (key: string, value: string) => {
            const node = this.input(key);
            if (node) node.value = value;
        };
        const check = (key: string, value: boolean) => {
            const node = this.input(key) as HTMLInputElement | null;
            if (node) node.checked = value;
        };
        set('taskName', String(row.name || ''));
        set('taskAction', String(action.kind || 'builtin'));
        set('taskTool', String(action.tool || ''));
        set('taskArgs', JSON.stringify(action.args || {}));
        set('taskPrompt', String(action.prompt || ''));
        set('taskSteps', action.steps ? JSON.stringify(action.steps) : '');
        set('taskWhen', row.when ? JSON.stringify(row.when) : '');
        set('taskBuiltin', String(action.name || ''));
        set('taskTrigger', String(trigger.kind || 'interval'));
        set('taskAfter', (trigger.after || []).join(','));
        set('taskDepends', (guard.depends_on || []).join(','));
        set('taskInterval', String(trigger.every || row.interval || 300));
        set('taskAt', String(trigger.at || '08:55'));
        set('taskDays', String(trigger.days || 'mon-fri'));
        check('taskEnabled', !!row.enabled);
        check('taskSkipHoliday', !!guard.skip_holidays);
        check('taskSession', !!guard.only_trading_hours);
        check('taskWrite', !!action.allow_write);
        check('taskDanger', !!action.allow_dangerous);
        check('taskCatchUp', !!guard.catch_up);
        set('taskRetries', String(guard.retries || 0));
        set('taskNotify', String(row.notify || 'error'));
        this.editingTask = name;
        this.syncTaskForm();
        const button = this.element.querySelector('[data-op-task-add]');
        if (button) button.textContent = '保存修改';
        this.options.onToast?.('info', `正在编辑：${name}（改完点「保存修改」）`);
    }

}

// ================================================================ 运维
export class OpsPage {
    public readonly element: HTMLDivElement;
    private readonly options: PageOptions;
    private theme: DeskTheme;
    private data: Record<string, any> = {};
    private signalConfig: Record<string, any> = {};
    private signalStats: Record<string, any> = {};
    private signalItems: Array<Record<string, any>> = [];
    private packages: Array<Record<string, any>> = [];
    private moduleAll: Array<Record<string, any>> = [];
    private indicatorKindFilter = '';
    private indicatorSymbolFilter = '';

    constructor(options: PageOptions) {
        this.options = options;
        this.theme = options.theme;
        this.element = shell('ops', this.theme, '平台 / 运维',
            'API Token、服务状态、策略版本回滚。'
            + '告警通道在「设置 → 系统设置 → 告警通道」，'
            + '定时任务在「＋ 新建 ▾ → 定时任务」。'
            + 'headless 服务用同一套 token。',
            this.skeleton());
        this.element.addEventListener('click', (event) => {
            this.onClick(event);
        });
    }

    show(): void {
        this.element.style.display = 'block';
        this.options.onCommand('external_signal', { action: 'list' });
        this.options.onCommand('personal_package', { action: 'list' });
    }
    hide(): void { this.element.style.display = 'none'; }
    applyTheme(theme: DeskTheme): void {
        this.theme = theme;
        this.element.className = `desk-suite-page desk-suite-ops theme-${theme}`;
    }

    private skeleton(): string {
        return `
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>API Token</h3>
                <div class="desk-suite-form">
                    <label>名称<input data-op="tokenName" placeholder="ci / mobile"></label>
                    <label>scope<input data-op="tokenScopes" value="read" placeholder="read,trade,research,data,ops"></label>
                    <label>有效期（秒）<input data-op="tokenTtl" type="number" value="604800"></label>
                    <label class="inline">永久（0）<input data-op="tokenTtl0" type="checkbox"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-op-token>生成 Token</button>
                    <button class="desk-tool danger" data-op-token-all>全部撤销</button>
                </div>
                <div id="op-token-out"></div>
                <div id="op-tokens"></div>
            </section>
        </div>
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>外部信号</h3>
                <div class="desk-suite-hint">外部脚本 POST /api/signal（token / HMAC），或命令 external_signal；信号会进告警规则 external_signal 并标在图表上。</div>
                <div class="desk-suite-form">
                    <label>符号<input data-op="signalSymbol" placeholder="SHFE.rb2610"></label>
                    <label>方向<select data-op="signalSide"><option value="buy">买 / 多</option><option value="sell">卖 / 空</option></select></label>
                    <label>价格<input data-op="signalPrice" type="number"></label>
                    <label>数量<input data-op="signalVolume" type="number"></label>
                    <label>备注<input data-op="signalLabel" placeholder="测试信号"></label>
                    <label class="inline">启用<input data-op="signalEnabled" type="checkbox" checked></label>
                    <label>独立 Token<input data-op="signalToken" placeholder="留空保持不变"></label>
                    <label>HMAC Secret<input data-op="signalSecret" placeholder="留空保持不变"></label>
                    <label>限流（条）<input data-op="signalRate" type="number" value="120"></label>
                    <label>窗口（秒）<input data-op="signalWindow" type="number" value="60"></label>
                    <label>去重窗口（秒）<input data-op="signalDedup" type="number" value="2"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-op-signal-save>保存配置</button>
                    <button class="desk-tool" data-op-signal-test>发送测试信号</button>
                    <button class="desk-tool" data-op-signal-refresh>刷新</button>
                    <button class="desk-tool danger" data-op-signal-clear>清空历史</button>
                </div>
                <div id="op-signal-status"></div>
                <div id="op-signal-list"></div>
                <div class="desk-suite-hint">外部信号出站订阅（SSE / WS，默认关闭）</div>
                <div class="desk-suite-form">
                    <label class="wide">订阅 URL<input data-op="signalSubUrl" placeholder="http://127.0.0.1:9000/signals 或 ws://..."></label>
                    <label>模式<select data-op="signalSubMode"><option value="sse">SSE</option><option value="ws">WebSocket</option><option value="auto">自动</option></select></label>
                    <label>Token<input data-op="signalSubToken" placeholder="留空保持不变"></label>
                    <label>来源<input data-op="signalSubSource" placeholder="subscription"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-op-sub-save>保存订阅</button>
                    <button class="desk-tool" data-op-sub-start>启动订阅</button>
                    <button class="desk-tool danger" data-op-sub-stop>停止订阅</button>
                    <button class="desk-tool" data-op-sub-refresh>刷新状态</button>
                </div>
                <div id="op-signal-sub-status"></div>
            </section>
            <section class="desk-suite-card">
                <h3>个人指标 / 策略包</h3>
                <div class="desk-suite-hint">zip + manifest.json（type/name/version/entry/files sha256）；安装后自动登记到个人目录，可启停 / 卸载 / 导出。声明式模块可在 manifest 里声明 permissions / sideEffects。</div>
                <div class="desk-suite-form">
                    <label class="wide">安装包路径（zip）<input data-op="packagePath" placeholder="C:/.../my_pack.zip"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-op-pkg-inspect>校验</button>
                    <button class="desk-tool primary" data-op-pkg-install>安装</button>
                    <button class="desk-tool" data-op-pkg-refresh>刷新</button>
                    <button class="desk-tool" data-op-module-manager>模块管理</button>
                </div>
                <div id="op-pkg-result"></div>
                <div id="op-pkg-list"></div>
                <div class="desk-suite-hint">声明式模块（来源 / Hash / 权限 / 副作用 / 加载错误）</div>
                <div id="op-module-list"></div>
            </section>
        </div>
        <div class="desk-suite-grid">
            <section class="desk-suite-card">
                <h3>策略版本</h3>
                <div class="desk-suite-form">
                    <label class="wide">策略文件<input data-op="versionPath" placeholder="C:/.../my_strategy.py"></label>
                </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-op-version-snapshot>保存快照</button>
                    <button class="desk-tool" data-op-version-list>列出</button>
                </div>
                <div id="op-versions"></div>
            </section>
        </div>
        <section class="desk-suite-card">
            <h3>服务状态</h3>
            <div id="op-status"></div>
        </section>
        <section class="desk-suite-card">
            <h3>指标计算 / 实例缓存</h3>
            <div class="desk-suite-hint">实例缓存按代码 / 参数 / 窗口共享并统计命中率；下方列出最近的指标计算任务。</div>
            <div class="desk-suite-buttons">
                <button class="desk-tool" data-op-indicators-refresh>刷新指标统计</button>
                <button class="desk-tool danger" data-op-indicators-clear>清空实例缓存</button>
                <button class="desk-tool" data-op-indicators-reset>重置统计</button>
            </div>
            <div id="op-indicators"></div>
        </section>`;
    }

    private input(name: string): HTMLInputElement | HTMLSelectElement | null {
        return this.element.querySelector(
            `[data-op="${name}"]`) as HTMLInputElement | HTMLSelectElement | null;
    }

    private value(name: string): string {
        return String(this.input(name)?.value ?? '').trim();
    }

    private checked(name: string): boolean {
        return !!(this.input(name) as HTMLInputElement | null)?.checked;
    }

    private onClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        if (target.closest('[data-op-token]')) {
            const ttl = this.checked('tokenTtl0') ? 0 : Number(this.value('tokenTtl') || 604800);
            this.options.onCommand('ops_token_issue', {
                name: this.value('tokenName') || 'api',
                scopes: this.value('tokenScopes') || 'read', ttl,
            });
            return;
        }
        if (target.closest('[data-op-token-all]')) {
            if (window.confirm(p7T('撤销全部 API Token？'))) {
                this.options.onCommand('ops_token_revoke_all', {});
            }
            return;
        }
        const revoke = target.closest<HTMLElement>('[data-op-token-revoke]');
        if (revoke) {
            this.options.onCommand('ops_token_revoke',
                { id: revoke.dataset.opTokenRevoke || '' });
            return;
        }
        if (target.closest('[data-op-signal-save]')) {
            const payload: Record<string, unknown> = {
                action: 'config', enabled: this.checked('signalEnabled'),
            };
            const token = this.value('signalToken');
            if (token) payload.token = token;
            const secret = this.value('signalSecret');
            if (secret) payload.secret = secret;
            for (const [field, name] of [
                ['rate_limit', 'signalRate'],
                ['rate_window', 'signalWindow'],
                ['dedup_window', 'signalDedup'],
            ] as const) {
                const raw = this.value(name);
                const value = Number(raw);
                if (raw !== '' && Number.isFinite(value)) payload[field] = value;
            }
            this.options.onCommand('external_signal', payload);
            const tokenInput = this.input('signalToken');
            if (tokenInput) tokenInput.value = '';
            const secretInput = this.input('signalSecret');
            if (secretInput) secretInput.value = '';
            return;
        }
        if (target.closest('[data-op-signal-test]')) {
            const payload: Record<string, unknown> = {
                action: 'test',
                symbol: this.value('signalSymbol') || '',
                side: this.value('signalSide') || 'buy',
                label: this.value('signalLabel') || '测试信号',
            };
            if (this.value('signalPrice')) payload.price = Number(this.value('signalPrice'));
            if (this.value('signalVolume')) payload.volume = Number(this.value('signalVolume'));
            this.options.onCommand('external_signal', payload);
            return;
        }
        if (target.closest('[data-op-signal-refresh]')) {
            this.options.onCommand('external_signal', { action: 'list' });
            return;
        }
        if (target.closest('[data-op-signal-clear]')) {
            if (window.confirm(p7T('清空全部外部信号历史？'))) {
                this.options.onCommand('external_signal', { action: 'clear' });
            }
            return;
        }
        if (target.closest('[data-op-sub-save]')) {
            const payload: Record<string, unknown> = {
                action: 'subscribe_config',
                url: this.value('signalSubUrl'),
                mode: this.value('signalSubMode') || 'sse',
                source: this.value('signalSubSource') || 'subscription',
            };
            const token = this.value('signalSubToken');
            if (token) payload.token = token;
            this.options.onCommand('external_signal', payload);
            const tokenInput = this.input('signalSubToken');
            if (tokenInput) tokenInput.value = '';
            return;
        }
        if (target.closest('[data-op-sub-start]')) {
            this.options.onCommand('external_signal',
                { action: 'subscribe_start' });
            return;
        }
        if (target.closest('[data-op-sub-stop]')) {
            this.options.onCommand('external_signal',
                { action: 'subscribe_stop' });
            return;
        }
        if (target.closest('[data-op-sub-refresh]')) {
            this.options.onCommand('external_signal',
                { action: 'subscribe_status' });
            return;
        }
        if (target.closest('[data-op-pkg-inspect]')) {
            this.options.onCommand('personal_package', {
                action: 'install', path: this.value('packagePath'),
                dry_run: true,
            });
            return;
        }
        if (target.closest('[data-op-pkg-install]')) {
            this.options.onCommand('personal_package', {
                action: 'install', path: this.value('packagePath'),
            });
            return;
        }
        if (target.closest('[data-op-pkg-refresh]')) {
            this.options.onCommand('personal_package', { action: 'list' });
            return;
        }
        if (target.closest('[data-op-module-manager]')) {
            this.options.onOpenModuleManager?.();
            return;
        }
        const pkgAction = target.closest<HTMLElement>('[data-op-pkg-action]');
        if (pkgAction) {
            const action = pkgAction.dataset.opPkgAction || '';
            const name = pkgAction.dataset.opPkgName || '';
            if (!action || !name) return;
            if (action === 'uninstall'
                    && !window.confirm(p7T(`卸载个人包 ${name}？`))) return;
            this.options.onCommand('personal_package', { action, name });
            return;
        }
        if (target.closest('[data-op-indicators-refresh]')) {
            this.options.onCommand('ops', {});
            return;
        }
        if (target.closest('[data-op-indicators-clear]')) {
            if (window.confirm(p7T('清空全部指标实例缓存？'))) {
                this.options.onCommand('indicator_job', { action: 'clear_cache' });
            }
            return;
        }
        if (target.closest('[data-op-indicators-reset]')) {
            this.options.onCommand('indicator_job', { action: 'reset_stats' });
            return;
        }
        if (target.closest('[data-op-indicators-filter]')) {
            const kindInput = this.element.querySelector(
                '[data-op-indicators-kind]') as HTMLInputElement | null;
            const symbolInput = this.element.querySelector(
                '[data-op-indicators-symbol]') as HTMLInputElement | null;
            this.indicatorKindFilter = String(kindInput?.value || '')
                .trim().toLowerCase();
            this.indicatorSymbolFilter = String(symbolInput?.value || '')
                .trim().toLowerCase();
            this.renderIndicators();
            return;
        }
        const invalidate = target.closest<HTMLElement>(
            '[data-op-indicators-invalidate]');
        if (invalidate) {
            const kind = invalidate.dataset.opKind || '';
            const symbol = invalidate.dataset.opSymbol || '';
            if (!kind && !symbol) return;
            if (!window.confirm(
                p7T(`使指标实例失效？(${kind || '*'} / ${symbol || '*'})`))) return;
            this.options.onCommand('indicator_job', {
                action: 'invalidate', kind, symbol,
            });
            return;
        }
        if (target.closest('[data-op-version-snapshot]')) {
            this.options.onCommand('ops_version_snapshot',
                { path: this.value('versionPath') });
            return;
        }
        if (target.closest('[data-op-version-list]')) {
            this.options.onCommand('ops_versions',
                { path: this.value('versionPath') });
            return;
        }
        const rollback = target.closest<HTMLElement>('[data-op-version-rollback]');
        if (rollback) {
            if (!window.confirm(p7T('回滚这个版本？当前文件会先自动备份。'))) return;
            this.options.onCommand('ops_version_rollback', {
                path: this.value('versionPath'),
                version: rollback.dataset.opVersionRollback || '',
            });
        }
    }

    apply(patch: Record<string, any>): void {
        const type = String(patch.type || '');
        if (type === 'ops_token' && patch.token) {
            const box = this.element.querySelector('#op-token-out');
            if (box) {
                box.innerHTML = `<div class="desk-suite-token">
                    <span class="desk-muted">只显示一次：</span>
                    <code>${esc(patch.token.token || '')}</code></div>`;
            }
            return;
        }
        if (type === 'ops') {
            this.data = patch;
            this.render(patch);
            return;
        }
        if (type === 'ops_notify') {
            // 告警通道已搬到设置页（v1.3.7-91）→ 运维页只留数据，不再画 ✓
            if (patch.notify) this.data.notify = patch.notify;
            return;
        }
        if (type === 'ops_versions') {
            this.data.versions = patch.items || [];
            this.renderVersions();
        }
        if (type === 'external_signal_subscription') {
            this.renderSubscription(patch);
            return;
        }
        if (type === 'external_signal'
                || type === 'external_signal_config') {
            this.renderSignals(patch);
            return;
        }
        if (type === 'personal_package') {
            this.renderPackages(patch);
            return;
        }
        if (type === 'datahub_sidecar') {
            if (Array.isArray(patch.items)) this.sidecars = patch.items;
            if (Array.isArray(patch.providers)) {
                this.sidecarProviders = patch.providers;
            }
            this.renderSidecars();
            return;
        }
        if (type === 'datahub_sidecar_result') {
            this.sidecarResult = { ...patch };
            if (!patch.ok) {
                this.sidecarErrors.push({
                    time: new Date().toLocaleTimeString(),
                    action: String(patch.action || ''),
                    name: String(patch.name || ''),
                    field: String(patch.field || ''),
                    provider: String(patch.provider || ''),
                    error: String(patch.error || 'sidecar 操作失败'),
                });
                if (this.sidecarErrors.length > 5) {
                    this.sidecarErrors = this.sidecarErrors.slice(-5);
                }
            }
            this.renderSidecarResult();
            return;
        }
        if (type === 'module_sdk') {
            this.renderModules(patch);
            return;
        }
        if (type === 'personal_package_inspect') {
            const box = this.element.querySelector('#op-pkg-result');
            if (box) {
                const info = patch.package || {};
                const files = (patch.files || []) as string[];
                box.innerHTML = `<div class="desk-suite-kv">
                    <span>包名 <b>${esc(info.name || '')}</b></span>
                    <span>类型 <b>${esc(info.type || '')}</b></span>
                    <span>版本 <b>${esc(info.version || '')}</b></span>
                    <span>入口 <b>${esc(info.entry || '')}</b></span>
                    <span>文件数 <b>${files.length}</b></span>
                </div>`;
            }
            return;
        }
        if (type === 'personal_package_export') {
            const box = this.element.querySelector('#op-pkg-result');
            if (box) {
                box.innerHTML = `<div class="desk-suite-hint">已导出：${esc(patch.path || '')}</div>`;
            }
        }
    }

    private renderSignals(patch: Record<string, any>): void {
        if (patch.config) this.signalConfig = patch.config;
        if (patch.stats) this.signalStats = patch.stats;
        if (patch.items) this.signalItems = patch.items;
        if (patch.subscription) this.renderSubscription(patch.subscription);
        const config = this.signalConfig as Record<string, any>;
        const stats = this.signalStats as Record<string, any>;
        const enabled = this.input('signalEnabled') as HTMLInputElement | null;
        if (enabled) enabled.checked = !!config.enabled;
        const rateMap: Array<[string, string]> = [
            ['rate_limit', 'signalRate'], ['rate_window', 'signalWindow'],
            ['dedup_window', 'signalDedup'],
        ];
        for (const [key, name] of rateMap) {
            const el = this.input(name);
            if (el && document.activeElement !== el
                    && config[key] !== undefined) {
                el.value = String(config[key]);
            }
        }
        const status = this.element.querySelector('#op-signal-status');
        if (status) {
            status.innerHTML = `<div class="desk-suite-kv">
                <span>状态 <b>${config.enabled ? '启用' : '停用'}</b></span>
                <span>Token <b>${config.has_token ? '已设置' : '未设置'}</b></span>
                <span>Secret <b>${config.has_secret ? '已设置' : '未设置'}</b></span>
                <span>限流 <b>${esc(config.rate_limit ?? 0)} / ${esc(config.rate_window ?? 0)}s</b></span>
                <span>历史 <b>${esc(stats.total ?? 0)} 条</b></span>
            </div>`;
        }
        const box = this.element.querySelector('#op-signal-list');
        if (!box) return;
        const items = this.signalItems as Array<Record<string, any>>;
        box.innerHTML = table(['时间', '合约', '方向', '价格', '数量', '来源', '备注'],
            items.slice(0, 100).map((row) => [
                when(row.time), esc(row.symbol || ''),
                esc(row.side || ''),
                row.price === null || row.price === undefined ? '' : num(row.price, 4),
                row.volume === null || row.volume === undefined ? '' : num(row.volume, 2),
                esc(row.source || ''), esc(row.label || ''),
            ]), '还没有外部信号');
    }

    private signalSubscription: Record<string, any> = {};

    private renderSubscription(patch: Record<string, any>): void {
        this.signalSubscription = patch || {};
        const snap = this.signalSubscription;
        const urlEl = this.input('signalSubUrl');
        if (urlEl && document.activeElement !== urlEl
                && snap.url !== undefined) urlEl.value = String(snap.url || '');
        const modeEl = this.input('signalSubMode');
        if (modeEl && document.activeElement !== modeEl
                && snap.mode !== undefined) modeEl.value = String(snap.mode || 'sse');
        const srcEl = this.input('signalSubSource');
        if (srcEl && document.activeElement !== srcEl
                && snap.source !== undefined) srcEl.value = String(snap.source || 'subscription');
        const box = this.element.querySelector('#op-signal-sub-status');
        if (!box) return;
        box.innerHTML = `<div class="desk-suite-kv">
            <span>运行 <b>${snap.running ? '运行中' : '已停止'}</b></span>
            <span>连接 <b>${snap.connected ? '已连接' : '未连接'}</b></span>
            <span>模式 <b>${esc(snap.mode || 'sse')}</b></span>
            <span>来源 <b>${esc(snap.source || 'subscription')}</b></span>
            <span>Token <b>${snap.has_token ? '已设置' : '未设置'}</b></span>
            <span>重连 <b>${esc(snap.reconnects ?? 0)}</b></span>
            <span>消息 <b>${esc(snap.messages ?? 0)}</b></span>
            <span>重复 <b>${esc(snap.duplicates ?? 0)}</b></span>
            <span>错误 <b>${esc(snap.errors ?? 0)}</b></span>
        </div>${snap.last_error ? `<div class="desk-suite-hint warn">${esc(snap.last_error)}</div>` : ''}`;
    }

    private renderPackages(patch: Record<string, any>): void {
        this.packages = patch.items || [];
        const box = this.element.querySelector('#op-pkg-list');
        if (!box) return;
        const items = this.packages as Array<Record<string, any>>;
        box.innerHTML = table(['名称', '类型', '版本', '入口', '状态', '文件', '操作'],
            items.map((row) => {
                const name = String(row.name || '');
                const enabled = !!row.enabled;
                const toggle = enabled
                    ? `<button class="desk-suite-link" data-op-pkg-action="disable" data-op-pkg-name="${esc(name)}">停用</button>`
                    : `<button class="desk-suite-link" data-op-pkg-action="enable" data-op-pkg-name="${esc(name)}">启用</button>`;
                return [
                    esc(name), esc(row.type || ''), esc(row.version || ''),
                    esc(row.entry || ''), enabled ? '启用' : '停用',
                    esc((row.files || []).length),
                    `${toggle} · <button class="desk-suite-link" data-op-pkg-action="export" data-op-pkg-name="${esc(name)}">导出</button> · <button class="desk-suite-link" data-op-pkg-action="uninstall" data-op-pkg-name="${esc(name)}">卸载</button>`,
                ];
            }), '还没有安装个人包');
    }

    private renderModules(patch: Record<string, any>): void {
        this.moduleAll = Array.isArray(patch.all_modules)
            ? patch.all_modules : [];
        const box = this.element.querySelector('#op-module-list');
        if (!box) return;
        const items = this.moduleAll as Array<Record<string, any>>;
        box.innerHTML = table(
            ['模块', '版本', '来源', 'Hash', '权限', '副作用', '状态'],
            items.map((row) => {
                const hash = String(row.sha256 || '');
                const permissions = Array.isArray(row.permissions)
                    ? (row.permissions as string[]).join(',') : '';
                const effects = Array.isArray(row.sideEffects)
                    ? (row.sideEffects as string[]).join(',') : '';
                const status = (row.enabled === false ? '停用' : '启用')
                    + (row.load_error
                        ? ` · 加载错误：${String(row.load_error)}` : '');
                return [
                    esc(row.name || ''), esc(row.version || ''),
                    esc(row.path || row.source || ''),
                    hash ? `<code>${esc(hash.slice(0, 12))}</code>` : '—',
                    esc(permissions || '默认'), esc(effects || '无'),
                    esc(status),
                ];
            }), '还没有声明式模块');
    }

    private renderIndicators(): void {
        const box = this.element.querySelector('#op-indicators');
        if (!box) return;
        const data = (this.data.indicators || {}) as Record<string, any>;
        const inst = (data.instances || {}) as Record<string, any>;
        const jobs = (data.jobs || {}) as Record<string, any>;
        const byKind = (inst.by_kind || {}) as Record<string, any>;
        const kindFilter = this.indicatorKindFilter;
        const symbolFilter = this.indicatorSymbolFilter;
        const matchKind = (value: unknown): boolean =>
            !kindFilter || String(value || '').toLowerCase().includes(kindFilter);
        const matchSymbol = (value: unknown): boolean =>
            !symbolFilter
            || String(value || '').toLowerCase().includes(symbolFilter);
        const kindRows = Object.entries(byKind)
            .filter(([kind]) => matchKind(kind))
            .map(([kind, row]: [string, any]) => [
                esc(kind), esc(row.entries ?? 0), esc(row.refs ?? 0),
                esc(row.hits ?? 0), esc(row.misses ?? 0),
                esc(`${(Number(row.hit_rate || 0) * 100).toFixed(1)}%`),
                `${num(Number(row.approx_bytes || 0) / 1024, 1)} KB`,
            ]);
        const recent = (jobs.recent || []) as Array<Record<string, any>>;
        const jobRows = recent.map((row) => [
            esc(row.id || ''), esc(row.kind || ''), esc(row.symbol || ''),
            esc(row.status || ''),
            `${esc(row.progress_current ?? 0)}/${esc(row.progress_total ?? 0)}`,
            esc(row.label || row.progress_label || ''),
        ]);
        const top = (inst.top || []) as Array<Record<string, any>>;
        const topRows = top
            .filter((row) => matchKind(row.kind) && matchSymbol(row.symbol))
            .map((row) => {
                const kind = String(row.kind || '');
                const symbol = String(row.symbol || '');
                return [
                    esc(kind), esc(symbol), esc(row.cycle ?? ''),
                    esc(row.digest || ''), esc(row.refs ?? 0),
                    `${num(Number(row.approx_bytes || 0) / 1024, 1)} KB`,
                    esc(row.age ?? 0),
                    `<button class="desk-suite-link"`
                        + ` data-op-indicators-invalidate="1"`
                        + ` data-op-kind="${esc(kind)}"`
                        + ` data-op-symbol="${esc(symbol)}">失效</button>`,
                ];
            });
        box.innerHTML = `<div class="desk-suite-form">
            <label>类型<input data-op-indicators-kind placeholder="如 ma / macd" value="${esc(this.indicatorKindFilter)}"></label>
            <label>合约<input data-op-indicators-symbol placeholder="如 rb2610" value="${esc(this.indicatorSymbolFilter)}"></label>
            <button class="desk-tool" data-op-indicators-filter>筛选</button>
        </div>
        <div class="desk-suite-kv">
            <span>实例 <b>${esc(inst.entries ?? 0)}</b></span>
            <span>引用 <b>${esc(inst.refs ?? 0)}</b></span>
            <span>命中 <b>${esc(inst.hits ?? 0)}</b></span>
            <span>未命中 <b>${esc(inst.misses ?? 0)}</b></span>
            <span>命中率 <b>${esc(`${(Number(inst.hit_rate || 0) * 100).toFixed(1)}%`)}</b></span>
            <span>估算内存 <b>${esc(`${num(Number(inst.approx_bytes || 0) / 1024, 1)} KB`)}</b></span>
            <span>任务 <b>${esc(jobs.total ?? 0)}</b></span>
            <span>运行 <b>${esc(jobs.running ?? 0)}</b></span>
            <span>排队 <b>${esc(jobs.queued ?? 0)}</b></span>
            <span>完成 <b>${esc(jobs.done ?? 0)}</b></span>
            <span>错误 <b>${esc(jobs.error ?? 0)}</b></span>
            <span>取消 <b>${esc(jobs.cancelled ?? 0)}</b></span>
        </div>
        ${table(['类型', '实例', '引用', '命中', '未命中', '命中率', '估算内存'],
            kindRows, '还没有指标实例')}
        ${table(['类型', '合约', '周期', '摘要', '引用', '估算内存', '存活(s)', ''],
            topRows, '还没有指标实例')}
        ${table(['任务', '类型', '合约', '状态', '进度', '说明'],
            jobRows, '还没有指标任务')}`;
        const kindInput = box.querySelector(
            '[data-op-indicators-kind]') as HTMLInputElement | null;
        const symbolInput = box.querySelector(
            '[data-op-indicators-symbol]') as HTMLInputElement | null;
        kindInput?.addEventListener('change', () => {
            this.indicatorKindFilter = kindInput.value.trim().toLowerCase();
            this.renderIndicators();
        });
        symbolInput?.addEventListener('change', () => {
            this.indicatorSymbolFilter = symbolInput.value.trim().toLowerCase();
            this.renderIndicators();
        });
    }

    private render(patch: Record<string, any>): void {
        const status = patch.status || {};
        const statusBox = this.element.querySelector('#op-status');
        if (statusBox) {
            statusBox.innerHTML = table(['项', '值'], Object.keys(status).map(
                (key) => [esc(key), esc(JSON.stringify(status[key]))]),
                '还没有状态');
        }
        const tokens = (patch.tokens || []) as Array<Record<string, any>>;
        const tokenBox = this.element.querySelector('#op-tokens');
        if (tokenBox) {
            tokenBox.innerHTML = table(['名称', 'Scope', '创建', '过期', '最近使用', ''],
                tokens.map((row) => [
                    esc(row.name || ''),
                    esc((row.scopes || []).join(',')), when(row.created),
                    row.expires ? when(row.expires) : '永久',
                    row.last_used ? when(row.last_used) : '—',
                    row.revoked ? '<span class="muted">已撤销</span>'
                        : `<button class="desk-suite-link" data-op-token-revoke="${esc(row.id || '')}">撤销</button>`,
                ]), '还没有 token');
        }
        this.renderVersions();
        this.renderIndicators();
    }

    private renderVersions(): void {
        const items = (this.data.versions || []) as Array<Record<string, any>>;
        const box = this.element.querySelector('#op-versions');
        if (!box) return;
        box.innerHTML = table(['版本', '说明', '时间', '大小', ''],
            items.map((row) => [
                esc(row.version || ''), esc(row.note || ''), when(row.at),
                `${num(Number(row.size || 0) / 1024, 1)} KB`,
                `<button class="desk-suite-link" data-op-version-rollback="${esc(row.version || '')}">回滚</button>`,
            ]), '还没有版本快照');
    }
}

