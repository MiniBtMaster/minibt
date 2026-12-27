/**
 * 筛选器（S1）：报价字段条件筛选 + 结果表 + 预设 + 导出 + 双击看盘。
 *
 * 前端只收集条件 / 展示结果；字段目录、条件校验、筛选与排序都由
 * `minibt.desk.screener` / `commands_screener.py` 完成。
 */
import { themeMode } from './theme-mode';
import { getAppLanguage } from './app-language';
import { registerUiEnBundle } from './ui-i18n-client';
import { SCREENER_EN, screenerT, screenerErrorT } from './i18n/screener-dict';

registerUiEnBundle(SCREENER_EN);

export interface ScreenerPageOptions {
    theme: string;
    onCommand: (cmd: string, payload?: unknown) => void;
    onOpenChart?: (symbol: string, name?: string) => void;
    onToast?: (level: string, text: string) => void;
    /** 把筛选结果回填到行情热力图 ✓ */
    onSendToHeatmap?: (symbols: string[],
                       spec?: Record<string, unknown>) => void;
    /** 从行情报价「高级筛选」/ 热力图分组带入的范围 ✓ */
    initialFilter?: {market?: string; type?: string; exchange?: string;
                     symbols?: string[]};
    /** 从热力图「重跑筛选」带入的条件 ✓ */
    initialSpec?: Record<string, any>;
    /** 跑完后自动回填热力图 ✓ */
    autorun?: boolean;
}

interface FieldMeta {
    key: string;
    label: string;
    type: 'number' | 'text';
    digits?: number;
    history?: boolean;
}

interface FieldGroup {
    key: string;
    label: string;
    fields: string[];
}

interface OperatorMeta {
    key: string;
    label: string;
    types: string[];
    arity: number;
}

interface Condition {
    field: string;
    op: string;
    value: string;
    value2: string;
}

interface PresetItem {
    id: string;
    name: string;
    spec: Record<string, any>;
    updated_at?: string;
}

function esc(value: unknown): string {
    return String(value ?? '').replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    }[ch] as string));
}

function fmtNum(value: unknown, digits = 3): string {
    if (value === null || value === undefined || value === '') return '—';
    const parsed = Number(value);
    if (!Number.isFinite(parsed)) return '—';
    return parsed.toLocaleString(undefined, {
        minimumFractionDigits: 0, maximumFractionDigits: digits,
    });
}

export class ScreenerPage {
    public readonly element: HTMLDivElement;
    private readonly options: ScreenerPageOptions;
    private fields: FieldMeta[] = [];
    private fieldGroups: FieldGroup[] = [];
    private operators: OperatorMeta[] = [];
    private universes: Array<{key: string; label: string}> = [];
    private exchanges: Array<{key: string; label: string}> = [];
    private presets: PresetItem[] = [];
    private conditions: Condition[] = [];
    private universe = 'all';
    private exchange = '';
    private match: 'and' | 'or' = 'and';
    private sortField = 'chg_pct';
    private sortDesc = true;
    private limit = 200;
    private presetId = '';
    private presetName = '';
    private result: Record<string, any> | null = null;
    private statusText = screenerT('加载字段…');
    private fieldsLoaded = false;
    private mode: 'conditions' | 'formula' | 'script' = 'conditions';
    private formula = '';
    private script = '';
    private scriptTimeout = 5;
    private columns: string[] = [];
    private cycle = 60;
    private activeJobId = 0;
    private seedSymbols: string[] = [];
    private autoBackfill = false;
    private autoBackfillSpec: Record<string, unknown> | null = null;

    constructor(options: ScreenerPageOptions) {
        this.options = options;
        this.element = document.createElement('div');
        this.element.className = `desk-suite-page desk-suite-screener `
            + `theme-${themeMode(options.theme)}`;
        this._applySeed(options.initialFilter);
        if (options.initialSpec) {
            this._applySpecRecord(options.initialSpec);
            this.autoBackfill = options.autorun === true;
            this.autoBackfillSpec = this._spec();
            if (Array.isArray(options.initialSpec.symbols)) {
                this.seedSymbols = options.initialSpec.symbols
                    .map(String).filter(Boolean).slice(0, 3000);
            }
        } else {
            this.autoBackfill = options.autorun === true;
        }
        this.element.innerHTML = this._skeleton();
        this.element.addEventListener('click', (event) => this._onClick(event));
        this.element.addEventListener('change', (event) => this._onChange(event));
        this.element.addEventListener('input', (event) => this._onInput(event));
        this.element.addEventListener('dblclick', (event) => {
            const row = (event.target as HTMLElement).closest<HTMLElement>(
                'tr[data-symbol]');
            if (row) this._openRow(String(row.dataset.symbol || ''),
                String(row.dataset.name || ''));
        });
        this.options.onCommand('screener', {action: 'fields'});
    }

    /** 从行情报价带入范围（页面已存在时也可调用）✓
     *  ``autorun`` = 带入条件后立刻重跑并回填热力图（热力图「重跑筛选」）
     */
    applyQuoteFilter(filter: {market?: string; type?: string;
                              exchange?: string; symbols?: string[];
                              spec?: Record<string, any>;
                              autorun?: boolean} = {}): void {
        this._applySeed(filter);
        if (filter?.spec && typeof filter.spec === 'object') {
            this._applySpecRecord(filter.spec);
        }
        if (filter?.autorun) {
            this.autoBackfill = true;
            this.autoBackfillSpec = this._spec();
        }
        if (this.fieldsLoaded) {
            this._fillSelects();
            this._renderStatus();
            if (filter?.autorun) this._run();
        }
    }

