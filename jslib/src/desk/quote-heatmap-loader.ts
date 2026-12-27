/** 报价页热力图按需加载（desk-quote-heatmap.js）：切换热力图视图时才下载 ✓ */
import type { Heatmap, HeatmapOptions } from '../panels/heatmap';
import { loadPageBundle } from './lazy-page';

export interface QuoteHeatmapBundle {
    Heatmap: typeof import('../panels/heatmap').Heatmap;
}

export function loadQuoteHeatmapBundle(): Promise<QuoteHeatmapBundle> {
    return loadPageBundle<QuoteHeatmapBundle>(
        'quote-heatmap', 'desk-quote-heatmap.js', 'DeskQuoteHeatmapBundle');
}

type AnyFn = (...args: unknown[]) => unknown;

/** 懒加载热力图代理：chunk 未到前排队 setOptions / setGroups，加载后回放 ✓ */
export function createLazyQuoteHeatmap(
    options: HeatmapOptions,
    parent: HTMLElement | null,
    onReady?: () => void,
    onError?: (error: unknown) => void,
): Heatmap {
    const placeholder = document.createElement('div');
    placeholder.className = 'pylc-heatmap pylc-heatmap-loading';
    placeholder.style.cssText = 'display:flex;align-items:center;'
        + 'justify-content:center;opacity:.65;font-size:12px;';
    placeholder.textContent = '加载热力图…';
    if (parent) parent.appendChild(placeholder);
    let real: Heatmap | null = null;
    let destroyed = false;
    let failed = false;
    const queue: Array<{ prop: PropertyKey; args: unknown[] }> = [];
    const install = (Ctor: QuoteHeatmapBundle['Heatmap']): void => {
        if (destroyed) {
            placeholder.remove();
            return;
        }
        real = new Ctor(options, parent);
        placeholder.remove();
        for (const item of queue.splice(0)) {
            const fn = (real as unknown as Record<PropertyKey, unknown>)[item.prop];
            if (typeof fn === 'function') {
                try {
                    (fn as AnyFn).apply(real, item.args);
                } catch { /* ignore */ }
            }
        }
        try { onReady?.(); } catch { /* ignore */ }
    };
    void loadQuoteHeatmapBundle().then((bundle) => {
        const Ctor = bundle.Heatmap;
        if (typeof Ctor !== 'function') {
            throw new Error('desk-quote-heatmap.js 缺少 Heatmap');
        }
        install(Ctor);
    }).catch((error) => {
        failed = true;
        placeholder.remove();
        try { onError?.(error); } catch { /* ignore */ }
    });
    const proxy = new Proxy({} as Record<PropertyKey, unknown>, {
        get(_target, prop) {
            if (prop === 'element') {
                return real ? real.element : placeholder;
            }
            if (prop === 'then' || prop === Symbol.toStringTag) return undefined;
            if (prop === 'destroy') {
                return (...args: unknown[]) => {
                    destroyed = true;
                    queue.length = 0;
                    placeholder.remove();
                    if (real) {
                        const fn = (real as unknown as
                            Record<PropertyKey, unknown>).destroy;
                        if (typeof fn === 'function') {
                            (fn as AnyFn).apply(real, args);
                        }
                    }
                };
            }
            if (real) {
                const value = (real as unknown as
                    Record<PropertyKey, unknown>)[prop];
                return typeof value === 'function'
                    ? (value as AnyFn).bind(real) : value;
            }
            return (...args: unknown[]) => {
                if (prop === 'toPngDataUrl') return null;
                if (destroyed || failed) return undefined;
                queue.push({ prop, args });
                return undefined;
            };
        },
    });
    return proxy as unknown as Heatmap;
}
