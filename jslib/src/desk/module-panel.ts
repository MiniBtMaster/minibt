/**
 * D6：声明式模块面板渲染（安全 Markdown / kv / table / form + 面板动作）✓
 *
 * 只使用 DOM API + textContent 构建内容，不把包里的文本当 HTML 注入；
 * 模块面板既可在命令面板里以模态打开，也可注册为独立标签页。
 */
export interface ModuleActionSpec {
    id?: string;
    label?: string;
    hint?: string;
    action?: string;
    panel?: string;
    message?: string;
    level?: string;
    command?: string;
    payload?: Record<string, unknown>;
    module?: string;
    /** 非白名单 command 需二次确认 ✓ */
    requires_confirm?: boolean;
    /** 来自表单提交（用于回写 / toast）✓ */
    from_form?: boolean;
    source_panel?: string;
}

export interface ModulePanelSpec {
    id: string;
    label?: string;
    title?: string;
    format?: string;
    module?: string;
    content?: string;
    items?: Array<{ key?: string; value?: string }>;
    columns?: string[];
    rows?: unknown[][];
    fields?: Array<Record<string, unknown>>;
    submit?: ModuleActionSpec;
    actions?: ModuleActionSpec[];
    [key: string]: unknown;
}

function makeElement(tag: string, className = ''): HTMLElement {
    const node = document.createElement(tag);
    if (className) node.className = className;
    return node;
}

function textNode(value: unknown): Node {
    return document.createTextNode(String(value ?? ''));
}


function renderInline(parent: HTMLElement, text: string): void {
    const pattern = /(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^)\s]+\))/g;
    const parts = String(text || '').split(pattern);
    for (const part of parts) {
        if (!part) continue;
        if (part.startsWith('**') && part.endsWith('**')
                && part.length > 4) {
            const strong = makeElement('strong');
            strong.textContent = part.slice(2, -2);
            parent.appendChild(strong);
            continue;
        }
        if (part.startsWith('`') && part.endsWith('`')
                && part.length > 2) {
            const code = makeElement('code');
            code.textContent = part.slice(1, -1);
            parent.appendChild(code);
            continue;
        }
        const link = part.match(/^\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)$/);
        if (link) {
            const anchor = makeElement('a', 'desk-module-link');
            anchor.textContent = link[1];
            (anchor as HTMLAnchorElement).href = link[2];
            (anchor as HTMLAnchorElement).target = '_blank';
            (anchor as HTMLAnchorElement).rel = 'noopener noreferrer';
            parent.appendChild(anchor);
            continue;
        }
        parent.appendChild(textNode(part));
    }
}

