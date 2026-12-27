/** 成交量分布（VP）自绘层懒加载代理：只在首次使用 VP 指标时下载
 *  `desk-chart-vp.js`，核心图表包不再携带这段绘制代码 ✓ */
import { loadPageBundle, prefetchPageBundle } from './lazy-page';

type VpCtor = typeof import('./vp-overlay').VpOverlay;
type VpOverlayImpl = import('./vp-overlay').VpOverlay;

declare global {
    interface Window {
        DeskChartVp?: { VpOverlay: VpCtor };
    }
}

type VpBundle = NonNullable<Window['DeskChartVp']>;

/** 指标菜单悬停 / 空闲预取：只下载不执行 ✓ */
export function prefetchChartVp(): void {
    prefetchPageBundle('desk-chart-vp.js');
}

export function ensureChartVp(): Promise<VpBundle> {
    return loadPageBundle<VpBundle>(
        'chart-vp', 'desk-chart-vp.js', 'DeskChartVp');
}

function lazyVp(): VpCtor {
    const ctor = function (
        this: unknown,
        host: ConstructorParameters<VpCtor>[0],
        chart: ConstructorParameters<VpCtor>[1],
        theme: ConstructorParameters<VpCtor>[2],
    ) {
        let real: VpOverlayImpl | null = null;
        let closed = false;
        const queue: Array<(instance: VpOverlayImpl) => void> = [];
        void ensureChartVp().then((bundle) => {
            if (closed) return;
            real = new bundle.VpOverlay(host, chart, theme);
            for (const run of queue.splice(0)) run(real);
        }).catch((error) => {
            console.warn('[desk] VP 图层加载失败', error);
        });
        return new Proxy({} as VpOverlayImpl, {
            get(_target, prop) {
                if (prop === 'then' || prop === Symbol.toStringTag) {
                    return undefined;
                }
                if (real) {
                    const value = Reflect.get(real as object, prop);
                    return typeof value === 'function' ? value.bind(real) : value;
                }
                return (...args: unknown[]) => {
                    if (prop === 'destroy') {
                        closed = true;
                        queue.length = 0;
                        return;
                    }
                    if (closed) return;
                    queue.push((instance) => {
                        const fn = (instance as unknown as
                            Record<PropertyKey, unknown>)[prop];
                        if (typeof fn === 'function') {
                            (fn as (...a: unknown[]) => unknown)
                                .apply(instance, args);
                        }
                    });
                };
            },
        });
    };
    return ctor as unknown as VpCtor;
}

export const VpOverlay = lazyVp();
export type VpOverlay = VpOverlayImpl;
