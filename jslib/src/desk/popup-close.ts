/**
 * 统一画线弹窗关闭入口：顶部固定 × + Esc / 点击外部关闭 ✓
 *
 * 右侧栏「对象树 / 数据窗口」里的按钮会打开多个画线浮层，部分面板的
 * 「关闭」按钮在长列表底部，容易被滚动区域挡住；这里统一补一个置顶 ×，
 * 并支持 Esc 与（浏览类面板）点击外部关闭。
 */

/** 需要统一关闭按钮的浮层 / 弹窗选择器 */
export const DRAWING_POPUP_SELECTOR = [
    '.drawing-style-presets-dialog',
    '.drawing-structure-scanner',
    '.drawing-replay-verify',
    '.drawing-snap-settings',
    '.drawing-global-browser',
    '.drawing-image-calibration',
    '.drawing-tool-search',
    '.drawing-inspector-panel',
    '.drawing-trade-plan-dialog',
    '.drawing-strategy-preview',
    '.drawing-sync-import-dialog',
    '.drawing-sync-scope-dialog',
    '.drawing-conflict-dialog',
    '.drawing-diff-dialog',
    '.drawing-history-dialog',
    '.drawing-import-preview',
    '.drawing-smc-detector',
    '.drawing-naked-poc-panel',
    '.drawing-point-editor',
].join(',');

/** 浏览器 / 列表类面板：点击外部可关闭；表单类面板保留输入不误关 */
const OUTSIDE_DISMISS_SELECTOR = [
    '.drawing-style-presets-dialog',
    '.drawing-structure-scanner',
    '.drawing-replay-verify',
    '.drawing-snap-settings',
    '.drawing-global-browser',
    '.drawing-tool-search',
    '.drawing-diff-dialog',
    '.drawing-history-dialog',
    '.drawing-smc-detector',
    '.drawing-naked-poc-panel',
].join(',');

/** 面板自带的关闭按钮：点击它以便同时执行原有清理逻辑 ✓ */
const OWN_CLOSE_SELECTOR = [
    '.drawing-style-presets-close',
    '.drawing-structure-close',
    '.drawing-replay-close',
    '.drawing-snap-close',
    '.drawing-browser-close',
    '.drawing-calibration-close',
    '.drawing-inspector-close',
    '.drawing-trade-plan-close',
    '.drawing-strategy-close',
    '.drawing-sync-import-close',
    '.drawing-sync-scope-close',
    '.drawing-diff-close',
    '.drawing-history-close',
    '.drawing-import-cancel',
    '.drawing-smc-cancel',
    '.drawing-naked-poc-close',
    '.drawing-point-cancel',
].join(',');

let installed = false;

/** 给一个浮层补置顶 ×（幂等）✓ */
export function ensurePopupClose(panel: HTMLElement | null | undefined): void {
    if (!panel || panel.dataset.deskPopupClose === '1') return;
    panel.dataset.deskPopupClose = '1';
    let bar = panel.querySelector<HTMLElement>('.desk-popup-closebar');
    if (!bar) {
        bar = document.createElement('div');
        bar.className = 'desk-popup-closebar';
        const close = document.createElement('button');
        close.type = 'button';
        close.className = 'desk-popup-close-x';
        close.title = '关闭 (Esc)';
        close.setAttribute('aria-label', '关闭');
        close.textContent = '×';
        close.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            const own = panel.querySelector<HTMLElement>(OWN_CLOSE_SELECTOR);
            if (own && own !== close) {
                try {
                    own.click();
                    return;
                } catch { /* 回退直接移除 */ }
            }
            panel.remove();
        });
        bar.appendChild(close);
        if (panel.firstChild) panel.insertBefore(bar, panel.firstChild);
        else panel.appendChild(bar);
    }
    panel.classList.add('desk-popup-closeable');
}

function visiblePopups(doc: Document): HTMLElement[] {
    const out: HTMLElement[] = [];
    try {
        const nodes = doc.querySelectorAll<HTMLElement>(DRAWING_POPUP_SELECTOR);
        for (const node of Array.from(nodes)) {
            if (!node.isConnected) continue;
            if (node.style.display === 'none') continue;
            out.push(node);
        }
    } catch { /* ignore */ }
    return out;
}

/** 安装统一监听（只需执行一次，在 desk 启动时调用）✓ */
export function installPopupDismiss(): void {
    if (installed) return;
    if (typeof document === 'undefined') return;
    installed = true;
    const doc = document;

    const decorate = (node: Element): void => {
        try {
            if (node.matches(DRAWING_POPUP_SELECTOR)) {
                ensurePopupClose(node as HTMLElement);
            }
            node.querySelectorAll<HTMLElement>(DRAWING_POPUP_SELECTOR)
                .forEach((item) => ensurePopupClose(item));
        } catch { /* ignore */ }
    };

    const observe = (): void => {
        if (!doc.body) return;
        try {
            doc.body.querySelectorAll<HTMLElement>(DRAWING_POPUP_SELECTOR)
                .forEach((item) => ensurePopupClose(item));
            if (typeof MutationObserver === 'undefined') return;
            const observer = new MutationObserver((records) => {
                for (const record of records) {
                    const added = Array.from(record.addedNodes || []);
                    for (const node of added) {
                        if (typeof Element === 'undefined'
                            || !(node instanceof Element)) continue;
                        decorate(node);
                    }
                }
            });
            observer.observe(doc.body, { childList: true });
        } catch { /* ignore */ }
    };

    if (doc.body) observe();
    else doc.addEventListener('DOMContentLoaded', observe, { once: true });

    doc.addEventListener('keydown', (event) => {
        if (event.key !== 'Escape') return;
        const open = visiblePopups(doc);
        if (!open.length) return;
        const top = open[open.length - 1];
        top.remove();
        event.stopPropagation();
    }, true);

    doc.addEventListener('mousedown', (event) => {
        const target = event.target as Node | null;
        if (!target) return;
        const open = visiblePopups(doc);
        if (!open.length) return;
        if (open.some((panel) => panel.contains(target))) return;
        const top = open[open.length - 1];
        if (top.matches(OUTSIDE_DISMISS_SELECTOR)) {
            top.remove();
        }
    }, true);
}
