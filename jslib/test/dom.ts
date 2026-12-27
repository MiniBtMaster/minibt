/**
 * Minimal DOM stub for the legend / legend-menu vitest cases.
 *
 * The project uses vitest's default `node` environment (no jsdom), and the
 * legend code builds real DOM nodes. This stub implements just the surface the
 * code touches (`createElement`, `appendChild`, `classList`, listeners,
 * `getBoundingClientRect`, …) plus `window.callbackFunction` capture.
 */

export type Listener = (event: any) => void;

export class StubElement {
    tagName: string;
    children: StubElement[] = [];
    style: Record<string, string> & {
        setProperty?: (name: string, value: string) => void;
        getPropertyValue?: (name: string) => string } = {
        setProperty(this: Record<string, string>, name: string, value: string) {
            this[name] = value;
        },
        getPropertyValue(this: Record<string, string>, name: string): string {
            return String(this[name] ?? '');
        },
    };
    className = '';
    private _innerHTML = '';
    /** `<iframe srcdoc>`（占位页写到 here；`src` 走 `_attrs` ✓） */
    private _srcdoc = '';

    get srcdoc(): string { return this._srcdoc; }

    set srcdoc(value: string) {
        this._srcdoc = String(value ?? '');
        this._attrs.srcdoc = this._srcdoc;
    }

    private _text = '';
    title = '';
    type = '';
    value = '';
    readOnly = false;
    disabled = false;
    dataset: Record<string, string> = {};
    parentNode: StubElement | null = null;

    /** 和真 DOM 一样：`parentElement` = 父节点（没有就 null）✓ */
    get parentElement(): StubElement | null {
        return this.parentNode;
    }

    private _classes = new Set<string>();
    private _listeners: Record<string, Listener[]> = {};

    constructor(tag = 'div') {
        this.tagName = tag;
    }

    /** Assigning `innerHTML` clears children, like the real DOM does. */
    get innerHTML(): string { return this._innerHTML; }
    set innerHTML(value: string) {
        this._innerHTML = value;
        if (value === '') this.children = [];
    }

    /** Own text when set, otherwise concatenated children (like the DOM). */
    get textContent(): string {
        if (this._text) return this._text;
        return this.children.map((child) => child.textContent).join('');
    }
    set textContent(value: string) {
        this._text = value;
        this.children = [];
    }

    classList = {
        add: (...names: string[]) => {
            for (const name of names) this._classes.add(name);
        },
        remove: (...names: string[]) => {
            for (const name of names) this._classes.delete(name);
        },
        contains: (name: string) => this._classes.has(name),
        toggle: (name: string, on?: boolean) => {
            const next = on === undefined ? !this._classes.has(name) : on;
            if (next) this._classes.add(name); else this._classes.delete(name);
            return next;
        },
    };

    /** `element.append(a, b, …)`（设置卡片里用的是 append ✓） */
    append(...nodes: StubElement[]): void {
        for (const node of nodes) this.appendChild(node);
    }

    appendChild(child: StubElement): StubElement {
        this.children.push(child);
        child.parentNode = this;
        return child;
    }

    /** `childNodes`（会 `Array.from(node.childNodes)` 的地方要用 ✓） */
    get childNodes(): StubElement[] {
        return this.children;
    }

    /** 是否挂在文档上（沿 parentNode 走到底；没有 document 时当作已连接 ✓） */
    get isConnected(): boolean {
        let node: StubElement | null = this;
        while (node) {
            if (node.__isRoot) return true;
            node = node.parentNode;
        }
        return true;
    }

    /** 第一个子节点（PI 聊天用 `column-reverse` 插在 firstChild 前 ✓） */
    get firstChild(): StubElement | null {
        return this.children[0] || null;
    }

    /** `<select>` 的 `options`（`Array.prototype.slice.call(select.options)` ✓） */
    get options(): StubElement[] {
        return this.children;
    }

    /** `childElementCount` ✓ */
    get childElementCount(): number {
        return this.children.length;
    }