/** 轻量安全 Markdown（标题 / 列表 / 代码块 / 粗体 / 行内代码 / http(s) 链接）✓ */
export function renderMarkdown(text: string): HTMLElement {
    const root = makeElement('div', 'desk-module-markdown');
    const lines = String(text || '').replace(/\r\n?/g, '\n').split('\n');
    let index = 0;
    const isSpecial = (line: string): boolean => {
        const trimmed = line.trim();
        if (!trimmed) return true;
        if (trimmed.startsWith('```')) return true;
        if (/^#{1,6}\s+/.test(trimmed)) return true;
        if (/^(-{3,}|\*{3,})$/.test(trimmed)) return true;
        if (/^([-*]|\d+\.)\s+/.test(trimmed)) return true;
        if (/^>\s?/.test(trimmed)) return true;
        return false;
    };
    while (index < lines.length) {
        const raw = lines[index];
        const line = raw.trim();
        if (!line) {
            index += 1;
            continue;
        }
        if (line.startsWith('```')) {
            const codeLines: string[] = [];
            index += 1;
            while (index < lines.length
                    && !lines[index].trim().startsWith('```')) {
                codeLines.push(lines[index]);
                index += 1;
            }
            if (index < lines.length) index += 1;
            const pre = makeElement('pre', 'desk-module-code');
            const code = makeElement('code');
            code.textContent = codeLines.join('\n');
            pre.appendChild(code);
            root.appendChild(pre);
            continue;
        }
        const heading = line.match(/^(#{1,6})\s+(.+)$/);
        if (heading) {
            const level = Math.min(6, heading[1].length);
            const node = makeElement(`h${level}`, 'desk-module-heading');
            renderInline(node, heading[2]);
            root.appendChild(node);
            index += 1;
            continue;
        }
        if (/^(-{3,}|\*{3,})$/.test(line)) {
            root.appendChild(makeElement('hr'));
            index += 1;
            continue;
        }
        if (/^>\s?/.test(line)) {
            const quote = makeElement('blockquote', 'desk-module-quote');
            const body: string[] = [];
            while (index < lines.length
                    && /^>\s?/.test(lines[index].trim())) {
                body.push(lines[index].trim().replace(/^>\s?/, ''));
                index += 1;
            }
            renderInline(quote, body.join(' '));
            root.appendChild(quote);
            continue;
        }
        const listMatch = line.match(/^([-*]|\d+\.)\s+/);
        if (listMatch) {
            const ordered = /^\d+\.$/.test(listMatch[1]);
            const list = makeElement(ordered ? 'ol' : 'ul', 'desk-module-list');
            while (index < lines.length) {
                const itemLine = lines[index].trim();
                const itemMatch = itemLine.match(/^([-*]|\d+\.)\s+(.*)$/);
                if (!itemMatch) break;
                const itemOrdered = /^\d+\.$/.test(itemMatch[1]);
                if (itemOrdered !== ordered) break;
                const li = makeElement('li');
                renderInline(li, itemMatch[2]);
                list.appendChild(li);
                index += 1;
            }
            root.appendChild(list);
            continue;
        }
        const paragraph: string[] = [];
        while (index < lines.length && !isSpecial(lines[index])) {
            paragraph.push(lines[index].trim());
            index += 1;
        }
        if (!paragraph.length) {
            paragraph.push(line);
            index += 1;
        }
        const p = makeElement('p', 'desk-module-paragraph');
        renderInline(p, paragraph.join(' '));
        root.appendChild(p);
    }
    return root;
}

const TEMPLATE_KEY_RE = /^[A-Za-z][A-Za-z0-9_]{0,40}$/;
const TEMPLATE_RE = /\{\{\s*([^{}]+?)\s*\}\}/g;

function applyTemplateString(template: string,
                             values: Record<string, unknown>): unknown {
    const whole = template.match(/^\{\{\s*([^{}]+?)\s*\}\}$/);
    if (whole && TEMPLATE_KEY_RE.test(whole[1])) {
        return Object.prototype.hasOwnProperty.call(values, whole[1])
            ? values[whole[1]] : '';
    }
    return template.replace(TEMPLATE_RE, (_all, rawKey) => {
        const key = String(rawKey || '').trim();
        if (!TEMPLATE_KEY_RE.test(key)) return _all;
        return String(values[key] ?? '');
    });
}

function resolvePayloadTemplates(value: unknown,
                                 values: Record<string, unknown>,
                                 depth = 0): unknown {
    if (depth > 8) return value;
    if (typeof value === 'string') return applyTemplateString(value, values);
    if (Array.isArray(value)) {
        return value.map((item) =>
            resolvePayloadTemplates(item, values, depth + 1));
    }
    if (value && typeof value === 'object') {
        const out: Record<string, unknown> = {};
        for (const [key, item] of
                Object.entries(value as Record<string, unknown>)) {
            out[key] = resolvePayloadTemplates(item, values, depth + 1);
        }
        return out;
    }
    return value;
}

function resolveActionTemplates(action: ModuleActionSpec,
                                values: Record<string, unknown>):
        ModuleActionSpec {
    const resolved: ModuleActionSpec = { ...action };
    if (resolved.payload && typeof resolved.payload === 'object') {
        resolved.payload = resolvePayloadTemplates(
            resolved.payload, values) as Record<string, unknown>;
    }
    if (typeof resolved.message === 'string') {
        resolved.message = String(applyTemplateString(
            resolved.message, values) ?? '');
    }
    return resolved;
}

function formStorage(): Storage | null {
    try {
        if (typeof window !== 'undefined' && window.localStorage) {
            return window.localStorage;
        }
    } catch {
        /* localStorage 不可用（隐私模式 / 测试）时静默跳过 ✓ */
    }
    return null;
}

function formStorageKey(panel: ModulePanelSpec): string {
    const moduleName = String(panel?.module || 'default');
    const panelId = String(panel?.id || 'form');
    return `minibt.module.form.${encodeURIComponent(moduleName)}.`
        + encodeURIComponent(panelId);
}

function readStoredValues(key: string): Record<string, unknown> {
    const storage = formStorage();
    if (!storage || !key) return {};
    try {
        const raw = storage.getItem(key);
        if (!raw) return {};
        const parsed = JSON.parse(raw);
        return parsed && typeof parsed === 'object' && !Array.isArray(parsed)
            ? parsed as Record<string, unknown> : {};
    } catch {
        return {};
    }
}

function writeStoredValues(key: string,
                           values: Record<string, unknown>): void {
    const storage = formStorage();
    if (!storage || !key) return;
    try {
        storage.setItem(key, JSON.stringify(values));
    } catch {
        /* 容量 / 权限错误不影响提交 ✓ */
    }
}

function renderForm(panel: ModulePanelSpec,
                    onAction?: (action: ModuleActionSpec) => void,
                    onValues?: (getter: () => Record<string, unknown>) => void)
        : HTMLElement {
    const form = makeElement('div', 'desk-module-form');
    const fields = Array.isArray(panel.fields) ? panel.fields : [];
    const inputs: Array<{
        name: string; type: string; input: HTMLElement;
        row: HTMLElement; field: Record<string, unknown>;
    }> = [];
    for (const field of fields) {
        const name = String(field?.name || '');
        if (!name) continue;
        const type = String(field?.type || 'text');
        const row = makeElement('label', 'desk-module-form-row');
        const label = makeElement('span', 'desk-module-form-label');
        label.textContent = String(field?.label || name);
        row.appendChild(label);
        let input: HTMLElement;
        if (type === 'select') {
            const select = makeElement('select') as HTMLSelectElement;
            select.className = 'desk-module-form-input';
            select.setAttribute('data-module-field', name);
            for (const option of (Array.isArray(field?.options)
                ? field.options as Array<Record<string, unknown>> : [])) {
                const node = document.createElement('option') as HTMLOptionElement;
                node.value = String(option?.value ?? '');
                node.textContent = String(option?.label ?? option?.value ?? '');
                select.appendChild(node);
            }
            if (field?.default !== undefined) {
                select.value = String(field.default);
            }
            input = select;
        } else if (type === 'textarea') {
            const area = makeElement('textarea',
                'desk-module-form-input') as HTMLTextAreaElement;
            area.setAttribute('data-module-field', name);
            area.value = String(field?.default ?? '');
            if (field?.placeholder) area.placeholder = String(field.placeholder);
            input = area;
        } else {
            const box = makeElement('input',
                'desk-module-form-input') as HTMLInputElement;
            box.type = type === 'checkbox' ? 'checkbox'
                : (type === 'number' ? 'number'
                    : (type === 'password' ? 'password' : 'text'));
            box.setAttribute('data-module-field', name);
            if (type === 'checkbox') {
                box.checked = !!field?.default;
            } else if (field?.default !== undefined) {
                box.value = String(field.default);
            }
            if (field?.placeholder) box.placeholder = String(field.placeholder);
            input = box;
        }
        if (field?.required) row.classList.add('required');
        row.appendChild(input);
        if (field?.help !== undefined && field?.help !== null
                && String(field.help) !== '') {
            const help = makeElement('span', 'desk-module-form-help');
            help.textContent = String(field.help);
            row.appendChild(help);
        }
        form.appendChild(row);
        inputs.push({ name, type, input, row, field });
    }
    const readValue = (item: typeof inputs[number]): unknown => {
        const target = item.input as { value?: string; checked?: boolean };
        if (item.type === 'checkbox') return !!target.checked;
        if (item.type === 'number') {
            const number = Number(target.value);
            return Number.isFinite(number)
                && String(target.value ?? '') !== ''
                ? number : (target.value ?? '');
        }
        return String(target.value ?? '');
    };
    const currentValues = (): Record<string, unknown> => {
        const values: Record<string, unknown> = {};
        for (const item of inputs) values[item.name] = readValue(item);
        return values;
    };
    const applyValues = (values: Record<string, unknown>): void => {
        for (const item of inputs) {
            if (!Object.prototype.hasOwnProperty.call(values, item.name)) {
                continue;
            }
            const value = values[item.name];
            const target = item.input as HTMLInputElement;
            if (item.type === 'checkbox') {
                target.checked = !!value;
            } else {
                target.value = value === undefined || value === null
                    ? '' : String(value);
            }
        }
    };
    const isPersistable = (item: typeof inputs[number]): boolean => {
        if (item.field.secret || item.type === 'password') return false;
        if (item.field.remember === false) return false;
        if (item.field.remember === true) return true;
        return !!panel?.remember;
    };
    const defaultValues = currentValues();
    const rememberPanel = !!panel?.remember;
    const hasFieldOptIn = inputs.some((item) => item.field.remember === true);
    const storageKey = (rememberPanel || hasFieldOptIn)
        ? formStorageKey(panel) : '';
    if (storageKey) {
        const rawSaved = readStoredValues(storageKey);
        const saved: Record<string, unknown> = {};
        for (const item of inputs) {
            if (!isPersistable(item)) continue;
            if (Object.prototype.hasOwnProperty.call(rawSaved, item.name)) {
                saved[item.name] = rawSaved[item.name];
            }
        }
        applyValues(saved);
    }
    const matchesCondition = (condition: unknown,
                              values: Record<string, unknown>): boolean => {
        if (!condition || typeof condition !== 'object') return true;
        const spec = condition as Record<string, unknown>;
        const target = String(spec.field || '');
        if (!target) return true;
        const actual = values[target];
        const same = (expected: unknown): boolean => {
            if (typeof expected === 'boolean') {
                return Boolean(actual) === expected;
            }
            if (typeof expected === 'number') {
                return Number(actual) === expected;
            }
            return String(actual ?? '') === String(expected ?? '');
        };
        if (Array.isArray(spec.in)) {
            return (spec.in as unknown[]).some(same);
        }
        if ('equals' in spec) return same(spec.equals);
        if ('not_equals' in spec) return !same(spec.not_equals);
        return true;
    };
    const isVisible = (item: typeof inputs[number],
                       values: Record<string, unknown>): boolean =>
        matchesCondition(item.field.show_if, values);
    const isDisabled = (item: typeof inputs[number],
                        values: Record<string, unknown>): boolean => {
        const condition = item.field.disabled_if;
        if (!condition || typeof condition !== 'object') return false;
        return matchesCondition(condition, values);
    };
    const isRequired = (item: typeof inputs[number],
                        values: Record<string, unknown>): boolean => {
        if (item.field.required) return true;
        const condition = item.field.required_if;
        if (!condition || typeof condition !== 'object') return false;
        return matchesCondition(condition, values);
    };
    const syncVisibility = (): void => {
        const values = currentValues();
        for (const item of inputs) {
            const visible = isVisible(item, values);
            const disabled = isDisabled(item, values);
            item.row.style.display = visible ? '' : 'none';
            (item.input as HTMLInputElement).disabled = disabled;
            if (!visible || disabled) item.input.classList.remove('invalid');
        }
    };
    const persist = (): void => {
        if (!storageKey) return;
        const values = currentValues();
        const clean: Record<string, unknown> = {};
        for (const item of inputs) {
            if (isPersistable(item)) clean[item.name] = values[item.name];
        }
        writeStoredValues(storageKey, clean);
    };
    for (const item of inputs) {
        item.input.addEventListener('input', syncVisibility);
        item.input.addEventListener('change', () => {
            syncVisibility();
            persist();
        });
    }
    syncVisibility();
    onValues?.(currentValues);
    if (storageKey) {
        const reset = makeElement('button',
            'desk-book-btn plain desk-module-form-reset');
        (reset as HTMLButtonElement).type = 'button';
        reset.textContent = '清空已记住';
        reset.title = '恢复表单默认值并清除本面板记住的值';
        reset.addEventListener('click', () => {
            applyValues(defaultValues);
            syncVisibility();
            const storage = formStorage();
            if (storage) {
                try {
                    storage.removeItem(storageKey);
                } catch {
                    /* ignore */
                }
            }
        });
        form.appendChild(reset);
    }
    const submit = makeElement('button', 'desk-book-btn flat desk-module-submit');
    (submit as HTMLButtonElement).type = 'button';
    submit.textContent = '提交';
    submit.addEventListener('click', () => {
        const allValues = currentValues();
        persist();
        const values: Record<string, unknown> = {};
        const issues: string[] = [];
        for (const item of inputs) {
            if (!isVisible(item, allValues)
                    || isDisabled(item, allValues)) {
                item.input.classList.remove('invalid');
                continue;
            }
            const meta = item.field;
            const label = String(meta?.label || item.name);
            const value = readValue(item);
            values[item.name] = value;
            item.input.classList.remove('invalid');
            if (isRequired(item, allValues) && (value === ''
                    || value === undefined || value === null)) {
                issues.push(`${label} 为必填`);
                item.input.classList.add('invalid');
                continue;
            }
            if (item.type === 'number' && value !== ''
                    && value !== undefined && value !== null) {
                if (typeof value !== 'number') {
                    issues.push(`${label} 必须是数字`);
                    item.input.classList.add('invalid');
                } else {
                    if (meta.integer && !Number.isInteger(value)) {
                        issues.push(`${label} 必须是整数`);
                        item.input.classList.add('invalid');
                    }
                    if (typeof meta.step === 'number' && meta.step > 0) {
                        const base = typeof meta.min === 'number' ? meta.min : 0;
                        const ratio = (value - base) / meta.step;
                        if (Math.abs(ratio - Math.round(ratio)) > 1e-9) {
                            issues.push(`${label} 必须是 ${meta.step} 的倍数`);
                            item.input.classList.add('invalid');
                        }
                    }
                    if (typeof meta.min === 'number' && value < meta.min) {
                        issues.push(`${label} 不能小于 ${meta.min}`);
                        item.input.classList.add('invalid');
                    }
                    if (typeof meta.max === 'number' && value > meta.max) {
                        issues.push(`${label} 不能大于 ${meta.max}`);
                        item.input.classList.add('invalid');
                    }
                    if (typeof meta.min_field === 'string') {
                        const target = allValues[meta.min_field];
                        if (typeof target === 'number' && value < target) {
                            issues.push(`${label} 不能小于 ${meta.min_field}`);
                            item.input.classList.add('invalid');
                        }
                    }
                    if (typeof meta.max_field === 'string') {
                        const target = allValues[meta.max_field];
                        if (typeof target === 'number' && value > target) {
                            issues.push(`${label} 不能大于 ${meta.max_field}`);
                            item.input.classList.add('invalid');
                        }
                    }
                }
            } else if (typeof value === 'string') {
                if (typeof meta.min_length === 'number'
                        && value.length < meta.min_length) {
                    issues.push(`${label} 至少 ${meta.min_length} 个字符`);
                    item.input.classList.add('invalid');
                }
                if (typeof meta.max_length === 'number'
                        && value.length > meta.max_length) {
                    issues.push(`${label} 最多 ${meta.max_length} 个字符`);
                    item.input.classList.add('invalid');
                }
                if (typeof meta.pattern === 'string' && meta.pattern) {
                    let ok = true;
                    try {
                        ok = new RegExp(meta.pattern).test(value);
                    } catch {
                        ok = true;
                    }
                    if (!ok) {
                        issues.push(`${label} 格式不匹配`);
                        item.input.classList.add('invalid');
                    }
                }
            }
        }
        if (issues.length) {
            const warn = form.querySelector('.desk-module-form-error');
            if (warn) warn.remove();
            const error = makeElement('div',
                'desk-module-form-error desk-module-result warn');
            error.textContent = `请检查：${issues.join('；')}`;
            form.appendChild(error);
            return;
        }
        const action = resolveActionTemplates(panel.submit || {}, allValues);
        const payload = {
            ...((action.payload && typeof action.payload === 'object')
                ? action.payload : {}),
            ...values,
        };
        onAction?.({ ...action, payload, from_form: true });
    });
    form.appendChild(submit);
    return form;
}

/** 构建声明式面板正文（模态 / 独立页签共用）✓ */
export function buildModulePanelBody(
    panel: ModulePanelSpec,
    onAction?: (action: ModuleActionSpec) => void,
): HTMLElement {
    const body = makeElement('div', 'desk-module-body');
    const format = String(panel?.format || 'text');
    let readFormValues: () => Record<string, unknown> = () => ({});
    if (format === 'markdown') {
        body.appendChild(renderMarkdown(String(panel?.content || '')));
    } else if (format === 'kv') {
        for (const item of (Array.isArray(panel?.items) ? panel.items : [])) {
            const row = makeElement('div', 'desk-module-kv-row');
            const key = makeElement('span', 'k');
            key.textContent = String(item?.key ?? '');
            const value = makeElement('span', 'v');
            value.textContent = String(item?.value ?? '');
            row.appendChild(key);
            row.appendChild(value);
            body.appendChild(row);
        }
    } else if (format === 'table') {
        const table = makeElement('table', 'desk-module-table');
        const thead = makeElement('thead');
        const headRow = makeElement('tr');
        for (const col of (Array.isArray(panel?.columns)
            ? panel.columns : [])) {
            const th = makeElement('th');
            th.textContent = String(col ?? '');
            headRow.appendChild(th);
        }
        thead.appendChild(headRow);
        table.appendChild(thead);
        const tbody = makeElement('tbody');
        for (const row of (Array.isArray(panel?.rows) ? panel.rows : [])) {
            const tr = makeElement('tr');
            for (const cell of (Array.isArray(row) ? row : [])) {
                const td = makeElement('td');
                td.textContent = String(cell ?? '');
                tr.appendChild(td);
            }
            tbody.appendChild(tr);
        }
        table.appendChild(tbody);
        body.appendChild(table);
    } else if (format === 'form') {
        body.appendChild(renderForm(panel, onAction,
            (getter) => { readFormValues = getter; }));
    } else {
        const pre = makeElement('pre', 'desk-module-text');
        pre.textContent = String(panel?.content || '');
        body.appendChild(pre);
    }
    const actions = Array.isArray(panel?.actions) ? panel.actions : [];
    if (actions.length) {
        const row = makeElement('div', 'desk-module-actions');
        for (const action of actions) {
            const button = makeElement('button',
                'desk-book-btn plain desk-module-action');
            (button as HTMLButtonElement).type = 'button';
            button.textContent = String(action?.label || action?.id || '动作');
            button.addEventListener('click', () => {
                onAction?.({
                    ...resolveActionTemplates(action, readFormValues()),
                    module: panel.module,
                });
            });
            row.appendChild(button);
        }
        body.appendChild(row);
    }
    return body;
}

export class ModulePanelPage {
    public readonly element: HTMLDivElement;
    private panel: ModulePanelSpec;
    private readonly onAction?: (action: ModuleActionSpec) => void;
    private readonly head: HTMLDivElement;
    private readonly bodyHost: HTMLDivElement;
    private lastResult: { message: string; level: string } | null = null;

    constructor(options: {
        theme?: 'light' | 'dark';
        panel: ModulePanelSpec;
        onAction?: (action: ModuleActionSpec) => void;
    }) {
        this.panel = options.panel;
        this.onAction = options.onAction;
        this.element = document.createElement('div');
        this.element.className = 'desk-module-page';
        this.head = document.createElement('div');
        this.head.className = 'desk-module-page-head';
        this.bodyHost = document.createElement('div');
        this.bodyHost.className = 'desk-module-page-body';
        this.element.appendChild(this.head);
        this.element.appendChild(this.bodyHost);
        this.setSpec(this.panel);
        this.applyTheme(options.theme || 'dark');
    }

    setSpec(panel: ModulePanelSpec): void {
        this.panel = panel || { id: '' };
        while (this.head.firstChild) {
            this.head.removeChild(this.head.firstChild);
        }
        while (this.bodyHost.firstChild) {
            this.bodyHost.removeChild(this.bodyHost.firstChild);
        }
        const title = document.createElement('div');
        title.className = 'desk-module-page-title';
        const moduleName = String(this.panel.module || '');
        title.textContent = String(this.panel.title || this.panel.label
            || this.panel.id || '模块面板')
            + (moduleName ? ` · ${moduleName}` : '');
        this.head.appendChild(title);
        this.bodyHost.appendChild(buildModulePanelBody(
            this.panel,
            (action) => this.onAction?.({
                ...action, module: action.module || moduleName,
                source_panel: String(this.panel.id || ''),
            }),
        ));
        if (this.lastResult) this._renderResult();
    }

    /** 表单提交 / 后端刷新后的结果回写 ✓ */
    showResult(message: string, level = 'info'): void {
        this.lastResult = {
            message: String(message ?? ''),
            level: String(level || 'info'),
        };
        this._renderResult();
    }

    clearResult(): void {
        this.lastResult = null;
        const node = this.bodyHost.querySelector('.desk-module-result');
        if (node) node.remove();
    }

    private _renderResult(): void {
        const old = this.bodyHost.querySelector('.desk-module-result');
        if (old) old.remove();
        if (!this.lastResult) return;
        const node = document.createElement('div');
        node.className = `desk-module-result ${this.lastResult.level}`;
        node.textContent = this.lastResult.message;
        this.bodyHost.appendChild(node);
    }

    applyTheme(theme: 'light' | 'dark'): void {
        this.element.setAttribute('data-desk-theme', String(theme || 'dark'));
    }

    setTheme(theme: 'light' | 'dark'): void {
        this.applyTheme(theme);
    }

    show(): void {
        this.element.style.display = '';
    }

    hide(): void {
        this.element.style.display = 'none';
    }

    destroy(): void {
        this.element.remove();
    }
}
