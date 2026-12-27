/**
 * 图表低频对话框懒加载代理（desk-chart-dialogs.js）✓
 *
 * `AlertDialog` / `IndicatorPicker` / `TemplatePicker` / `SymbolSearch` 体积
 * ~110KB（源码），但只有用户点开对应对话框 / 搜索框才会用到。核心包只保留
 * 这个轻量代理：构造时立即返回一个 Proxy，先排队属性赋值 / 方法调用；真实
 * chunk 加载完成后在同一个代理上回放，调用方无需改动 ✓
 *
 * 预取：`prefetchChartDialogs()` 只挂 `<link rel=prefetch>`（不执行脚本）。
 */
import { loadPageBundle, prefetchPageBundle } from './lazy-page';

interface DialogBundle {
    AlertDialog?: new (...args: any[]) => any;
    IndicatorPicker?: new (...args: any[]) => any;
    TemplatePicker?: new (...args: any[]) => any;
    SymbolSearch?: new (...args: any[]) => any;
    KeyboardSprite?: new (...args: any[]) => any;
    openIndicatorParams?: (...args: any[]) => void;
}

declare global {
    interface Window {
        DeskChartDialogs?: DialogBundle;
    }
}

function loadChartDialogs(): Promise<DialogBundle> {
    return loadPageBundle<DialogBundle>(
        'chart-dialogs', 'desk-chart-dialogs.js', 'DeskChartDialogs');
}

/** 显式预加载对话框 chunk（策略实验室等调用方用：构造前等它就绪 ✓） */
export function ensureChartDialogs(): Promise<DialogBundle> {
    return loadChartDialogs();
}

/** 对话框 chunk 是否已就绪（已挂到 window.DeskChartDialogs）✓ */
export function chartDialogsLoaded(): boolean {
    if (typeof window === 'undefined') return false;
    const bundle = (window as unknown as { DeskChartDialogs?: DialogBundle })
        .DeskChartDialogs;
    return !!(bundle && (bundle.IndicatorPicker || bundle.AlertDialog
        || bundle.TemplatePicker || bundle.SymbolSearch
        || bundle.KeyboardSprite));
}

const METHOD_NAMES: Record<string, Set<string>> = {
    AlertDialog: new Set([
        'open', 'close', 'setSymbol', 'setDecimals', 'setPrice', 'setEditing',
        'setCross', 'setItems', 'setAlert', 'setAction', 'setQty',
        'setMessage', 'setLine', 'setExpireSeconds', 'setNotifyChannels',
        'setRepeat', 'setExtraConditions', 'setTheme',
    ]),
    IndicatorPicker: new Set([
        'open', 'close', 'setCollapsed', 'setFavorites', 'setGroups',
        'setInfo', 'setItems', 'setOverlayFilter', 'setSection', 'setTheme',
        'toggleGroup', 'restoreState', 'restoreScroll', 'restoreTreeScroll',
        'revealKey',
    ]),
    TemplatePicker: new Set([
        'open', 'close', 'setTemplates', 'setTheme',
    ]),
    SymbolSearch: new Set([
        'appendItems', 'close', 'destroy', 'open', 'refresh', 'setDisplay',
        'setHint', 'setItems', 'setMarket', 'setMarkets', 'setPlaceholder',
        'setResults', 'setTheme',
    ]),
    // ★ 键盘精灵（空格键）：首次按空格才加载 ✓
    KeyboardSprite: new Set([
        'open', 'close', 'setResults',
    ]),
};