    /** `firstElementChild` / `lastElementChild` ✓ */
    get firstElementChild(): StubElement | null {
        return this.children[0] || null;
    }

    get lastElementChild(): StubElement | null {
        return this.children[this.children.length - 1] || null;
    }

    /** `nextSibling`（`KeyedList.sync` 判断要不要 insertBefore 时用 ✓） */
    get nextSibling(): StubElement | null {
        const parent = this.parentNode;
        if (!parent) return null;
        const at = parent.children.indexOf(this);
        if (at < 0) return null;
        return parent.children[at + 1] || null;
    }

    /** `parent.insertBefore(node, ref)` ✓ */
    insertBefore(node: StubElement, ref: StubElement | null): StubElement {
        const at = ref ? this.children.indexOf(ref) : -1;
        if (at >= 0) this.children.splice(at, 0, node);
        else this.children.push(node);
        node.parentNode = this;
        return node;
    }

    /** `node.replaceWith(other)`（`_finishLiveRow` 换操作区时用 ✓） */
    replaceWith(other: StubElement): void {
        const parent = this.parentNode;
        if (!parent) return;
        const at = parent.children.indexOf(this);
        if (at < 0) return;
        parent.children.splice(at, 1, other);
        other.parentNode = parent;
        this.parentNode = null;
    }

    /** `element.remove()`（设置卡片关掉时用 ✓） */
    remove(): void {
        this.parentNode?.removeChild(this);
    }

    removeChild(child: StubElement): StubElement {
        const index = this.children.indexOf(child);
        if (index >= 0) this.children.splice(index, 1);
        child.parentNode = null;
        return child;
    }

    addEventListener(name: string, fn: Listener): void {
        (this._listeners[name] ||= []).push(fn);
    }

    dispatch(name: string, event: any = {}): void {
        const event_ = { stopPropagation() {}, preventDefault() {}, ...event };
        for (const fn of this._listeners[name] || []) fn(event_);
    }

    click(): void { this.dispatch('click', {}); }

    focus(): void { /* no-op */ }

    select(): void { /* no-op */ }

    blur(): void { /* no-op */ }

    getBoundingClientRect() {
        const left = Number(this.style.left?.replace('px', '')) || 0;
        const top = Number(this.style.top?.replace('px', '')) || 0;
        return { left, top, right: left + 100, bottom: top + 20,
                 width: 100, height: 20, x: left, y: top };
    }

    contains(node: any): boolean {
        if (node === this) return true;
        return this.children.some((child) => child.contains(node));
    }

    setAttribute(): void { /* no-op */ }

    /** `iframe` 的 srcdoc / src 切换要用（策略回测页占位页 ✓） */
    private _attrs: Record<string, string> = {};

    removeAttribute(name: string): void { delete this._attrs[name]; }

    getAttribute(name: string): string | null {
        return Object.prototype.hasOwnProperty.call(this._attrs, name)
            ? this._attrs[name] : null;
    }

    /** 匹配 `.a` / `.a.b`（多个 class 同时满足）✓ */
    private _matchesClass(selector: string): boolean {
        const classes = String(selector || '').replace(/^\./, '')
            .split('.').filter(Boolean);
        if (!classes.length) return false;
        const own = (this.className || '').split(/\s+/);
        return classes.every((name) => own.includes(name));
    }

    querySelector(selector: string): StubElement | null {
        const classes = String(selector || '').replace(/^\./, '')
            .split('.').filter(Boolean);
        if (!classes.length) return null;
        const hit = (node: any): boolean => {
            if (typeof node?._matchesClass === 'function') {
                return node._matchesClass(selector);
            }
            const own = String(node?.className || '').split(/\s+/);
            return classes.every((name: string) => own.includes(name));
        };
        const walk = (node: any): StubElement | null => {
            if (hit(node)) return node;
            for (const child of node.children || []) {
                const found = walk(child);
                if (found) return found;
            }
            return null;
        };
        for (const child of this.children || []) {
            const found = walk(child);
            if (found) return found;
        }
        return null;
    }

