/** 图表右侧栏按需加载：desk-chart-rail.js ✓ */
import { loadPageBundle } from './lazy-page';

type RailModule = typeof import('./chart-side-rail');
export type ChartRightRailApi = InstanceType<RailModule['ChartRightRail']>;
export type ChartRightRailOptions =
    import('./chart-side-rail').ChartRightRailOptions;

export interface ChartRailBundle {
    ChartRightRail: RailModule['ChartRightRail'];
}

export function loadChartRailBundle(): Promise<ChartRailBundle> {
    return loadPageBundle<ChartRailBundle>(
        'chart-rail', 'desk-chart-rail.js', 'DeskChartRailBundle');
}

type AnyFn = (...args: unknown[]) => unknown;

/** 懒加载代理：先放占位元素，真实 chunk 到位后替换并回放方法调用 ✓ */
export function createLazyChartRightRail(
        options: ChartRightRailOptions): ChartRightRailApi {
    const placeholder = document.createElement('div');
    placeholder.className = 'desk-side-rail desk-side-rail-loading';
    const queue: Array<{ prop: PropertyKey; args: unknown[] }> = [];
    const pendingSets = new Map<PropertyKey, unknown>();
    let real: ChartRightRailApi | null = null;
    let destroyed = false;
    const install = (inst: ChartRightRailApi): void => {
        real = inst;
        if (destroyed) {
            try {
                (inst as unknown as { destroy?: () => void }).destroy?.();
            } catch { /* ignore */ }
            placeholder.remove();
            return;
        }
        for (const [key, value] of pendingSets) {
            try {
                (inst as unknown as Record<PropertyKey, unknown>)[key] = value;
            } catch { /* ignore */ }
        }
        pendingSets.clear();
        const parent = placeholder.parentNode;
        if (parent) parent.replaceChild(inst.element, placeholder);
        for (const item of queue.splice(0)) {
            const fn = (inst as unknown as Record<PropertyKey, unknown>)[item.prop];
            if (typeof fn === 'function') {
                try { (fn as AnyFn).apply(inst, item.args); } catch { /* ignore */ }
            }
        }
    };
    void loadChartRailBundle().then((bundle) => {
        const Ctor = bundle.ChartRightRail;
        install(new Ctor(options));
    }).catch(() => {
        placeholder.remove();
    });
    const proxy = new Proxy({} as Record<PropertyKey, unknown>, {
        get(_target, prop) {
            if (prop === 'element') return real ? real.element : placeholder;
            if (prop === 'then' || prop === Symbol.toStringTag) return undefined;
            if (prop === 'destroy') {
                return (...args: unknown[]) => {
                    destroyed = true;
                    if (real) {
                        const fn = (real as unknown as
                            Record<PropertyKey, unknown>).destroy;
                        if (typeof fn === 'function') {
                            (fn as AnyFn).apply(real, args);
                        }
                    } else {
                        placeholder.remove();
                    }
                };
            }
            if (real) {
                const value = (real as unknown as Record<PropertyKey, unknown>)[prop];
                return typeof value === 'function'
                    ? (value as AnyFn).bind(real) : value;
            }
            return (...args: unknown[]) => {
                queue.push({ prop, args });
            };
        },
        set(_target, prop, value) {
            if (real) {
                (real as unknown as Record<PropertyKey, unknown>)[prop] = value;
                return true;
            }
            pendingSets.set(prop, value);
            return true;
        },
    });
    return proxy as unknown as ChartRightRailApi;
}
