/** 复制文本到剪贴板（第二十九期）：异步 clipboard 优先，旧内核回退 textarea ✓ */
export function copyText(text: string): boolean {
    const value = String(text ?? '');
    if (!value) return false;
    try {
        const nav = typeof navigator !== 'undefined' ? navigator : null;
        if (nav?.clipboard?.writeText) {
            void nav.clipboard.writeText(value).catch(() => undefined);
            return true;
        }
    } catch { /* fall through */ }
    try {
        if (typeof document === 'undefined' || !document.body) return false;
        const area = document.createElement('textarea');
        area.value = value;
        area.setAttribute('readonly', 'readonly');
        area.style.cssText = 'position:fixed;left:-9999px;top:0;opacity:0;';
        document.body.appendChild(area);
        area.select?.();
        const ok = typeof document.execCommand === 'function'
            ? !!document.execCommand('copy') : false;
        area.remove();
        return ok;
    } catch { /* ignore */ }
    return false;
}