    /** 按 class 找子节点（支持 `.a` 与 `.a.b` ✓） */
    querySelectorAll(selector: string): StubElement[] {
        const classes = String(selector || '').replace(/^\./, '')
            .split('.').filter(Boolean);
        const out: StubElement[] = [];
        const hit = (node: any): boolean => {
            if (typeof node?._matchesClass === 'function') {
                return classes.length > 0 && node._matchesClass(selector);
            }
            const own = String(node?.className || '').split(/\s+/);
            return classes.length > 0
                && classes.every((name: string) => own.includes(name));
        };
        const walk = (node: any) => {
            if (hit(node)) out.push(node);
            for (const child of node.children || []) walk(child);
        };
        for (const child of this.children || []) walk(child);
        return out as never;
    }

    get offsetWidth(): number { return 120; }
    get offsetHeight(): number { return 200; }
    get clientWidth(): number { return 400; }
    get clientHeight(): number { return 400; }
}

export interface DomStub {
    body: StubElement;
    messages: string[];
    documentElement: { clientWidth: number; clientHeight: number };
}

/** Install the stub on `globalThis`; returns capture handles. */
export function installDom(): DomStub {
    const body = new StubElement('body');
    const messages: string[] = [];
    const documentElement = { clientWidth: 800, clientHeight: 600 };
    const doc = {
        createElement: (tag: string) => new StubElement(tag),
        createDocumentFragment: () => new StubElement('fragment'),
        // 文本节点：就一个 `{nodeType: 3, data, textContent}` ✓
        createTextNode: (value: string) => ({
            nodeType: 3, data: String(value ?? ''),
            textContent: String(value ?? ''),
        }),
        createElementNS: (_ns: string, tag: string) => new StubElement(tag),
        getElementById: (_id: string) => null,
        querySelector: (_selector: string) => null,
        querySelectorAll: (_selector: string) => [],
        head: new StubElement('head'),
        body,
        documentElement,
        addEventListener: () => { /* no-op */ },
        removeEventListener: () => { /* no-op */ },
    };
    (globalThis as any).document = doc;
    const storage = new Map<string, string>();
    (globalThis as any).window = {
        callbackFunction: (message: string) => { messages.push(message); },
        innerWidth: 800,
        innerHeight: 600,
        localStorage: {
            getItem: (key: string) =>
                (storage.has(String(key)) ? storage.get(String(key))! : null),
            setItem: (key: string, value: unknown) => {
                storage.set(String(key), String(value));
            },
            removeItem: (key: string) => { storage.delete(String(key)); },
            clear: () => { storage.clear(); },
        },
        setInterval: (fn: () => void, ms?: number) =>
            (globalThis as any).setInterval(fn, ms),
        clearInterval: (id: any) => (globalThis as any).clearInterval(id),
        dispatchEvent: () => true,
        addEventListener: () => { /* no-op */ },
        removeEventListener: () => { /* no-op */ },
        // 菜单的"悬停 160ms 后收起"靠定时器 → stub 要提供
        // （转发到 globalThis，`vi.useFakeTimers()` 才能接管 ✓）
        setTimeout: (fn: () => void, ms?: number) =>
            (globalThis as any).setTimeout(fn, ms),
        clearTimeout: (id: any) => (globalThis as any).clearTimeout(id),
        requestAnimationFrame: (fn: () => void) =>
            (globalThis as any).setTimeout(fn, 0),
        cancelAnimationFrame: (id: any) => (globalThis as any).clearTimeout(id),
        // 水印（`updateChartWatermark`）会读 host 的 computed position ✓
        getComputedStyle: (node: any) => ({
            position: (node && node.style && node.style.position)
                || 'relative',
        }),
    };
    (globalThis as any).MutationObserver = class {
        observe() { /* no-op */ }
        disconnect() { /* no-op */ }
    };
    return { body, messages, documentElement };
}
