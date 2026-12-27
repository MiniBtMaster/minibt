/** 画线工具箱懒加载代理（desk core chunk 专用）✓
 *
 * `ToolBox` 及画线工具链体积很大（约 500KB），但只有画线 / 画线工具箱
 * 真正需要时才会用到。这里返回一个稳定代理：
 *
 * - `div` 立刻返回占位节点（挂到图表 / 左侧导航条时引用不会失效）；
 * - chunk 加载完成后在同一个占位节点里装好真实工具箱（不替换节点）；
 * - 加载前的属性赋值 / 方法调用排队，加载后按顺序回放。
 */
import type { ToolBox } from '../general/toolbox';
import { loadPageBundle, prefetchPageBundle } from './lazy-page';

interface ToolboxModule {
    ToolBox: new (
        id: string,
        handler: unknown,
        series: unknown,
        commandFunctions: Function[],
    ) => ToolBox;
}

declare global {
    interface Window {
        DeskChartToolbox?: ToolboxModule;
    }
}

function loadToolboxModule(): Promise<ToolboxModule> {
    return loadPageBundle<ToolboxModule>(
        'chart-toolbox', 'desk-chart-toolbox.js', 'DeskChartToolbox');
}

/** 悬停 / 空闲预取：只提前下载到浏览器缓存，不执行脚本 ✓ */
export function prefetchHandlerToolBox(): void {
    prefetchPageBundle('desk-chart-toolbox.js');
}

function warn(error: unknown): void {
    console.warn('[desk] 画线工具箱加载失败', error);
}

function fallbackResult(method: string): unknown {
    switch (method) {
        case 'drawingCount':
            return 0;
        case 'drawingBusy':
            return false;
        case 'drawingItems':
            return [];
        case 'drawingDataOf':
            return undefined;
        case 'importDrawingsText':
            return 0;
        case 'addDrawingData':
        case 'addHorizontalLine':
            return true;
        case 'createGroup':
            return '';
        default:
            return undefined;
    }
}

export function createHandlerToolBox(
    id: string,
    handler: unknown,
    series: unknown,
    commandFunctions: Function[],
): ToolBox {
    const placeholder = document.createElement('div');
    placeholder.className = 'toolbox';
    let real: ToolBox | null = null;
    let loading = false;
    const pendingProps = new Map<PropertyKey, unknown>();
    const pendingCalls: Array<[string, unknown[]]> = [];

    const ensure = (): void => {
        if (real || loading) return;
        loading = true;
        void loadToolboxModule().then((bundle) => {
            const inst = new bundle.ToolBox(
                id, handler, series, commandFunctions);
            const realDiv = inst.div;
            if (realDiv) {
                // 复用占位节点：页面可能已经把它搬进左侧导航条 / 设置了显隐，
                // 换节点会让 `railBox` 等引用失效 ✓
                placeholder.classList.add('toolbox');
                for (const cls of Array.from(realDiv.classList || [])) {
                    placeholder.classList.add(cls);
                }
                if (realDiv.style && realDiv.style.length) {
                    for (const prop of Array.from(realDiv.style)) {
                        if (prop === 'display' && placeholder.style.display) {
                            continue;
                        }
                        placeholder.style.setProperty(
                            prop,
                            realDiv.style.getPropertyValue(prop),
                            realDiv.style.getPropertyPriority(prop));
                    }
                }
                while (realDiv.firstChild) {
                    placeholder.appendChild(realDiv.firstChild);
                }
                try { inst.div = placeholder; } catch { /* ignore */ }
            }
            real = inst;
            for (const [key, value] of pendingProps) {
                try {
                    Reflect.set(inst as unknown as object, key, value);
                } catch { /* ignore */ }
            }
            pendingProps.clear();
            for (const [method, args] of pendingCalls) {
                try {
                    const fn = (inst as unknown as Record<string, unknown>)[method];
                    if (typeof fn === 'function') {
                        (fn as Function).apply(inst, args);
                    }
                } catch { /* 单个排队调用失败不影响其它调用 */ }
            }
            pendingCalls.length = 0;
        }).catch((error) => {
            loading = false;
            warn(error);
        });
    };

    const proxy = new Proxy({} as ToolBox, {
        get(_target, prop) {
            if (prop === 'then' || prop === Symbol.toStringTag) {
                return undefined;
            }
            if (prop === 'div') return placeholder;
            if (real) {
                const value = Reflect.get(real as unknown as object, prop);
                return typeof value === 'function'
                    ? value.bind(real) : value;
            }
            if (pendingProps.has(prop)) return pendingProps.get(prop);
            if (typeof prop !== 'string') return undefined;
            const result = fallbackResult(prop);
            return (...args: unknown[]) => {
                if (real) {
                    const fn = (real as unknown as Record<string, unknown>)[prop];
                    return typeof fn === 'function'
                        ? (fn as Function).apply(real, args) : undefined;
                }
                pendingCalls.push([prop, args]);
                ensure();
                return result;
            };
        },
        set(_target, prop, value) {
            if (real) {
                try {
                    return Reflect.set(real as unknown as object, prop, value);
                } catch {
                    return true;
                }
            }
            pendingProps.set(prop, value);
            return true;
        },
    });

    ensure();
    return proxy;
}
