/**
 * PI 助手的**图片浏览器**（翻页看粘贴进来的所有图）✓
 *
 * 用户 2026-12-17 要求：
 *   「在 PI 助手粘贴图片上去时，在对话框上面会有一个 image.png 的图片标签，
 *    这个图片标签请添加一个功能，就是双击时在 PI 助手里面可以浏览这个图表
 *    （PI 助手已经支持图片预览了），如果有多个图片，当进入浏览图片界面后，
 *    可以通过翻页对这里粘贴的所有图片进行翻页浏览」
 *
 * 以前附件缩略图只能 ✕ 删掉（消息里的图点一下开新窗口）→ 现在：
 *   * 双击附件标签 / 点消息里的缩略图 → 在 PI 里面打开大图（全屏遮罩）；
 *   * 左上角 `1 / 3` + ‹ › 翻页按钮 + 键盘 ← → 翻页、Esc 关闭 ✓
 */
import { attachmentSrc } from './pi-attach';

export interface PiImageEntry {
    name: string;
    /** dataURL（粘贴 / 上传后的图片都是 dataURL ✓） */
    src: string;
}

export interface PiImageViewer {
    element: HTMLElement;
    /** 当前是第几张（0 起） */
    index: number;
    count: number;
    next(): void;
    prev(): void;
    goto(index: number): void;
    close(): void;
}

export interface PiImageViewerOptions {
    /** 挂到哪个容器（默认 `document.body` ✓） */
    host?: HTMLElement;
    /** 关闭时回调 */
    onClose?: () => void;
}

/** 翻页：循环（到最后一张再往后 → 第一张 ✓） */
export function pageIndex(index: number, count: number, delta: number): number {
    if (!count || count < 1) return 0;
    const total = Math.floor(count);
    const start = Math.max(0, Math.min(total - 1, Math.floor(Number(index) || 0)));
    const step = Math.trunc(Number(delta) || 0);
    return ((start + step) % total + total) % total;
}

/** 从附件列表里挑出图片（附件条 / 消息气泡共用 ✓） */
export function imageEntriesOf(attachments: Array<{
    name?: string; kind?: string; data?: string;
}> | null | undefined): PiImageEntry[] {
    const out: PiImageEntry[] = [];
    for (const item of attachments || []) {
        if (String(item?.kind || '') !== 'image') continue;
        // ★ 老会话里 `data` 是**裸 base64** → 必须补成 dataURL 才画得出来 ✓
        const src = attachmentSrc(item as never);
        if (!src) continue;
        out.push({ name: String(item?.name || 'image.png'), src });
    }
    return out;
}

/** 某条附件在「图片列表」里的下标（不是图片 → -1 ✓） */
export function imageIndexOf(attachments: Array<{
    name?: string; kind?: string; data?: string;
}> | null | undefined, attachmentIndex: number): number {
    let seen = -1;
    const rows = attachments || [];
    for (let index = 0; index < rows.length; index += 1) {
        const item = rows[index];
        if (String(item?.kind || '') !== 'image' || !item?.data) continue;
        seen += 1;
        if (index === attachmentIndex) return seen;
    }
    return -1;
}

let activeViewer: PiImageViewer | null = null;

/** 现在有没有开着图片浏览器（PI 里快捷键要避让 ✓） */
export function imageViewerOpen(): boolean {
    return !!activeViewer;
}

/** 关掉正在开的图片浏览器（切换会话 / 页面销毁时用 ✓） */
export function closeImageViewer(): void {
    activeViewer?.close();
}

/**
 * 打开图片浏览器 ✓
 *
 * @param images 全部图片（按附件顺序）
 * @param start  从第几张开始（越界自动夹住）
 */