/** 代理构造器：真实类加载前把属性赋值 / 方法调用排队；加载后按序回放 ✓ */
function lazyDialogClass(
    className: keyof typeof METHOD_NAMES,
): new (...args: any[]) => any {
    const methods = METHOD_NAMES[className];
    const Ctor: any = function (this: any, ...args: any[]) {
        let real: any = null;
        const ops: Array<(target: any) => void> = [];
        // ★ `element`：调用方会直接 querySelector / append；chunk 未到时
        //   先给一个占位 <div>，真实实例就绪后原位替换并迁移类名 / 样式 / 子节点 ✓
        let placeholder: HTMLElement | null = null;
        const placeholderEl = (): HTMLElement | null => {
            if (placeholder) return placeholder;
            if (typeof document === 'undefined') return null;
            placeholder = document.createElement('div');
            placeholder.setAttribute('data-desk-lazy-dialog', className);
            return placeholder;
        };
        const swapPlaceholder = (instance: any): void => {
            const holder = placeholder;
            if (!holder) return;
            const realEl = instance?.element as HTMLElement | undefined;
            if (!realEl || typeof realEl.classList !== 'object') return;
            const names = new Set(
                String(holder.className || '').split(/\s+/).filter(Boolean));
            try {
                const list = holder.classList as unknown as Iterable<string>;
                if (typeof (list as { [Symbol.iterator]?: unknown })[Symbol.iterator]
                        === 'function') {
                    for (const cls of list) names.add(cls);
                }
            } catch { /* ignore */ }
            for (const cls of names) {
                try { realEl.classList.add(cls); } catch { /* ignore */ }
            }
            const styleText = typeof holder.getAttribute === 'function'
                ? holder.getAttribute('style') : null;
            if (styleText) {
                try { realEl.style.cssText = styleText; } catch { /* ignore */ }
            } else if (holder.style) {
                const style = holder.style as unknown as Record<string, unknown>;
                for (const key of Object.keys(style)) {
                    if (key === 'setProperty' || key === 'getPropertyValue'
                            || key === 'cssText') continue;
                    const value = style[key];
                    if (typeof value === 'string' && value) {
                        try {
                            (realEl.style as unknown as
                                Record<string, unknown>)[key] = value;
                        } catch { /* ignore */ }
                    }
                }
            }
            const children = Array.from(
                (holder.childNodes || []) as ArrayLike<Node>);
            for (const child of children) {
                try { realEl.appendChild(child); } catch { /* ignore */ }
            }
            try {
                if (typeof holder.replaceWith === 'function') {
                    holder.replaceWith(realEl);
                } else if (holder.parentNode) {
                    holder.parentNode.replaceChild(realEl, holder);
                }
            } catch { /* ignore */ }
            placeholder = null;
        };
        const proxy: any = new Proxy({}, {
            get(_target, prop) {
                if (real) {
                    const value = real[prop];
                    return typeof value === 'function'
                        ? value.bind(real) : value;
                }
                if (prop === 'then') return undefined;
                if (prop === 'visible') return false;
                if (prop === 'element') return placeholderEl();
                if (typeof prop === 'string' && methods.has(prop)) {
                    return (...methodArgs: any[]) => {
                        if (real) return real[prop](...methodArgs);
                        ops.push((target) => target[prop](...methodArgs));
                        return undefined;
                    };
                }
                return undefined;
            },
            set(_target, prop, value) {
                if (real) {
                    real[prop] = value;
                    return true;
                }
                ops.push((target) => { target[prop] = value; });
                return true;
            },
            has(_target, prop) {
                if (real) return prop in real;
                return typeof prop === 'string'
                    && (methods.has(prop) || prop === 'element');
            },
        });
        const finish = (C: new (...a: any[]) => any): void => {
            try {
                real = new C(...args);
            } catch (error) {
                console.warn(`[desk] 对话框 ${className} 初始化失败`, error);
                return;
            }
            swapPlaceholder(real);
            const queued = ops.splice(0);
            for (const op of queued) {
                try { op(real); } catch (error) {
                    console.warn(`[desk] ${className} 排队操作失败`, error);
                }
            }
        };
        // ★ chunk 已就绪时直接同步实例化（调用方随后读 element 拿到的就是真实
        //   DOM，行为与静态导入完全一致 ✓）
        const current = (typeof window !== 'undefined'
            ? (window as unknown as { DeskChartDialogs?: DialogBundle })
                .DeskChartDialogs : undefined) as
            Record<string, unknown> | undefined;
        const loaded = current?.[String(className)];
        if (typeof loaded === 'function') {
            finish(loaded as new (...a: any[]) => any);
            return proxy;
        }
        void loadChartDialogs().then((bundle) => {
            const C = (bundle as any)?.[className] as
                | (new (...a: any[]) => any) | undefined;
            if (typeof C !== 'function') return;
            finish(C);
        }).catch((error) => {
            console.warn('[desk] 图表对话框 chunk 加载失败', error);
        });
        return proxy;
    };
    Object.defineProperty(Ctor, 'name', { value: className });
    return Ctor as new (...args: any[]) => any;
}

// 类型 + 值同名导出：调用方 `private dialog: AlertDialog | null` 与新构造
// 都保持原写法；真实实现延迟到首次交互才下载 ✓
export type AlertDialog = any;
export const AlertDialog = lazyDialogClass('AlertDialog');
export type IndicatorPicker = any;
export const IndicatorPicker = lazyDialogClass('IndicatorPicker');
export type TemplatePicker = any;
export const TemplatePicker = lazyDialogClass('TemplatePicker');
export type SymbolSearch = any;
export const SymbolSearch = lazyDialogClass('SymbolSearch');
export type KeyboardSprite = any;
export const KeyboardSprite = lazyDialogClass('KeyboardSprite');

/** 空闲时预取对话框 chunk（只下载不执行；首次点开更快 ✓） */
export function prefetchChartDialogs(): void {
    prefetchPageBundle('desk-chart-dialogs.js');
}

/** 指标参数菜单（`indicator-settings.ts`）：随对话框 chunk 懒加载 ✓ */
export function openIndicatorParamsLazy(
    anchor: HTMLElement | null,
    title: string,
    params: Record<string, unknown>,
    hooks: { onApply: (params: Record<string, unknown>) => void },
    theme: string = 'graphite',
    paramMeta: Record<string, unknown> = {},
    defaults: Record<string, unknown> = {},
): void {
    const call = (bundle: DialogBundle | undefined): boolean => {
        const fn = (bundle as { openIndicatorParams?: (...a: any[]) => void }
            | undefined)?.openIndicatorParams;
        if (typeof fn !== 'function') return false;
        fn(anchor, title, params, hooks, theme, paramMeta, defaults);
        return true;
    };
    const ready = typeof window !== 'undefined'
        ? (window as unknown as { DeskChartDialogs?: DialogBundle })
            .DeskChartDialogs
        : undefined;
    if (ready && call(ready)) return;
    void loadChartDialogs().then((bundle) => {
        if (!call(bundle)) {
            console.warn('[desk] 对话框 chunk 缺少 openIndicatorParams');
        }
    }).catch((error) => {
        console.warn('[desk] 指标参数菜单加载失败', error);
    });
}
