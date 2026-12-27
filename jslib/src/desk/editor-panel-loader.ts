/**
 * EditorPanel 懒加载代理（P1-4）✓
 *
 * `editor-panel.ts` 很大（CodeMirror 封装 / PI 会话 / 资源管理器），
 * 只有真正切到「代码」页签或打开 PI 页时才需要。这里先返回透明代理：
 *
 *   - `element` 先给一个「正在加载编辑器…」占位节点；
 *   - 加载期间的方法调用排队，懒包加载完创建真实 EditorPanel 后按顺序重放；
 *   - 真实节点加载完自动替换占位 DOM ✓
 */
import type {
    EditorPanel as EditorPanelImpl, EditorPanelOptions,
} from './editor-panel';
import { cachedPageBundle, loadPageBundle } from './lazy-page';

interface EditorPanelBundle {
    EditorPanel: new (options: EditorPanelOptions) => EditorPanelImpl;
}

let panelCtor: EditorPanelBundle['EditorPanel'] | null = null;

function ensureCtor(): EditorPanelBundle['EditorPanel'] | null {
    if (panelCtor) return panelCtor;
    const cached = cachedPageBundle<EditorPanelBundle>(
        'DeskEditorPanelBundle');
    if (cached) panelCtor = cached.EditorPanel;
    return panelCtor;
}

export function createLazyEditorPanel(
        options: EditorPanelOptions): EditorPanelImpl {
    const placeholder = document.createElement('div');
    placeholder.className = 'desk-editor desk-editor-loading';
    placeholder.style.cssText = 'display:flex;align-items:center;'
        + 'justify-content:center;color:#8a94a6;font-size:13px;'
        + 'min-height:120px;';
    placeholder.textContent = '正在加载编辑器…';
    let real: EditorPanelImpl | null = null;
    let closed = false;
    const pending: Array<(panel: EditorPanelImpl) => void> = [];

    const ensure = (bundle: EditorPanelBundle): void => {
        if (closed || real) return;
        try {
            real = new bundle.EditorPanel(options);
        } catch (error) {
            placeholder.textContent = `编辑器创建失败：${String(error)}`;
            return;
        }
        const parent = placeholder.parentElement;
        if (parent) {
            try {
                parent.replaceChild(real.element, placeholder);
            } catch { /* ignore */ }
        }
        for (const job of pending.splice(0)) {
            try { job(real); } catch { /* ignore */ }
        }
    };

    const cached = ensureCtor();
    if (cached) {
        ensure({ EditorPanel: cached });
    } else {
        loadPageBundle<EditorPanelBundle>(
            'editor-panel', 'desk-editor-panel.js',
            'DeskEditorPanelBundle')
            .then((bundle) => {
                panelCtor = bundle.EditorPanel;
                ensure(bundle);
            })
            .catch((error) => {
                if (closed) return;
                placeholder.textContent =
                    `编辑器加载失败：${String(error)}`;
                try {
                    options.onToast?.('error',
                        `编辑器加载失败：${String(error)}`);
                } catch { /* ignore */ }
            });
    }

    return new Proxy({} as EditorPanelImpl, {
        get(_target, prop) {
            if (prop === 'element') return real ? real.element : placeholder;
            if (prop === 'then') return undefined;
            if (prop === 'destroy') {
                return () => {
                    closed = true;
                    pending.length = 0;
                    try {
                        (real as unknown as {destroy?: () => void} | null)
                            ?.destroy?.();
                    } catch { /* ignore */ }
                    try { placeholder.remove(); } catch { /* ignore */ }
                };
            }
            const name = String(prop);
            return (...args: unknown[]) => {
                if (!real) {
                    if (closed) return undefined;
                    pending.push((panel) => {
                        const value = (panel as unknown as Record<
                            string, unknown>)[name];
                        if (typeof value === 'function') {
                            (value as (...a: unknown[]) => unknown)
                                .apply(panel, args);
                        }
                    });
                    return undefined;
                }
                const value = (real as unknown as Record<string, unknown>)[name];
                if (typeof value === 'function') {
                    return (value as (...a: unknown[]) => unknown)
                        .apply(real, args);
                }
                return value;
            };
        },
        set(_target, prop, value) {
            try {
                if (real) {
                    (real as unknown as Record<string, unknown>)[String(prop)]
                        = value;
                } else if (!closed) {
                    const name = String(prop);
                    pending.push((panel) => {
                        (panel as unknown as Record<string, unknown>)[name]
                            = value;
                    });
                }
            } catch { /* ignore */ }
            return true;
        },
    });
}

/** `new EditorPanel(...)` 兼容门面（PI 页等旧写法不用改）✓ */
export interface EditorPanel extends EditorPanelImpl {}
export class EditorPanel {
    constructor(options: EditorPanelOptions) {
        return createLazyEditorPanel(options) as unknown as EditorPanel;
    }
}