    private _applySeed(filter: {market?: string; type?: string;
                                exchange?: string; symbols?: string[]} = {}): void {
        const market = String(filter?.market || '').toLowerCase();
        const type = String(filter?.type || '').toUpperCase();
        if (market === 'futures' || market === 'stocks' || market === 'crypto') {
            this.universe = market;
        } else if (type === 'STOCK') {
            this.universe = 'stocks';
        } else if (type.startsWith('CRYPTO')) {
            this.universe = 'crypto';
        } else if (type) {
            this.universe = 'futures';
        }
        if (filter?.exchange) {
            this.exchange = String(filter.exchange).toUpperCase();
        }
        if (Array.isArray(filter?.symbols)) {
            this.seedSymbols = filter.symbols
                .map(String).filter(Boolean).slice(0, 3000);
        }
    }

    private _skeleton(): string {
        const t = screenerT;
        return `
        <div class="desk-suite-head">
            <div>
                <h2>${t('筛选器')}</h2>
                <p class="desk-muted">${t('报价 + 历史字段筛选（S1 / S2）：条件或公式 → 运行筛选；历史字段自动后台扫描，可取消。')}</p>
            </div>
            <div class="desk-suite-actions">
                <span class="desk-suite-hint" id="scr-status">${t('加载字段…')}</span>
            </div>
        </div>
        <div class="desk-screener-grid">
            <section class="desk-suite-card desk-screener-card">
                <h3>${t('筛选条件')}</h3>
                <div class="desk-suite-form desk-screener-form">
                    <label>${t('范围')}<select id="scr-universe"></select></label>
                    <label>${t('交易所')}<select id="scr-exchange"></select></label>
                    <label>${t('模式')}<select id="scr-mode">
                        <option value="conditions">${t('条件')}</option>
                        <option value="formula">${t('公式')}</option>
                        <option value="script">${t('脚本')}</option>
                    </select></label>
                    <label>${t('条件关系')}<select id="scr-match">
                        <option value="and">${t('全部满足（AND）')}</option>
                        <option value="or">${t('任一满足（OR）')}</option>
                    </select></label>
                </div>
                <div data-scr-panel="conditions">
                    <div id="scr-conditions"></div>
                    <div class="desk-suite-buttons">
                        <button class="desk-tool" data-scr="add-cond">${t('＋ 添加条件')}</button>
                        <button class="desk-tool" data-scr="clear">${t('清空条件')}</button>
                    </div>
                </div>
                <div data-scr-panel="formula" style="display:none">
                    <div class="desk-screener-formula">
                        <label>${t('公式')}<textarea id="scr-formula" rows="3"
                            placeholder="pct &gt; 0 and volume &gt; 1e6&#10;ma5 &gt; ma20 and rsi14 &lt; 70"></textarea></label>
                    </div>
                    <div class="desk-suite-hint">
                        ${t('示例：pct > 0 and volume > 1e6 · ma5 > ma20 and rsi14 < 70 · ret20 > 5 and vol_ratio5 > 1.5；函数：abs / round / min / max / contains / isnan。')}
                    </div>
                    <div data-scr-panel="script" style="display:none">
                        <div class="desk-screener-formula">
                            <label>${t('脚本')}<textarea id="scr-script" rows="4"
                                placeholder="def screen(m):&#10;    return (m.get(&quot;chg_pct&quot;) or 0) &gt; 0 and (m.get(&quot;volume&quot;) or 0) &gt; 1e6"></textarea></label>
                        </div>
                        <div class="desk-suite-form desk-screener-form">
                            <label>${t('脚本超时(秒)')}<input id="scr-script-timeout"
                                type="number" min="0.2" max="30" step="0.5"
                                value="5"></label>
                        </div>
                        <div class="desk-suite-hint">
                            ${t('也支持 SCREEN = "pct > 0 and volume > 1e6"；screen(m) 在隔离子进程运行：禁止 import / 文件 / 网络 / 属性访问，超时自动终止。')}
                        </div>
                    </div>
                <div class="desk-suite-buttons">
                    <button class="desk-tool primary" data-scr="run">${t('运行筛选')}</button>
                    <button class="desk-tool" data-scr="cancel">${t('取消')}</button>
                </div>
                <div class="desk-suite-form desk-screener-form">
                    <label>${t('排序字段')}<select id="scr-sort-field"></select></label>
                    <label>${t('排序方向')}<select id="scr-sort-desc">
                        <option value="1">${t('降序')}</option>
                        <option value="0">${t('升序')}</option>
                    </select></label>
                    <label>${t('返回上限')}<input id="scr-limit" type="number"
                        min="1" max="2000" value="200"></label>
                    <label>${t('历史周期(秒)')}<input id="scr-cycle" type="number"
                        min="1" value="60"></label>
                </div>
                <div class="desk-suite-hint" id="scr-hint">
                    ${t('条件留空会跳过；缺失字段不参与匹配（不会当作 0）。 公式 / 脚本中的 ma5 / ret20 / vol_ratio5 / rsi14 会自动触发后台历史扫描。')}
                </div>
                <details class="desk-screener-fields">
                    <summary>${t('字段目录')}</summary>
                    <div id="scr-fields" class="desk-screener-fields-list"></div>
                </details>
                <div class="desk-screener-preset">
                    <h3>${t('预设')}</h3>
                    <div class="desk-suite-form desk-screener-form">
                        <label>${t('已有预设')}<select id="scr-preset"></select></label>
                        <label>${t('预设名称')}<input id="scr-preset-name" type="text"
                            placeholder="${t('例如：涨幅 > 2% 且放量')}"></label>
                    </div>
                    <div class="desk-suite-buttons">
                        <button class="desk-tool primary"
                            data-scr="save-preset">${t('保存预设')}</button>
                        <button class="desk-tool danger"
                            data-scr="delete-preset">${t('删除预设')}</button>
                    </div>
                </div>
            </section>
            <section class="desk-suite-card desk-screener-card desk-screener-results">
                <h3>${t('筛选结果')} <span class="desk-muted" id="scr-count">—</span></h3>
                <div class="desk-suite-buttons">
                    <button class="desk-tool" data-scr="export">${t('导出 CSV')}</button>
                    <button class="desk-tool" data-scr="to-heatmap">${t('回填热力图')}</button>
                    <button class="desk-tool" data-scr="open-first">${t('打开首个')}</button>
                </div>
                <details class="desk-screener-columns">
                    <summary>${t('结果列配置')}</summary>
                    <div id="scr-columns" class="desk-screener-columns-list"></div>
                </details>
                <div class="desk-suite-hint" id="scr-warn"></div>
                <div class="desk-suite-hint" id="scr-progress"></div>
                <div id="scr-result" class="desk-suite-table-wrap"></div>
            </section>
        </div>`;
    }

