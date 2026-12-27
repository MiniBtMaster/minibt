/** 判断当前焦点是不是在输入框里（空格 / 快捷键应正常输入 ✓）
 *
 * 独立小模块：图表页热键守卫要在核心包里用，而键盘精灵本体已移到
 * 按需加载的 `desk-chart-dialogs.js`（`chart-dialogs-lazy` 代理）✓ */
export function isTypingTarget(target: EventTarget | null): boolean {
    const node = target as HTMLElement | null;
    if (!node) return false;
    const tag = String(node.tagName || '').toUpperCase();
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return true;
    return !!node.isContentEditable;
}
