/**
 * 浏览器下载文本文件（第二十九期）：设置页导出失败记录 / 未来导出用 ✓
 *
 * 返回 true 表示已触发下载；旧内核 / 测试 stub 无 URL/Blob 时返回 false 不抛 ✓
 */
export function downloadText(
    filename: string,
    text: string,
    mime = 'application/json;charset=utf-8',
): boolean {
    try {
        if (typeof document === 'undefined' || typeof Blob === 'undefined'
            || typeof URL === 'undefined'
            || typeof URL.createObjectURL !== 'function') {
            return false;
        }
        const blob = new Blob([String(text ?? '')], { type: mime });
        const link = document.createElement('a');
        link.href = URL.createObjectURL(blob);
        link.download = String(filename || 'download.txt');
        link.style.display = 'none';
        document.body?.appendChild(link);
        link.click?.();
        link.remove?.();
        try { URL.revokeObjectURL(link.href); } catch { /* ignore */ }
        return true;
    } catch { /* ignore */ }
    return false;
}