    /** 后端 `screener` / `screener_progress` 补丁（字段 / 结果 / 进度 / 预设）✓ */
    apply(patch: Record<string, any>): void {
        if (patch.type === 'screener_progress') {
            const jobId = Number(patch.job_id) || 0;
            if (this.activeJobId && jobId && jobId !== this.activeJobId) {
                return;
            }
            this._renderProgress(patch);
            if (patch.finished) this.activeJobId = 0;
            return;
        }
        if (patch.type !== 'screener') return;
        const cmd = String(patch.cmd || '');
        const result = (patch.result || {}) as Record<string, any>;
        if (result.error) {
            this.activeJobId = 0;
            this.autoBackfill = false;
            this.statusText = screenerT('失败：{v1}', { v1: screenerErrorT(String(result.error)) });
            this._renderStatus();
            return;
        }
        if (cmd === 'screener_fields' || cmd === 'screener_presets') {
            if (!this.fieldsLoaded && result.defaults) {
                const mode = String(result.defaults.mode || 'conditions');
                this.mode = mode === 'formula' ? 'formula'
                    : (mode === 'script' ? 'script' : 'conditions');
                this.formula = String(result.defaults.formula || '');
                this.script = String(result.defaults.script || '');
                const timeout = Number(result.defaults.script_timeout);
                if (timeout) this.scriptTimeout = timeout;
                if (Array.isArray(result.defaults.columns)) {
                    this.columns = result.defaults.columns.map(String);
                }
                const cycle = Number(result.defaults.cycle);
                if (cycle) this.cycle = cycle;
            }
            if (Array.isArray(result.fields)) {
                this.fields = result.fields as FieldMeta[];
            }
            if (Array.isArray(result.field_groups)) {
                this.fieldGroups = result.field_groups as FieldGroup[];
            }
            if (Array.isArray(result.operators)) {
                this.operators = result.operators as OperatorMeta[];
            }
            if (Array.isArray(result.universes)) {
                this.universes = result.universes as Array<{
                    key: string; label: string}>;
            }
            if (Array.isArray(result.exchanges)) {
                this.exchanges = result.exchanges as Array<{
                    key: string; label: string}>;
            }
            if (Array.isArray(result.presets)) {
                this.presets = result.presets as PresetItem[];
            }
            if (!this.conditions.length) {
                const defaults = result.defaults?.conditions;
                this.conditions = Array.isArray(defaults)
                    ? defaults.map((item: Record<string, any>) => ({
                        field: String(item.field || 'chg_pct'),
                        op: String(item.op || 'gt'),
                        value: String(item.value ?? ''),
                        value2: String(item.value2 ?? ''),
                    }))
                    : [{field: 'chg_pct', op: 'gt', value: '0', value2: ''}];
            }
            if (result.defaults) {
                const sort = result.defaults.sort || {};
                if (sort.field) this.sortField = String(sort.field);
                if (typeof sort.desc === 'boolean') this.sortDesc = sort.desc;
                if (Number(result.defaults.limit)) {
                    this.limit = Number(result.defaults.limit);
                }
            }
            this.fieldsLoaded = true;
            this._fillSelects();
            this._renderConditions();
            this._renderPresets();
            this._renderResult();
            this._renderStatus();
            if (cmd === 'screener_fields') this._run();
            return;
        }
        if (cmd === 'screener_run') {
            if (result.started) {
                const total = Number(result.n_total) || 0;
                this.activeJobId = Number(result.job_id) || 0;
                this.statusText = screenerT('历史扫描中… 0 / {v1}', { v1: total });
                this._renderStatus();
                this._renderProgress({
                    done: 0, total, matched: 0, phase: '历史扫描',
                    finished: false,
                });
                return;
            }
            this.activeJobId = 0;
            this.result = result;
            const warnings = (result.warnings || []) as unknown[];
            const warnEl = this.element.querySelector('#scr-warn');
            if (warnEl) {
                const separator = getAppLanguage() === 'en' ? '; ' : '；';
                warnEl.textContent = warnings
                    .map((item) => screenerT(String(item))).join(separator);
            }
            this.statusText = screenerT('命中 {v1} / {v2} 条（返回 {v3}）', {
                v1: Number(result.n_matched) || 0,
                v2: Number(result.n_total) || 0,
                v3: Number(result.n_returned) || 0,
            });
            this._renderResult();
            this._renderStatus();
            if (this.autoBackfill) {
                this.autoBackfill = false;
                const rows = (result.rows || []) as Array<Record<string, any>>;
                const symbols = rows.map((row) => String(row.symbol || ''))
                    .filter(Boolean);
                if (symbols.length) {
                    this.options.onSendToHeatmap?.(
                        symbols, this.autoBackfillSpec || this._spec());
                }
            }
            return;
        }
        if (cmd === 'screener_cancel') {
            if (result.cancelling) {
                this.statusText = screenerT('正在取消后台扫描…');
                const box = this.element.querySelector('#scr-progress');
                if (box) box.textContent = screenerT('正在取消后台扫描…');
            } else {
                this.statusText = screenerT('没有正在运行的后台扫描');
            }
            this._renderStatus();
            return;
        }
        if (cmd === 'screener_export') {
            const csv = String(result.csv || '');
            if (csv) {
                this.options.onCommand('export_csv', {
                    name: String(result.filename || 'screener.csv'), text: csv,
                });
                this.statusText = screenerT('已导出 {v1} 行', { v1: Number(result.n) || 0 });
                this._renderStatus();
            }
            return;
        }
        if (cmd === 'screener_save' || cmd === 'screener_delete') {
            if (Array.isArray(result.items)) {
                this.presets = result.items as PresetItem[];
            }
            if (cmd === 'screener_save' && result.item) {
                const item = result.item as PresetItem;
                this.presetId = String(item.id || '');
                this.presetName = String(item.name || '');
                this.statusText = screenerT('预设已保存：{v1}', { v1: this.presetName });
            } else {
                this.presetId = '';
                this.statusText = screenerT('预设已删除');
            }
            this._renderPresets();
            this._renderStatus();
        }
    }

