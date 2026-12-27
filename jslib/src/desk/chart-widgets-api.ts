/** 图表大控件懒加载代理：AccountDock / QuotePanel / CompareSeries 各自只
 *  在真正需要时下载对应 chunk，并把期间的调用 / 数据缓存起来 ✓ */
import type { AccountDock as AccountDockImpl } from './account-dock';
import type { AccountPayload, DockTab } from './account-dock';
import type { BookData, QuotePanel as QuotePanelImpl } from './quote-panel';
import type {
    CompareCandleStyle, ComparePayload, CompareSeries as CompareSeriesImpl,
} from './compare';
import { loadPageBundle, prefetchPageBundle } from './lazy-page';

type DockModule = typeof import('./account-dock');
type BookModule = typeof import('./quote-panel');
type CompareModule = typeof import('./compare');
type AccountDockCtor = typeof import('./account-dock').AccountDock;
type QuotePanelCtor = typeof import('./quote-panel').QuotePanel;
type CompareSeriesCtor = typeof import('./compare').CompareSeries;

declare global {
    interface Window {
        DeskChartDock?: DockModule;
        DeskChartBook?: BookModule;
        DeskChartCompare?: CompareModule;
    }
}

export function ensureChartDock(): Promise<DockModule> {
    return loadPageBundle<DockModule>(
        'chart-dock', 'desk-chart-dock.js', 'DeskChartDock');
}

export function ensureChartBook(): Promise<BookModule> {
    return loadPageBundle<BookModule>(
        'chart-book', 'desk-chart-book.js', 'DeskChartBook');
}

export function ensureChartCompare(): Promise<CompareModule> {
    return loadPageBundle<CompareModule>(
        'chart-compare', 'desk-chart-compare.js', 'DeskChartCompare');
}

export function prefetchChartDock(): void {
    prefetchPageBundle('desk-chart-dock.js');
}

export function prefetchChartBook(): void {
    prefetchPageBundle('desk-chart-book.js');
}

export function prefetchChartCompare(): void {
    prefetchPageBundle('desk-chart-compare.js');
}

