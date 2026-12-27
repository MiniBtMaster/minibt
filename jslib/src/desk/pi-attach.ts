/**
 * PI 助手**附件**小工具（历史图片为什么打不开的根因就在这 ✓）
 *
 * 后端 `sanitize_attachments()` 会把 dataURL 拆成 **mime + 裸 base64** 存进会话：
 *
 * ```
 *   {name:'image.png', mime:'image/png', kind:'image', data:'iVBORw0KGgo…'}
 * ```
 *
 * 实时那一条没问题（前端用的是自己手里的 dataURL），但**重启后从 `pi_history`
 * 回填**时 `img.src = item.data` 就是一段裸 base64 → 不是合法 URL →
 * 浏览器显示「图片不存在 / 文件不存在」（用户 2026-12-18 实测 ✗）。
 *
 * 所以统一走 `attachmentSrc()`：裸 base64 自动补 `data:<mime>;base64,` 前缀 ✓
 */

export interface PiAttachmentLike {
    name?: string;
    mime?: string;
    kind?: string;
    size?: number | string;
    /** dataURL 或**裸 base64**（老会话存的就是裸的 ✓） */
    data?: string;
    text?: string;
}

/** 附件 → 可直接给 `img.src` 的 dataURL（裸 base64 自动补前缀 ✓） */
export function attachmentSrc(item: PiAttachmentLike | null | undefined): string {
    const raw = String(item?.data || '');
    if (!raw) return '';
    if (raw.startsWith('data:')) return raw;          // 已经是 dataURL ✓
    const mime = String(item?.mime || '').trim() || 'image/png';
    return `data:${mime};base64,${raw}`;
}

/**
 * 附件特征 key（图片缓存的键 ✓）
 *
 * 用「kind + 名字 + 大小 + 数据头 24 字」当特征：同一个附件重复渲染命中缓存，
 * 不同附件（哪怕是同名的 image.png）也不会串 ✓
 */
export function attachmentKey(item: PiAttachmentLike | null | undefined): string {
    const data = String(item?.data || '');
    const size = String(
        item?.size === undefined || item?.size === null ? data.length : item.size);
    return [
        String(item?.kind || ''), String(item?.name || ''),
        String(item?.mime || ''), size, data.slice(0, 24),
    ].join('|');
}

/** 附件是不是「有图的图片附件」（缓存只管这类 ✓） */
export function isImageAttachment(item: PiAttachmentLike | null | undefined): boolean {
    return String(item?.kind || '') === 'image' && !!String(item?.data || '');
}