    private _applySpecRecord(spec: Record<string, any>): void {
        const mode = String(spec.mode || 'conditions');
        this.mode = mode === 'formula' ? 'formula'
            : (mode === 'script' ? 'script' : 'conditions');
        this.universe = String(spec.universe || this.universe || 'all');
        this.exchange = String(spec.exchange || '').toUpperCase();
        this.match = String(spec.match || 'and') === 'or' ? 'or' : 'and';
        this.limit = Math.max(1, Number(spec.limit) || 200);
        this.cycle = Math.max(1, Number(spec.cycle) || 60);
        this.columns = Array.isArray(spec.columns)
            ? spec.columns.map(String) : [];
        this.formula = String(spec.formula || '');
        this.script = String(spec.script || '');
        this.scriptTimeout = Math.max(0.2, Math.min(30,
            Number(spec.script_timeout) || 5));
        const sort = (spec.sort || {}) as Record<string, any>;
        if (sort.field) this.sortField = String(sort.field);
        if (typeof sort.desc === 'boolean') this.sortDesc = sort.desc;
        const conditions = Array.isArray(spec.conditions)
            ? spec.conditions : [];
        this.conditions = conditions
            .filter((cond: unknown) => cond && typeof cond === 'object')
            .map((cond: Record<string, any>) => ({
                field: String(cond.field || 'chg_pct'),
                op: String(cond.op || 'gt'),
                value: String(cond.value ?? ''),
                value2: String(cond.value2 ?? ''),
            }));
        if (!this.conditions.length && this.mode === 'conditions') {
            this.conditions = [{field: 'chg_pct', op: 'gt',
                value: '0', value2: ''}];
        }
        if (Array.isArray(spec.symbols)) {
            this.seedSymbols = spec.symbols
                .map(String).filter(Boolean).slice(0, 3000);
        }
    }

    private _fieldMeta(key: string): FieldMeta | null {
        return this.fields.find((item) => item.key === key) || null;
    }

    private _opsFor(field: string): OperatorMeta[] {
        const meta = this._fieldMeta(field);
        const type = meta?.type || 'number';
        return this.operators.filter((op) => (op.types || []).includes(type));
    }

    private _defaultOp(field: string): string {
        const ops = this._opsFor(field);
        if (!ops.length) return 'gt';
        return ops.some((op) => op.key === 'gt') ? 'gt' : ops[0].key;
    }

    private _fillSelects(): void {
        const universe = this.element.querySelector<HTMLSelectElement>(
            '#scr-universe');
        if (universe) {
            if (!this.universes.length) this.universes = [
                {key: 'all', label: '全部行情缓存'},
                {key: 'futures', label: '期货'},
                {key: 'stocks', label: '股票'},
                {key: 'crypto', label: '加密货币'},
                {key: 'filter', label: '当前报价范围'},
                {key: 'watch', label: '自选 / 收藏'},
            ];
            if (!this.universes.some((item) => item.key === this.universe)) {
                this.universe = this.universes[0]?.key || 'all';
            }
            universe.innerHTML = this.universes.map((item) =>
                `<option value="${esc(item.key)}"${
                    item.key === this.universe ? ' selected' : ''}>${
                    esc(screenerT(item.label))}</option>`).join('');
        }
        const exchange = this.element.querySelector<HTMLSelectElement>(
            '#scr-exchange');
        if (exchange) {
            const items = [{key: '', label: screenerT('全部交易所')}, ...this.exchanges];
            if (!items.some((item) => item.key === this.exchange)) {
                this.exchange = '';
            }
            exchange.innerHTML = items.map((item) =>
                `<option value="${esc(item.key)}"${
                    item.key === this.exchange ? ' selected' : ''}>${
                    esc(screenerT(item.label))}</option>`).join('');
        }
        const match = this.element.querySelector<HTMLSelectElement>(
            '#scr-match');
        if (match) match.value = this.match;
        const sortField = this.element.querySelector<HTMLSelectElement>(
            '#scr-sort-field');
        if (sortField) {
            const fields = this.fields.length
                ? this.fields : [{key: 'chg_pct', label: '涨跌幅%', type: 'number'}];
            if (!fields.some((item) => item.key === this.sortField)) {
                this.sortField = fields[0].key;
            }
            sortField.innerHTML = fields.map((item) =>
                `<option value="${esc(item.key)}"${
                    item.key === this.sortField ? ' selected' : ''}>${
                    esc(screenerT(item.label))}</option>`).join('');
        }
        const sortDesc = this.element.querySelector<HTMLSelectElement>(
            '#scr-sort-desc');
        if (sortDesc) sortDesc.value = this.sortDesc ? '1' : '0';
        const limit = this.element.querySelector<HTMLInputElement>('#scr-limit');
        if (limit) limit.value = String(this.limit);
        const formula = this.element.querySelector<HTMLTextAreaElement>(
            '#scr-formula');
        if (formula && document.activeElement !== formula) {
            formula.value = this.formula;
        }
        const cycle = this.element.querySelector<HTMLInputElement>('#scr-cycle');
        if (cycle && document.activeElement !== cycle) {
            cycle.value = String(this.cycle);
        }
        const script = this.element.querySelector<HTMLTextAreaElement>(
            '#scr-script');
        if (script && document.activeElement !== script) {
            script.value = this.script;
        }
        const scriptTimeout = this.element.querySelector<HTMLInputElement>(
            '#scr-script-timeout');
        if (scriptTimeout && document.activeElement !== scriptTimeout) {
            scriptTimeout.value = String(this.scriptTimeout);
        }
        this._syncMode();
        this._renderColumns();
        this._renderFieldCatalog();
        this._renderPresets();
    }