export function openImageViewer(
        images: PiImageEntry[],
        start = 0,
        options: PiImageViewerOptions = {}): PiImageViewer | null {
    const rows = (images || []).filter((item) => item && item.src);
    if (!rows.length) return null;
    // 同一时间只开一个 ✓
    activeViewer?.close();
    const host = options.host
        || (typeof document !== 'undefined' ? document.body : null);
    if (!host) return null;

    const element = document.createElement('div');
    element.className = 'desk-pi-image-viewer';
    element.setAttribute('role', 'dialog');
    element.setAttribute('aria-label', 'PI 图片浏览');

    // 顶栏：文件名 + 计数 + 翻页 + 关闭
    const bar = document.createElement('div');
    bar.className = 'desk-pi-viewer-bar';
    const name = document.createElement('span');
    name.className = 'desk-pi-viewer-name';
    const counter = document.createElement('span');
    counter.className = 'desk-pi-viewer-counter';
    const prev = document.createElement('button');
    prev.type = 'button';
    prev.className = 'desk-pi-viewer-btn desk-pi-viewer-prev';
    prev.textContent = '‹';
    prev.title = '上一张（←）';
    const next = document.createElement('button');
    next.type = 'button';
    next.className = 'desk-pi-viewer-btn desk-pi-viewer-next';
    next.textContent = '›';
    next.title = '下一张（→）';
    const close = document.createElement('button');
    close.type = 'button';
    close.className = 'desk-pi-viewer-btn desk-pi-viewer-close';
    close.textContent = '✕';
    close.title = '关闭（Esc）';
    bar.append(name, counter, prev, next, close);

    const stage = document.createElement('div');
    stage.className = 'desk-pi-viewer-stage';
    const image = document.createElement('img');
    image.className = 'desk-pi-viewer-image';
    image.draggable = false;
    stage.appendChild(image);
    element.append(bar, stage);

    let index = Math.max(0, Math.min(rows.length - 1, Math.floor(Number(start) || 0)));

    const paint = (): void => {
        const item = rows[index] || { name: '', src: '' };
        image.src = item.src;
        image.alt = item.name;
        name.textContent = item.name;
        name.title = item.name;
        counter.textContent = `${index + 1} / ${rows.length}`;
        // 只有一张 → 翻页按钮置灰（数量 > 1 才用得上 ✓）
        const single = rows.length <= 1;
        prev.disabled = single;
        next.disabled = single;
        prev.style.visibility = single ? 'hidden' : '';
        next.style.visibility = single ? 'hidden' : '';
    };

    const viewer: PiImageViewer = {
        element, index, count: rows.length,
        goto(target: number): void {
            const parsed = Number(target);
            if (!Number.isFinite(parsed)) return;
            index = ((Math.trunc(parsed) % rows.length) + rows.length) % rows.length;
            viewer.index = index;
            paint();
        },
        next(): void {
            index = pageIndex(index, rows.length, 1);
            viewer.index = index;
            paint();
        },
        prev(): void {
            index = pageIndex(index, rows.length, -1);
            viewer.index = index;
            paint();
        },
        close(): void {
            detachKeys();
            try { element.remove(); } catch { /* ignore */ }
            if (activeViewer === viewer) activeViewer = null;
            options.onClose?.();
        },
    };

    const onKey = (event: KeyboardEvent): void => {
        const key = String(event.key || '');
        if (key === 'Escape') {
            event.preventDefault?.();
            viewer.close();
            return;
        }
        if (key === 'ArrowLeft' || key === 'PageUp') {
            event.preventDefault?.();
            viewer.prev();
            return;
        }
        if (key === 'ArrowRight' || key === 'PageDown' || key === ' ') {
            event.preventDefault?.();
            viewer.next();
        }
    };
    const detachKeys = (): void => {
        if (typeof window !== 'undefined'
            && typeof window.removeEventListener === 'function') {
            try {
                window.removeEventListener('keydown', onKey as never);
            } catch { /* ignore */ }
        }
    };
    if (typeof window !== 'undefined'
        && typeof window.addEventListener === 'function') {
        try {
            window.addEventListener('keydown', onKey as never);
        } catch { /* ignore */ }
    }

    prev.addEventListener('click', (event) => {
        (event as { stopPropagation?: () => void })?.stopPropagation?.();
        viewer.prev();
    });
    next.addEventListener('click', (event) => {
        (event as { stopPropagation?: () => void })?.stopPropagation?.();
        viewer.next();
    });
    close.addEventListener('click', (event) => {
        (event as { stopPropagation?: () => void })?.stopPropagation?.();
        viewer.close();
    });
    // 点空白处（不是图片 / 按钮）→ 关闭 ✓
    element.addEventListener('click', (event) => {
        const target = (event as { target?: unknown }).target;
        if (target === stage || target === element) viewer.close();
    });
    // 图片上滚轮 → 上一张 / 下一张 ✓
    stage.addEventListener('wheel', (event) => {
        const delta = Number((event as { deltaY?: number }).deltaY || 0);
        if (!delta) return;
        event.preventDefault?.();
        if (delta > 0) viewer.next(); else viewer.prev();
    });

    paint();
    host.appendChild(element);
    activeViewer = viewer;
    return viewer;
}