/** 懒加载类代理：构造时先排队属性 / 方法调用，chunk 加载完再转发 ✓ */
function lazyClass<T extends new (...args: any[]) => any>(
    name: 'AccountDock' | 'QuotePanel' | 'CompareSeries',
): T {
    const ctor = function (this: unknown, ...args: unknown[]) {
        let real: InstanceType<T> | null = null;
        const pendingSets = new Map<PropertyKey, unknown>();
        const queue: Array<{ prop: PropertyKey; args: unknown[] }> = [];
        // ★ `element` 是真实 DOM（调用方会直接 append / classList / style）✓
        //   chunk 未加载时先给一个占位 <div>，真实实例就绪后再原位替换并把
        //   占位上的类名 / 行内样式 / 子节点迁过去（避免 Null/TypeError ✓）
        let placeholder: HTMLElement | null = null;
        // ★ 这些属性调用方会**直接当 DOM 用**（appendChild / style / classList）✓
        //   用户 2026-12-26：`_ensureEditor()` 同步 `dock.editorPane.appendChild(...)`
        //   时 dock chunk 还没加载 → 以前只给 `element` 占位，`editorPane` 落到
        //   「排队函数」→ `this.dock.editorPane.appendChild is not a function` ✗
        const domProps = new Set<PropertyKey>([
            'element', 'editorPane', 'accountPane', 'logPane', 'logList',
        ]);
        const subHolders = new Map<PropertyKey, HTMLElement>();
        const subHolderFor = (prop: PropertyKey): unknown => {
            const existing = subHolders.get(prop);
            if (existing) return existing;
            if (typeof document === 'undefined') return undefined;
            const node = document.createElement('div');
            node.setAttribute('data-desk-lazy', `${name}:${String(prop)}`);
            subHolders.set(prop, node);
            return node;
        };
        const placeholderFor = (): unknown => {
            if (placeholder) return placeholder;
            if (typeof document === 'undefined') return undefined;
            placeholder = document.createElement('div');
            placeholder.setAttribute('data-desk-lazy', name);
            return placeholder;
        };
        const swapPlaceholder = (instance: Record<PropertyKey, unknown>): void => {
            const holder = placeholder;
            if (!holder) return;
            const realEl = instance.element;
            if (!realEl || typeof (realEl as HTMLElement).classList !== 'object') return;
            const nextEl = realEl as HTMLElement;
            const holderClasses = new Set(
                String(holder.className || '').split(/\s+/).filter(Boolean));
            try {
                const list = holder.classList as unknown as Iterable<string>;
                if (typeof (list as { [Symbol.iterator]?: unknown })[Symbol.iterator]
                        === 'function') {
                    for (const cls of list) holderClasses.add(cls);
                }
            } catch { /* ignore */ }
            for (const cls of holderClasses) nextEl.classList.add(cls);
            const holderStyle = typeof holder.getAttribute === 'function'
                ? holder.getAttribute('style') : null;
            if (holderStyle) {
                try { nextEl.style.cssText = holderStyle; } catch { /* ignore */ }
            } else if (holder.style) {
                const style = holder.style as unknown as Record<string, unknown>;
                for (const key of Object.keys(style)) {
                    if (key === 'setProperty' || key === 'getPropertyValue'
                            || key === 'cssText') continue;
                    const value = style[key];
                    if (typeof value === 'string' && value) {
                        try {
                            (nextEl.style as unknown as Record<string, unknown>)[key]
                                = value;
                        } catch { /* ignore */ }
                    }
                }
            }
            const children = Array.from(
                (holder.childNodes || []) as ArrayLike<Node>);
            for (const child of children) {
                try { nextEl.appendChild(child); } catch { /* ignore */ }
            }
            if (children.length) {
                try {
                    (holder as unknown as { children?: unknown[] }).children = [];
                } catch { /* ignore */ }
            }
            const parent = holder.parentNode;
            try {
                if (typeof holder.replaceWith === 'function') holder.replaceWith(nextEl);
                else if (parent) parent.replaceChild(nextEl, holder);
            } catch { /* ignore */ }
            placeholder = null;
        };
        const ready = (): Promise<unknown> => {
            if (name === 'AccountDock') return ensureChartDock();
            if (name === 'QuotePanel') return ensureChartBook();
            return ensureChartCompare();
        };
        void ready().then((bundle) => {
            const Ctor = (bundle as unknown as Record<string, unknown>)[name];
            if (typeof Ctor !== 'function') {
                throw new Error(`图表控件 chunk 缺少 ${name}`);
            }
            const instance = new (Ctor as new (...a: unknown[]) =>
                Record<PropertyKey, unknown>)(...args);
            for (const [key, value] of pendingSets) {
                try { instance[key] = value; } catch { /* ignore */ }
            }
            swapPlaceholder(instance);
            // ★ chunk 未加载时挂到占位 DOM 上的内容（如编辑器面板）搬进真实元素 ✓
            for (const [prop, holder] of subHolders) {
                const realEl = instance[prop];
                if (!realEl
                        || typeof (realEl as HTMLElement).appendChild !== 'function') {
                    continue;
                }
                const children = Array.from(
                    (holder.childNodes || []) as ArrayLike<Node>);
                for (const child of children) {
                    try { (realEl as HTMLElement).appendChild(child); } catch { /* ignore */ }
                }
                if (children.length) {
                    try {
                        (holder as unknown as { children?: unknown[] }).children = [];
                    } catch { /* ignore */ }
                }
                try {
                    if (holder.parentNode
                            && typeof holder.replaceWith === 'function') {
                        holder.replaceWith(realEl as HTMLElement);
                    }
                } catch { /* ignore */ }
            }
            real = instance as unknown as InstanceType<T>;
            for (const item of queue.splice(0)) {
                const fn = instance[item.prop];
                if (typeof fn === 'function') {
                    (fn as (...a: unknown[]) => unknown)
                        .apply(instance, item.args);
                }
            }
        }).catch((error) => {
            console.warn('[desk] 图表控件加载失败', error);
        });
        const proxy = new Proxy({} as Record<PropertyKey, unknown>, {
            get(_target, prop) {
                if (prop === 'then' || prop === Symbol.toStringTag) return undefined;
                if (real) {
                    const value = Reflect.get(real as object, prop);
                    return typeof value === 'function' ? value.bind(real) : value;
                }
                if (prop === 'element') return placeholderFor();
                if (domProps.has(prop)) return subHolderFor(prop);
                return (...callArgs: unknown[]) => {
                    if (prop === 'leftWidth') return 0;
                    if (prop === 'clear') {
                        queue.length = 0;
                        return undefined;
                    }
                    queue.push({ prop, args: callArgs });
                    return undefined;
                };
            },
            set(_target, prop, value) {
                pendingSets.set(prop, value);
                if (real) {
                    try { Reflect.set(real as object, prop, value); } catch { /* ignore */ }
                }
                return true;
            },
        });
        return proxy as unknown as InstanceType<T>;
    };
    return ctor as unknown as T;
}

export const AccountDock =
    lazyClass<typeof AccountDockImpl>('AccountDock');
export const QuotePanel =
    lazyClass<typeof QuotePanelImpl>('QuotePanel');
export const CompareSeries =
    lazyClass<typeof CompareSeriesImpl>('CompareSeries');

export type AccountDock = AccountDockImpl;
export type QuotePanel = QuotePanelImpl;
export type CompareSeries = CompareSeriesImpl;
export type { AccountPayload, DockTab, BookData };
export type { CompareCandleStyle, ComparePayload };
export type { AccountDockCtor, QuotePanelCtor, CompareSeriesCtor };