    private _groupFields(): FieldGroup[] {
        if (this.fieldGroups.length) return this.fieldGroups;
        return [
            {key: 'quote', label: screenerT('报价字段'),
                fields: this.fields.filter((item) => !item.history)
                    .map((item) => item.key)},
            {key: 'history', label: screenerT('历史字段'),
                fields: this.fields.filter((item) => item.history)
                    .map((item) => item.key)},
        ];
    }

    private _autoHistoryKeys(): Set<string> {
        const out = new Set<string>();
        if (this.sortField) out.add(this.sortField);
        const text = `${this.formula}\n${this.script}\n${
            this.conditions.map((item) => item.field).join('\n')}`;
        for (const meta of this.fields) {
            if (!meta.history) continue;
            const pattern = new RegExp(`\\b${meta.key}\\b`);
            if (pattern.test(text)) out.add(meta.key);
        }
        return out;
    }

    private _renderColumns(): void {
        const host = this.element.querySelector('#scr-columns');
        if (!host) return;
        if (!this.fields.length) {
            host.innerHTML = `<div class="desk-suite-hint">${esc(screenerT('加载字段…'))}</div>`;
            return;
        }
        const explicit = this.columns.length > 0;
        const selected = new Set(this.columns);
        const autoHistory = this._autoHistoryKeys();
        const metaMap = new Map(this.fields.map((item) => [item.key, item]));
        host.innerHTML = this._groupFields().map((group) => {
            const boxes = (group.fields || []).map((key) => {
                const meta = metaMap.get(key);
                if (!meta) return '';
                const fixed = key === 'symbol';
                const checked = fixed || (explicit ? selected.has(key)
                    : (!meta.history || autoHistory.has(key)
                        || key === this.sortField));
                return `<label class="desk-screener-col-item">
                    <input type="checkbox" data-scr-column="${esc(key)}"${
                        checked ? ' checked' : ''}${
                        fixed ? ' disabled' : ''}>${esc(screenerT(meta.label))}</label>`;
            }).join('');
            return `<div class="desk-screener-col-group"><b>${
                esc(screenerT(group.label))}</b><div class="desk-screener-col-items">${
                boxes}</div></div>`;
        }).join('');
    }

    private _renderFieldCatalog(): void {
        const host = this.element.querySelector('#scr-fields');
        if (!host) return;
        if (!this.fields.length) {
            host.innerHTML = `<div class="desk-suite-hint">${esc(screenerT('加载字段…'))}</div>`;
            return;
        }
        const metaMap = new Map(this.fields.map((item) => [item.key, item]));
        host.innerHTML = this._groupFields().map((group) => {
            const items = (group.fields || []).map((key) => {
                const meta = metaMap.get(key);
                if (!meta) return '';
                return `<span class="desk-screener-field-chip" title="${
                    esc(key)}">${esc(screenerT(meta.label))} <code>${esc(key)}</code></span>`;
            }).join('');
            return `<div class="desk-screener-field-group"><b>${
                esc(screenerT(group.label))}</b><div class="desk-screener-field-items">${
                items}</div></div>`;
        }).join('');
    }

    /** 条件 / 公式面板切换 + 模式 / 周期控件回填 ✓ */
    private _syncMode(): void {
        const mode = this.element.querySelector<HTMLSelectElement>('#scr-mode');
        if (mode) mode.value = this.mode;
        this.element.querySelectorAll<HTMLElement>('[data-scr-panel]')
            .forEach((panel) => {
                panel.style.display = panel.dataset.scrPanel === this.mode
                    ? '' : 'none';
            });
    }

    private _renderProgress(data: Record<string, any>): void {
        const box = this.element.querySelector('#scr-progress');
        if (!box) return;
        const done = Number(data.done) || 0;
        const total = Number(data.total) || 0;
        const matched = Number(data.matched) || 0;
        const phase = screenerT(String(data.phase || '历史扫描'));
        if (data.finished) {
            box.textContent = screenerT('{v1}完成：{v2} / {v3}（命中 {v4}）', {
                v1: phase, v2: done, v3: total, v4: matched,
            });
            return;
        }
        const pct = total > 0
            ? Math.min(100, Math.round(done / total * 100)) : 0;
        box.textContent = screenerT('{v1}中… {v2} / {v3}（{v4}%，命中 {v5}）', {
            v1: phase, v2: done, v3: total, v4: pct, v5: matched,
        });
    }

