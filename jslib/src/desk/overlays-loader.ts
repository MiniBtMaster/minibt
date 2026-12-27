/** 登录框 / AI 悬浮窗懒加载入口（desk-overlays.js）✓ */
import type { PiFloatOptions } from './pi-float';
import { loadPageBundle } from './lazy-page';
import { ensurePhase8EnDict } from './phase8-en-loader';

export interface OverlaysBundle {
    LoginDialog: typeof import('./login-dialog').LoginDialog;
    PiFloat: typeof import('./pi-float').PiFloat;
}

export function loadOverlaysBundle(): Promise<OverlaysBundle> {
    return ensurePhase8EnDict().catch(() => null).then(() =>
        loadPageBundle<OverlaysBundle>(
            'overlays', 'desk-overlays.js', 'DeskOverlaysBundle'));
}

export function loadPiFloatClass(): Promise<
        typeof import('./pi-float').PiFloat> {
    return loadOverlaysBundle().then((bundle) => bundle.PiFloat);
}

type PiFloatCtor = typeof import('./pi-float').PiFloat;

function mergePlaceholder(source: HTMLElement, target: HTMLElement): void {
    if (!source || !target) return;
    if (source.className) {
        for (const name of source.className.split(/\s+/).filter(Boolean)) {
            target.classList.add(name);
        }
    }
    if (source.style && source.style.length) {
        for (const prop of Array.from(source.style)) {
            target.style.setProperty(prop,
                source.style.getPropertyValue(prop),
                source.style.getPropertyPriority(prop));
        }
    }
}

/** 懒加载 PiFloat 类代理：构造时先放占位 DOM，chunk 加载完替换真实元素并回放调用 ✓ */
function createLazyPiFloat(): PiFloatCtor {
    const Ctor = function (this: unknown, options: PiFloatOptions) {
        const placeholderElement = document.createElement('div');
        const placeholderIcon = document.createElement('button');
        let real: InstanceType<PiFloatCtor> | null = null;
        let realElement: HTMLDivElement | null = null;
        let realIcon: HTMLButtonElement | null = null;
        let visible = false;
        let loading: Promise<void> | null = null;
        const pendingProps = new Map<PropertyKey, unknown>();
        const queue: Array<(inst: InstanceType<PiFloatCtor>) => void> = [];
        const ensure = (): void => {
            if (loading) return;
            loading = loadOverlaysBundle().then((bundle) => {
                const inst = new bundle.PiFloat(options);
                real = inst;
                realElement = inst.element;
                realIcon = inst.icon;
                for (const [key, value] of pendingProps) {
                    try {
                        (inst as unknown as Record<PropertyKey, unknown>)[key]
                            = value;
                    } catch { /* ignore */ }
                }
                mergePlaceholder(placeholderElement, inst.element);
                mergePlaceholder(placeholderIcon, inst.icon);
                if (placeholderElement.parentNode) {
                    placeholderElement.parentNode.replaceChild(
                        inst.element, placeholderElement);
                }
                if (placeholderIcon.parentNode) {
                    placeholderIcon.parentNode.replaceChild(
                        inst.icon, placeholderIcon);
                }
                for (const run of queue.splice(0)) run(inst);
            }).catch((error) => {
                console.warn('[desk] PiFloat 加载失败', error);
            });
        };
        const proxy = new Proxy({} as Record<PropertyKey, unknown>, {
            get(_target, prop) {
                if (prop === 'then' || prop === Symbol.toStringTag) {
                    return undefined;
                }
                if (prop === 'element') {
                    return realElement || placeholderElement;
                }
                if (prop === 'icon') return realIcon || placeholderIcon;
                if (prop === 'visible') return real ? real.visible : visible;
                if (real) {
                    const value = (real as unknown as
                        Record<PropertyKey, unknown>)[prop];
                    return typeof value === 'function'
                        ? value.bind(real) : value;
                }
                return (...args: unknown[]) => {
                    if (prop === 'show' || prop === 'openCard') visible = true;
                    if (prop === 'hide' || prop === 'quit') visible = false;
                    queue.push((inst) => {
                        const fn = (inst as unknown as
                            Record<PropertyKey, unknown>)[prop];
                        if (typeof fn === 'function') {
                            (fn as (...a: unknown[]) => unknown)
                                .apply(inst, args);
                        }
                    });
                    ensure();
                };
            },
            set(_target, prop, value) {
                pendingProps.set(prop, value);
                if (real) {
                    try {
                        (real as unknown as Record<PropertyKey, unknown>)[prop]
                            = value;
                    } catch { /* ignore */ }
                }
                return true;
            },
        });
        return proxy as unknown as InstanceType<PiFloatCtor>;
    };
    return Ctor as unknown as PiFloatCtor;
}

export const PiFloat: PiFloatCtor = createLazyPiFloat();
export type PiFloat = import('./pi-float').PiFloat;
