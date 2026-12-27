/**
 * PiChat 懒加载代理（第 7 项）✓
 *
 * `pi-chat.ts` 的 PiChat 类很大（markdown / 大纲 / 工具卡 / 流式渲染），
 * 但只有真正打开 PI 会话才需要。这里先返回一个透明代理：
 *
 *   - `element` 先给一个「正在加载 PI 对话…」占位节点；
 *   - 期间所有方法调用排队，懒包加载完创建真实 PiChat 后按顺序重放；
 *   - 真实节点加载后自动替换占位 DOM（隐藏标签切回时 `element` 已指向真实节点）✓
 */
import type { PiChat, PiChatOptions } from './pi-chat';
import { cachedPageBundle, loadPageBundle } from './lazy-page';
import { getAppLanguage } from './app-language';
import { p8T } from './i18n/phase8-i18n';
import { ensurePhase8EnDict } from './phase8-en-loader';

interface PiChatBundle {
    PiChat: new (key: string, options: PiChatOptions) => PiChat;
}

export function createLazyPiChat(key: string, options: PiChatOptions): PiChat {
    const placeholder = document.createElement('div');
    placeholder.className = 'desk-pi-chat desk-pi-chat-loading';
    placeholder.innerHTML = '<div class="desk-editor-empty">'
        + p8T('正在加载 PI 对话…') + '</div>';
    let real: PiChat | null = null;
    let closed = false;
    const refreshLoading = (): void => {
        if (closed || real) return;
        const empty = placeholder.querySelector('.desk-editor-empty');
        if (empty) empty.textContent = p8T('正在加载 PI 对话…');
    };
    const pending: Array<(chat: PiChat) => void> = [];
    const safeDefaults: Record<string, () => unknown> = {
        outlineSnapshot: () => ({items: []}),
        composerHeight: () => 0,
        composerRatioValue: () => 0,
    };

    const ensure = (bundle: PiChatBundle): void => {
        if (closed || real) return;
        try {
            real = new bundle.PiChat(key, options);
        } catch (error) {
            placeholder.textContent = p8T('PI 对话创建失败：{v1}',
                { v1: String(error) });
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
        try { options.onOutlineChange?.(); } catch { /* ignore */ }
    };

    const fail = (error: unknown): void => {
        if (closed) return;
        const failed = p8T('PI 对话加载失败：{v1}', { v1: String(error) });
        placeholder.textContent = failed;
        try {
            options.onToast?.('error', failed);
        } catch { /* ignore */ }
    };
    const cached = cachedPageBundle<PiChatBundle>('DeskPiBundle');
    if (cached) {
        void ensurePhase8EnDict().then(refreshLoading).catch(() => null);
        ensure(cached);
    } else if (getAppLanguage() === 'en') {
        // 英文：先等词典 chunk 就绪，保证 PI 对话首次渲染即为英文
        ensurePhase8EnDict().catch(() => null)
            .then(() => {
                refreshLoading();
                return loadPageBundle<PiChatBundle>(
                    'pi-chat', 'desk-pi.js', 'DeskPiBundle');
            })
            .then(ensure)
            .catch(fail);
    } else {
        // 中文：保持同步插入 script（零请求；兼容既有懒加载时序）
        loadPageBundle<PiChatBundle>('pi-chat', 'desk-pi.js', 'DeskPiBundle')
            .then(ensure)
            .catch(fail);
    }

    return new Proxy({} as PiChat, {
        get(_target, prop) {
            if (prop === 'element') return real ? real.element : placeholder;
            if (prop === 'destroy') {
                return () => {
                    closed = true;
                    pending.length = 0;
                    try {
                        (real as unknown as {destroy?: () => void})
                            ?.destroy?.();
                    } catch { /* ignore */ }
                    try { placeholder.remove(); } catch { /* ignore */ }
                };
            }
            const name = String(prop);
            return (...args: unknown[]) => {
                if (!real) {
                    if (closed) return undefined;
                    const fallback = safeDefaults[name];
                    if (fallback) {
                        let captured: unknown;
                        pending.push((chat) => {
                            const value = (chat as unknown as Record<
                                string, unknown>)[name];
                            if (typeof value === 'function') {
                                captured = (value as (...a: unknown[]) =>
                                    unknown).apply(chat, args);
                            }
                        });
                        return fallback();
                    }
                    pending.push((chat) => {
                        const value = (chat as unknown as Record<
                            string, unknown>)[name];
                        if (typeof value === 'function') {
                            (value as (...a: unknown[]) =>
                                unknown).apply(chat, args);
                        }
                    });
                    return undefined;
                }
                const value = (real as unknown as Record<string, unknown>)[name];
                if (typeof value === 'function') {
                    return (value as (...a: unknown[]) =>
                        unknown).apply(real, args);
                }
                return value;
            };
        },
        set(_target, prop, value) {
            try {
                if (real) {
                    (real as unknown as Record<string, unknown>)[String(prop)]
                        = value;
                }
            } catch { /* ignore */ }
            return true;
        },
    });
}