    private _renderConditions(): void {
        const host = this.element.querySelector('#scr-conditions');
        if (!host) return;
        if (!this.conditions.length) {
            host.innerHTML = `<div class="desk-suite-hint">${esc(screenerT('没有条件：返回范围内全部合约。'))}</div>`;
            return;
        }
        const fields = this.fields.length ? this.fields : [
            {key: 'chg_pct', label: screenerT('涨跌幅%'), type: 'number'},
        ];
        host.innerHTML = `<div class="desk-screener-conds">${
            this.conditions.map((cond, index) => {
                const meta = this._fieldMeta(cond.field)
                    || fields.find((item) => item.key === cond.field)
                    || fields[0];
                const ops = this._opsFor(meta.key);
                const opItems = ops.length ? ops : [{
                    key: 'gt', label: '>', types: ['number'], arity: 1,
                }];
                if (!opItems.some((item) => item.key === cond.op)) {
                    cond.op = opItems[0].key;
                }
                const opMeta = opItems.find((item) => item.key === cond.op);
                const numeric = meta.type === 'number';
                const inputType = numeric ? 'number' : 'text';
                const between = cond.op === 'between';
                return `<div class="desk-screener-cond" data-cond-row="${index}">
                    <select data-cond-index="${index}" data-cond-part="field">${
                        fields.map((item) =>
                            `<option value="${esc(item.key)}"${
                                item.key === meta.key ? ' selected' : ''}>${
                                esc(screenerT(item.label))}</option>`).join('')}</select>
                    <select data-cond-index="${index}" data-cond-part="op">${
                        opItems.map((item) =>
                            `<option value="${esc(item.key)}"${
                                item.key === cond.op ? ' selected' : ''}>${
                                esc(screenerT(item.label))}</option>`).join('')}</select>
                    <input type="${inputType}" step="any"
                        data-cond-index="${index}" data-cond-part="value"
                        value="${esc(cond.value)}"
                        placeholder="${esc(between ? screenerT('下限')
                            : (numeric ? screenerT('数值') : screenerT('文本')))}">
                    ${between ? `<input type="number" step="any"
                        data-cond-index="${index}" data-cond-part="value2"
                        value="${esc(cond.value2)}" placeholder="${esc(screenerT('上限'))}">` : ''}
                    <button class="desk-tool" data-scr="remove-cond"
                        data-cond-index="${index}" title="${esc(screenerT('删除条件'))}">✕</button>
                    <span class="desk-muted desk-screener-cond-type">${
                        esc(screenerT(opMeta?.label || ''))}</span>
                </div>`;
            }).join('')}</div>`;
    }

    private _renderPresets(): void {
        const select = this.element.querySelector<HTMLSelectElement>(
            '#scr-preset');
        if (select) {
            select.innerHTML = `<option value="">${esc(screenerT('（新预设）'))}</option>`
                + this.presets.map((item) =>
                    `<option value="${esc(item.id)}"${
                        item.id === this.presetId ? ' selected' : ''}>${
                        esc(item.name)}</option>`).join('');
            if (!this.presetId) select.value = '';
        }
        const nameInput = this.element.querySelector<HTMLInputElement>(
            '#scr-preset-name');
        if (nameInput && document.activeElement !== nameInput) {
            nameInput.value = this.presetName;
        }
    }

    private _renderResult(): void {
        const host = this.element.querySelector('#scr-result');
        const count = this.element.querySelector('#scr-count');
        if (!host) return;
        const result = this.result;
        if (!result || !Array.isArray(result.rows)) {
            host.innerHTML = `<div class="desk-suite-empty">${esc(screenerT('还没有筛选结果；点击「运行筛选」。'))}</div>`;
            if (count) count.textContent = '—';
            return;
        }
        const rows = result.rows as Array<Record<string, any>>;
        const fields = (Array.isArray(result.fields) ? result.fields
            : this.fields) as FieldMeta[];
        if (count) {
            count.textContent = screenerT('{v1} 命中 / {v2} 总', {
                v1: Number(result.n_matched) || 0,
                v2: Number(result.n_total) || 0,
            });
        }
        if (!rows.length) {
            host.innerHTML = `<div class="desk-suite-empty">${esc(screenerT('没有命中的合约（检查条件或范围）。'))}</div>`;
            return;
        }
        const head = fields.map((item) => {
            const active = item.key === this.sortField;
            const arrow = active ? (this.sortDesc ? ' ▼' : ' ▲') : '';
            return `<th data-sort="${esc(item.key)}" class="scr-sortable${
                active ? ' on' : ''}">${esc(screenerT(item.label))}${arrow}</th>`;
        }).join('');
        const body = rows.map((row) => {
            const cells = fields.map((item) => {
                const value = row[item.key];
                if (item.type === 'number') {
                    return `<td>${esc(fmtNum(value, item.digits ?? 3))}</td>`;
                }
                return `<td>${esc(value ?? '')}</td>`;
            }).join('');
            return `<tr data-symbol="${esc(row.symbol || '')}"
                data-name="${esc(row.name || '')}">${cells}
                <td><button class="desk-suite-link"
                    data-scr-open="${esc(row.symbol || '')}"
                    data-row-name="${esc(row.name || '')}">${esc(screenerT('看盘'))}</button></td></tr>`;
        }).join('');
        host.innerHTML = `<table class="desk-suite-table desk-screener-table">
            <thead><tr>${head}<th>${esc(screenerT('操作'))}</th></tr></thead>
            <tbody>${body}</tbody></table>`;
    }

    private _renderStatus(): void {
        const box = this.element.querySelector('#scr-status');
        if (box) box.textContent = this.statusText;
    }

    private _spec(): Record<string, any> {
        const base = {
            universe: this.universe,
            exchange: this.exchange,
            match: this.match,
            sort: {field: this.sortField, desc: this.sortDesc},
            limit: this.limit,
            cycle: this.cycle,
            columns: [...this.columns],
        };
        if (this.mode === 'script') {
            return {
                ...base,
                ...(this.seedSymbols.length
                    ? {symbols: [...this.seedSymbols]} : {}),
                mode: 'script',
                script: this.script.trim(),
                script_timeout: this.scriptTimeout,
                formula: '',
                conditions: [],
            };
        }
        if (this.mode === 'formula') {
            return {
                ...base,
                ...(this.seedSymbols.length
                    ? {symbols: [...this.seedSymbols]} : {}),
                mode: 'formula',
                formula: this.formula.trim(),
                conditions: [],
            };
        }
        const conditions = this.conditions
            .filter((cond) => {
                if (!cond.field || !cond.op) return false;
                if (cond.op === 'between') {
                    return String(cond.value).trim() !== ''
                        && String(cond.value2).trim() !== '';
                }
                return String(cond.value).trim() !== '';
            })
            .map((cond) => ({
                field: cond.field, op: cond.op, value: cond.value,
                ...(cond.op === 'between' ? {value2: cond.value2} : {}),
            }));
        return {
            ...base,
            ...(this.seedSymbols.length
                ? {symbols: [...this.seedSymbols]} : {}),
            mode: 'conditions',
            formula: '',
            conditions,
        };
    }

    private _run(): void {
        this.statusText = screenerT('筛选中…');
        this._renderStatus();
        const progress = this.element.querySelector('#scr-progress');
        if (progress) progress.textContent = '';
        const warn = this.element.querySelector('#scr-warn');
        if (warn) warn.textContent = '';
        this.options.onCommand('screener', {
            action: 'run', ...this._spec(),
        });
    }

    private _savePreset(): void {
        const name = this.presetName.trim()
            || this.presets.find((item) => item.id === this.presetId)?.name
            || screenerT('筛选预设');
        this.statusText = screenerT('保存预设…');
        this._renderStatus();
        this.options.onCommand('screener', {
            action: 'save',
            ...(this.presetId ? {id: this.presetId} : {}),
            name, spec: this._spec(),
        });
    }

    private _deletePreset(): void {
        if (!this.presetId) {
            this.options.onToast?.('warning', screenerT('先选择一个已有预设'));
            return;
        }
        this.options.onCommand('screener', {
            action: 'delete', id: this.presetId,
        });
    }

    private _loadPreset(id: string): void {
        const item = this.presets.find((entry) => entry.id === id);
        if (!item) {
            this.presetId = '';
            this.presetName = '';
            this._renderPresets();
            return;
        }
        const spec = item.spec || {};
        this.presetId = item.id;
        this.presetName = item.name;
        this.universe = String(spec.universe || 'all');
        this.exchange = String(spec.exchange || '');
        this.match = String(spec.match || 'and') === 'or' ? 'or' : 'and';
        const mode = String(spec.mode || 'conditions');
        this.mode = mode === 'formula' ? 'formula'
            : (mode === 'script' ? 'script' : 'conditions');
        this.formula = String(spec.formula || '');
        this.script = String(spec.script || '');
        this.scriptTimeout = Math.max(0.2, Math.min(30,
            Number(spec.script_timeout) || 5));
        this.columns = Array.isArray(spec.columns)
            ? spec.columns.map(String) : [];
        this.cycle = Math.max(1, Number(spec.cycle) || 60);
        const sort = (spec.sort || {}) as Record<string, any>;
        this.sortField = String(sort.field || 'chg_pct');
        this.sortDesc = sort.desc !== false;
        this.limit = Number(spec.limit) || 200;
        const conditions = Array.isArray(spec.conditions) ? spec.conditions : [];
        this.conditions = conditions
            .filter((cond: unknown) => cond && typeof cond === 'object')
            .map((cond: Record<string, any>) => ({
                field: String(cond.field || 'chg_pct'),
                op: String(cond.op || 'gt'),
                value: String(cond.value ?? ''),
                value2: String(cond.value2 ?? ''),
            }));
        this._fillSelects();
        this._renderConditions();
        this._renderPresets();
        this.statusText = screenerT('已载入预设：{v1}', { v1: item.name });
        this._renderStatus();
    }

    private _onClick(event: MouseEvent): void {
        const target = event.target as HTMLElement;
        const open = target.closest<HTMLElement>('[data-scr-open]');
        if (open) {
            this._openRow(String(open.dataset.scrOpen || ''),
                String(open.dataset.rowName || ''));
            return;
        }
        const sort = target.closest<HTMLElement>('th[data-sort]');
        if (sort) {
            const field = String(sort.dataset.sort || '');
            if (!field) return;
            if (this.sortField === field) {
                this.sortDesc = !this.sortDesc;
            } else {
                this.sortField = field;
                this.sortDesc = true;
            }
            this._sortLocal();
            const sortSelect = this.element.querySelector<HTMLSelectElement>(
                '#scr-sort-field');
            if (sortSelect) sortSelect.value = this.sortField;
            const descSelect = this.element.querySelector<HTMLSelectElement>(
                '#scr-sort-desc');
            if (descSelect) descSelect.value = this.sortDesc ? '1' : '0';
            this._renderResult();
            return;
        }
        const button = target.closest<HTMLElement>('[data-scr]');
        if (!button) return;
        const action = String(button.dataset.scr || '');
        if (action === 'add-cond') {
            const field = this.fields.find((item) => item.key === 'chg_pct')
                ? 'chg_pct' : (this.fields[0]?.key || 'symbol');
            this.conditions.push({
                field, op: this._defaultOp(field), value: '', value2: '',
            });
            this._renderConditions();
        } else if (action === 'remove-cond') {
            const index = Number(button.dataset.condIndex ?? -1);
            if (index >= 0 && index < this.conditions.length) {
                this.conditions.splice(index, 1);
                this._renderConditions();
            }
        } else if (action === 'clear') {
            this.conditions = [];
            this._renderConditions();
        } else if (action === 'run') {
            this._run();
        } else if (action === 'cancel') {
            this.options.onCommand('screener', {action: 'cancel'});
        } else if (action === 'export') {
            const fields = (this.result?.fields || this.fields) as FieldMeta[];
            this.options.onCommand('screener', {
                action: 'export',
                fields: fields.map((item) => item.key),
                filename: `screener_${new Date().toISOString().slice(0, 19)
                    .replace(/[:T]/g, '-')}.csv`,
            });
        } else if (action === 'to-heatmap') {
            const rows = (this.result?.rows || []) as Array<Record<string, any>>;
            const symbols = rows.map((row) => String(row.symbol || ''))
                .filter(Boolean);
            if (!symbols.length) {
                this.options.onToast?.('warning', screenerT('筛选结果为空，无法回填热力图'));
                return;
            }
            this.options.onSendToHeatmap?.(symbols, this._spec());
            this.options.onToast?.('success',
                screenerT('已把 {v1} 个筛选结果回填到热力图', { v1: symbols.length }));
        } else if (action === 'open-first') {
            const rows = (this.result?.rows || []) as Array<Record<string, any>>;
            if (rows.length) {
                this._openRow(String(rows[0].symbol || ''),
                    String(rows[0].name || ''));
            }
        } else if (action === 'save-preset') {
            this._savePreset();
        } else if (action === 'delete-preset') {
            this._deletePreset();
        }
    }

    private _onChange(event: Event): void {
        const target = event.target as HTMLInputElement | HTMLSelectElement;
        const condIndex = Number(target.dataset.condIndex ?? -1);
        const condPart = String(target.dataset.condPart || '');
        if (condIndex >= 0 && condPart && this.conditions[condIndex]) {
            const cond = this.conditions[condIndex];
            if (condPart === 'field') {
                cond.field = target.value;
                cond.op = this._defaultOp(cond.field);
                cond.value = '';
                cond.value2 = '';
                this._renderConditions();
                return;
            }
            if (condPart === 'op') {
                cond.op = target.value;
                this._renderConditions();
                return;
            }
            if (condPart === 'value') cond.value = target.value;
            if (condPart === 'value2') cond.value2 = target.value;
            return;
        }
        if (target.id === 'scr-universe') {
            this.universe = target.value;
        } else if (target.id === 'scr-exchange') {
            this.exchange = target.value;
        } else if (target.id === 'scr-match') {
            this.match = target.value === 'or' ? 'or' : 'and';
        } else if (target.id === 'scr-mode') {
            const nextMode = target.value;
            this.mode = nextMode === 'formula' ? 'formula'
                : (nextMode === 'script' ? 'script' : 'conditions');
            this._syncMode();
            this._renderColumns();
        } else if (target.id === 'scr-formula') {
            this.formula = target.value;
        } else if (target.id === 'scr-script') {
            this.script = target.value;
        } else if (target.id === 'scr-script-timeout') {
            this.scriptTimeout = Math.max(0.2, Math.min(30,
                Number(target.value) || 5));
        } else if (target.id === 'scr-cycle') {
            this.cycle = Math.max(1, Number(target.value) || 60);
        } else if (target.dataset.scrColumn) {
            const keys = Array.from(this.element.querySelectorAll<HTMLInputElement>(
                '#scr-columns input[data-scr-column]'))
                .filter((box) => box.checked)
                .map((box) => String(box.dataset.scrColumn || ''));
            if (!keys.includes('symbol')) keys.unshift('symbol');
            this.columns = keys;
            this._renderColumns();
        } else if (target.id === 'scr-sort-field') {
            this.sortField = target.value;
            this._sortLocal();
            this._renderResult();
        } else if (target.id === 'scr-sort-desc') {
            this.sortDesc = target.value === '1';
            this._sortLocal();
            this._renderResult();
        } else if (target.id === 'scr-limit') {
            this.limit = Math.max(1, Math.min(2000,
                Number(target.value) || 200));
        } else if (target.id === 'scr-preset') {
            this._loadPreset(target.value);
        } else if (target.id === 'scr-preset-name') {
            this.presetName = target.value;
        }
    }

    private _onInput(event: Event): void {
        const target = event.target as HTMLInputElement;
        const condIndex = Number(target.dataset.condIndex ?? -1);
        const condPart = String(target.dataset.condPart || '');
        if (condIndex >= 0 && condPart && this.conditions[condIndex]) {
            this.conditions[condIndex][condPart === 'value2' ? 'value2' : 'value']
                = target.value;
            return;
        }
        if (target.id === 'scr-preset-name') this.presetName = target.value;
        if (target.id === 'scr-limit') {
            this.limit = Math.max(1, Math.min(2000,
                Number(target.value) || 200));
        }
        if (target.id === 'scr-formula') this.formula = target.value;
        if (target.id === 'scr-script') this.script = target.value;
        if (target.id === 'scr-script-timeout') {
            this.scriptTimeout = Math.max(0.2, Math.min(30,
                Number(target.value) || 5));
        }
        if (target.id === 'scr-cycle') {
            this.cycle = Math.max(1, Number(target.value) || 60);
        }
    }

    private _openRow(symbol: string, name: string): void {
        if (!symbol) return;
        this.options.onOpenChart?.(symbol, name || undefined);
    }

    private _sortLocal(): void {
        const rows = (this.result?.rows || []) as Array<Record<string, any>>;
        if (!rows.length) return;
        const meta = this._fieldMeta(this.sortField);
        const numeric = (meta?.type || 'number') === 'number';
        const present: Array<Record<string, any>> = [];
        const missing: Array<Record<string, any>> = [];
        for (const row of rows) {
            const value = row[this.sortField];
            if (numeric) {
                if (value === null || value === undefined || value === ''
                        || !Number.isFinite(Number(value))) {
                    missing.push(row);
                } else {
                    present.push(row);
                }
            } else if (String(value ?? '').trim() === '') {
                missing.push(row);
            } else {
                present.push(row);
            }
        }
        present.sort((left, right) => {
            if (numeric) {
                return Number(left[this.sortField])
                    - Number(right[this.sortField]);
            }
            return String(left[this.sortField] ?? '')
                .localeCompare(String(right[this.sortField] ?? ''));
        });
        if (this.sortDesc) present.reverse();
        missing.sort((left, right) => String(left.symbol ?? '')
            .localeCompare(String(right.symbol ?? '')));
        this.result = {...(this.result || {}), rows: [...present, ...missing]};
    }

    /** 页面显隐（app.activate 会调）：切回来必须恢复显示，否则空白 ✓ */
    show(): void {
        this.element.style.display = '';
    }

    hide(): void {
        this.element.style.display = 'none';
    }
}
