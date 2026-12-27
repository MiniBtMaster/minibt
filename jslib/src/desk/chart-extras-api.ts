/** 图表扩展懒加载入口：低频对话框按交互类型分成三个按需 chunk：
 *  `desk-chart-settings.js` / `desk-chart-layout.js` / `desk-chart-extras.js`；
 *  核心 `desk-chart-core.js` 只保留轻量代理 ✓ */
import type * as Extras from './chart-extras';
import type * as Settings from './chart-settings-bundle';
import type * as Layout from './chart-layout-bundle';
import { loadPageBundle, prefetchPageBundle } from './lazy-page';

declare global {
    interface Window {
        DeskChartExtras?: typeof Extras;
        DeskChartSettings?: typeof Settings;
        DeskChartLayout?: typeof Layout;
    }
}

export function ensureChartExtras(): Promise<typeof Extras> {
    return loadPageBundle<typeof Extras>(
        'chart-extras', 'desk-chart-extras.js', 'DeskChartExtras');
}

export function ensureChartSettings(): Promise<typeof Settings> {
    return loadPageBundle<typeof Settings>(
        'chart-settings', 'desk-chart-settings.js', 'DeskChartSettings');
}

export function ensureChartLayout(): Promise<typeof Layout> {
    return loadPageBundle<typeof Layout>(
        'chart-layout', 'desk-chart-layout.js', 'DeskChartLayout');
}

export function prefetchChartExtras(): void {
    prefetchPageBundle('desk-chart-extras.js');
}

export function prefetchChartSettings(): void {
    prefetchPageBundle('desk-chart-settings.js');
}

export function prefetchChartLayout(): void {
    prefetchPageBundle('desk-chart-layout.js');
}

function warn(error: unknown): void {
    console.warn('[desk] 图表扩展组件加载失败', error);
}

export function openChartSettings(
    ...args: Parameters<typeof Settings.openChartSettings>
): void {
    void ensureChartSettings()
        .then((bundle) => bundle.openChartSettings(...args)).catch(warn);
}

export function openMarkerDialog(
    ...args: Parameters<typeof Settings.openMarkerDialog>
): void {
    void ensureChartSettings()
        .then((bundle) => bundle.openMarkerDialog(...args)).catch(warn);
}

export function openBackgroundDialog(
    ...args: Parameters<typeof Settings.openBackgroundDialog>
): void {
    void ensureChartSettings()
        .then((bundle) => bundle.openBackgroundDialog(...args)).catch(warn);
}

export function openIndicatorSettings(
    ...args: Parameters<typeof Extras.openIndicatorSettings>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openIndicatorSettings(...args)).catch(warn);
}

export function openIndicatorGroupSettings(
    ...args: Parameters<typeof Extras.openIndicatorGroupSettings>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openIndicatorGroupSettings(...args)).catch(warn);
}

export function openIndicatorAlertDialog(
    ...args: Parameters<typeof Extras.openIndicatorAlertDialog>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openIndicatorAlertDialog(...args)).catch(warn);
}

export function openOrderModifyDialog(
    ...args: Parameters<typeof Extras.openOrderModifyDialog>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openOrderModifyDialog(...args)).catch(warn);
}

export function openCompareCandleDialog(
    ...args: Parameters<typeof Extras.openCompareCandleDialog>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openCompareCandleDialog(...args)).catch(warn);
}

export function openChartIconPicker(
    ...args: Parameters<typeof Extras.openChartIconPicker>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openChartIconPicker(...args)).catch(warn);
}

export function showExportHistory(
    ...args: Parameters<typeof Extras.showExportHistory>
): void {
    void ensureChartExtras()
        .then((extras) => extras.showExportHistory(...args)).catch(warn);
}

export function openParamPopover(
    ...args: Parameters<typeof Extras.openParamPopover>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openParamPopover(...args)).catch(warn);
}

/** 自选行「自定义下单」弹窗（移到 extras chunk 按需加载 ✓） */
export function openWatchOrderDialog(
    ...args: Parameters<typeof import('./watch-order-dialog').openWatchOrderDialog>
): void {
    void ensureChartExtras()
        .then((extras) => extras.openWatchOrderDialog(...args)).catch(warn);
}

/** 图表右键菜单（移到 extras chunk 按需加载；首次右键稍等 ~1 帧 ✓） */
export function showChartContextMenu(
    ...args: Parameters<typeof import('./chart-context-menu').showChartContextMenu>
): void {
    void ensureChartExtras()
        .then((extras) => extras.showChartContextMenu(...args)).catch(warn);
}

/** 懒加载类代理：构造时先排队属性 / 方法调用，布局包加载完再转发 ✓ */
function lazyClass<T extends new (...args: any[]) => any>(
    name: 'LayoutManager' | 'LayoutParamsDialog' | 'SaveLayoutDialog'
        | 'StrategyManager',
): T {
    const ctor = function (this: unknown, ...args: unknown[]) {
        let real: InstanceType<T> | null = null;
        const pendingProps = new Map<PropertyKey, unknown>();
        const queue: Array<(instance: Record<PropertyKey, unknown>) => void> = [];
        void ensureChartLayout().then((bundle) => {
            const Ctor = (bundle as unknown as Record<string, unknown>)[name];
            if (typeof Ctor !== 'function') {
                throw new Error(`desk-chart-layout.js 缺少 ${name}`);
            }
            const instance = new (Ctor as new (...a: unknown[]) =>
                Record<PropertyKey, unknown>)(...args);
            for (const [key, value] of pendingProps) instance[key] = value;
            real = instance as unknown as InstanceType<T>;
            for (const run of queue.splice(0)) run(instance);
        }).catch(warn);
        const proxy = new Proxy({} as Record<PropertyKey, unknown>, {
            get(_target, prop) {
                if (prop === 'then' || prop === Symbol.toStringTag) return undefined;
                if (real) {
                    const value = Reflect.get(real as object, prop);
                    return typeof value === 'function' ? value.bind(real) : value;
                }
                return (...callArgs: unknown[]) => {
                    queue.push((instance) => {
                        const fn = instance[prop];
                        if (typeof fn === 'function') {
                            (fn as (...a: unknown[]) => unknown)
                                .apply(instance, callArgs);
                        }
                    });
                };
            },
            set(_target, prop, value) {
                pendingProps.set(prop, value);
                if (real) Reflect.set(real as object, prop, value);
                return true;
            },
        });
        return proxy as unknown as InstanceType<T>;
    };
    return ctor as unknown as T;
}

export const LayoutManager =
    lazyClass<typeof Layout.LayoutManager>('LayoutManager');
export const LayoutParamsDialog =
    lazyClass<typeof Layout.LayoutParamsDialog>('LayoutParamsDialog');
export const SaveLayoutDialog =
    lazyClass<typeof Layout.SaveLayoutDialog>('SaveLayoutDialog');
export const StrategyManager =
    lazyClass<typeof Layout.StrategyManager>('StrategyManager');

export type LayoutManager = import('./layout-dialogs').LayoutManager;
export type LayoutParamsDialog =
    import('./layout-dialogs').LayoutParamsDialog;
export type SaveLayoutDialog = import('./layout-dialogs').SaveLayoutDialog;
export type StrategyManager = import('./layout-dialogs').StrategyManager;
