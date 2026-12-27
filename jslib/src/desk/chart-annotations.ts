/**
 * TradingView 风格的「添加标记」菜单与文本 / 笔记注解。
 *
 * lightweight-charts 原生只支持 K 线上的 4 种 marker（arrowUp / arrowDown /
 * circle / square，位置固定 aboveBar / belowBar / inBar）。其余注解统一用
 * DOM 覆盖层（与 emoji / 贴纸图标同一套坐标系），支持平移缩放跟随、拖动、
 * 持久化与删除；因此不依赖 LWC 的 drawing primitive。
 */
import { showMenuRight, type MenuItem } from './menu';

export type AnnotationType =
    'text' | 'note' | 'price-note' | 'pin' | 'table' | 'callout'
    | 'comment' | 'price-label' | 'signpost' | 'flag' | 'image';

export interface AnnotationPick {
    noteType: AnnotationType;
    text?: string;
    color?: string;
    fontSize?: number;
    fontWeight?: 'normal' | 'bold';
    image?: string;
    table?: string[][];
}

export interface AnnotationRecord {
    noteType?: AnnotationType;
    time?: number;
    price?: number;
    text?: string;
    color?: string;
    fontSize?: number;
    fontWeight?: 'normal' | 'bold';
    image?: string;
    table?: string[][];
    pane?: string;
    id?: string;
}

const svg = (body: string): string =>
    `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" `
    + `stroke="currentColor" stroke-width="1.7" stroke-linecap="round" `
    + `stroke-linejoin="round" aria-hidden="true">${body}</svg>`;

const ICONS: Record<AnnotationType | 'kline', string> = {
    kline: svg(
        '<path d="M7 4v16M5 7h4v8H5zM17 3v18M15 8h4v7h-4z"/>'),
    text: svg(
        '<path d="M5 6h14M12 6v13M8.5 19h7"/>'),
    note: svg(
        '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/>'
        + '<path d="M9 12h7M9 16h5"/>'),
    'price-note': svg(
        '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/>'
        + '<path d="M12 10v7M14 11.5c0-.8-.9-1.5-2-1.5s-2 .7-2 1.5'
        + ' .9 1.3 2 1.5 2 .7 2 1.5-.9 1.5-2 1.5-2-.7-2-1.5"/>'),
    pin: svg(
        '<path d="M12 21s6-5.2 6-10a6 6 0 1 0-12 0c0 4.8 6 10 6 10z"/>'
        + '<circle cx="12" cy="11" r="2.2"/>'),
    table: svg(
        '<rect x="3" y="5" width="18" height="14" rx="1"/>'
        + '<path d="M3 10h18M3 14h18M9 5v14M15 5v14"/>'),
    callout: svg(
        '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h5"/>'),
    comment: svg(
        '<path d="M4 5h16v11H9l-5 4z"/><path d="M8 9h8M8 12h6"/>'),
    'price-label': svg(
        '<path d="M4 12V5h7l9 9-7 7z"/><circle cx="8" cy="9" r="1.4"/>'),
    signpost: svg(
        '<path d="M12 3v18"/><path d="M5 6h12l2 3-2 3H5z"/>'
        + '<path d="M19 14H7l-2 3 2 3h12z"/>'),
    flag: svg(
        '<path d="M6 21V4"/><path d="M6 5h11l-2 4 2 4H6z"/>'),
    image: svg(
        '<rect x="3" y="5" width="18" height="14" rx="2"/>'
        + '<circle cx="8" cy="10" r="1.5"/><path d="M4 17l5-4 3 2 3-3 5 5"/>'),
};

export const ANNOTATION_META: Record<AnnotationType, {
    label: string; defaultText: string; color: string; icon: string;
}> = {
    text: {label: '文字', defaultText: '文字', color: '#2962ff', icon: ICONS.text},
    note: {label: '笔记', defaultText: '笔记', color: '#f59e0b', icon: ICONS.note},
    'price-note': {
        label: '价格笔记', defaultText: '价格笔记', color: '#f59e0b',
        icon: ICONS['price-note'],
    },
    pin: {label: '置顶', defaultText: '置顶', color: '#ef5350', icon: ICONS.pin},
    table: {label: '表格', defaultText: '', color: '#2962ff', icon: ICONS.table},
    callout: {
        label: '标注', defaultText: '标注', color: '#2962ff', icon: ICONS.callout,
    },
    comment: {
        label: '评论', defaultText: '评论', color: '#26a69a', icon: ICONS.comment,
    },
    'price-label': {
        label: '价格标签', defaultText: '价格标签', color: '#2962ff',
        icon: ICONS['price-label'],
    },
    signpost: {
        label: '指示牌', defaultText: '指示牌', color: '#f59e0b',
        icon: ICONS.signpost,
    },
    flag: {label: '旗标', defaultText: '旗标', color: '#ef5350', icon: ICONS.flag},
    image: {label: '图片', defaultText: '', color: '#2962ff', icon: ICONS.image},
};

export const DEFAULT_TABLE: string[][] = [
    ['标题', '内容'],
    ['', ''],
];

/** 图片注解默认显示宽度（缩放倍数 `iconScale` 以它为基准）✓ */
export const IMAGE_BASE_WIDTH = 180;

export function annotationLabel(record: AnnotationRecord): string {
    const type = record.noteType;
    if (type && ANNOTATION_META[type]) {
        const meta = ANNOTATION_META[type];
        // ★ 图片注解只显示图片，不携带文件名 / 图表名 ✓
        if (type === 'image') return meta.label;
        const text = String(record.text || '').trim();
        return text ? `${meta.label} ${text.slice(0, 24)}` : meta.label;
    }
    return '';
}

export interface MarkerMenuHandlers {
    onKlineMarker: () => void;
    onAnnotation: (pick: AnnotationPick) => void;
    onClear?: () => void;
    onError?: (message: string) => void;
}

export function markerMenuItems(handlers: MarkerMenuHandlers): MenuItem[] {
    const items: MenuItem[] = [
        {
            label: 'K线图标记',
            title: '位置固定为 K 线上方 / 下方 / 内部 3 种（与 TradingView 自由拖放不同）',
            icon: ICONS.kline,
            run: handlers.onKlineMarker,
        },
        {label: '文本和笔记', heading: true},
    ];
    const types: AnnotationType[] = [
        'text', 'note', 'price-note', 'pin', 'table', 'callout',
        'comment', 'price-label', 'signpost', 'flag',
    ];
    for (const type of types) {
        const meta = ANNOTATION_META[type];
        items.push({
            label: meta.label,
            icon: meta.icon,
            run: () => handlers.onAnnotation({
                noteType: type,
                text: meta.defaultText,
                color: meta.color,
                ...(type === 'table'
                    ? {table: DEFAULT_TABLE.map((row) => [...row])} : {}),
            }),
        });
    }
    items.push({label: '内容', heading: true});
    items.push({
        label: '图片',
        icon: ANNOTATION_META.image.icon,
        run: () => pickAnnotationImage((image) => {
            handlers.onAnnotation({
                noteType: 'image',
                image,
                text: '',
                color: ANNOTATION_META.image.color,
            });
        }, handlers.onError),
    });
    if (handlers.onClear) {
        items.push({label: '清除标记', separator: true, run: handlers.onClear});
    }
    return items;
}

export function openMarkerMenu(anchor: HTMLElement,
                               handlers: MarkerMenuHandlers): void {
    showMenuRight(anchor, markerMenuItems(handlers));
}

export function pickAnnotationImage(
    onPick: (dataUrl: string) => void,
    onError?: (message: string) => void): void {
    const input = document.createElement('input');
    input.type = 'file';
    input.accept = 'image/*';
    input.style.display = 'none';
    document.body.appendChild(input);
    const cleanup = (): void => {
        try { input.remove(); } catch { /* ignore */ }
    };
    input.addEventListener('change', () => {
        const file = input.files && input.files[0];
        cleanup();
        if (!file) return;
        if (file.size > 1.5 * 1024 * 1024) {
            onError?.('图片过大（请小于 1.5MB）');
            return;
        }
        const reader = new FileReader();
        reader.onload = () => {
            const data = String(reader.result || '');
            if (!data) {
                onError?.('图片读取失败');
                return;
            }
            onPick(data);
        };
        reader.onerror = () => onError?.('图片读取失败');
        reader.readAsDataURL(file);
    });
    input.click();
    window.setTimeout(cleanup, 30000);
}

function normalizeTable(value: unknown): string[][] {
    if (!Array.isArray(value) || !value.length) {
        return DEFAULT_TABLE.map((row) => [...row]);
    }
    const rows = value.slice(0, 12).map((row) => (
        Array.isArray(row) ? row.slice(0, 8).map((cell) => String(cell ?? '')) : ['']
    ));
    const cols = Math.max(1, ...rows.map((row) => row.length));
    return rows.map((row) => {
        const next = row.slice();
        while (next.length < cols) next.push('');
        return next;
    });
}

function applyTextStyle(el: HTMLElement, record: AnnotationRecord): void {
    const size = Math.max(8, Math.min(40, Number(record.fontSize) || 13));
    el.style.fontSize = `${size}px`;
    el.style.fontWeight = record.fontWeight === 'bold' ? '700' : '400';
}

export interface AnnotationNodeOptions {
    formatPrice?: (value: number) => string;
    onChange?: (record: AnnotationRecord) => void;
}

export function createAnnotationNode(
    record: AnnotationRecord,
    opts: AnnotationNodeOptions = {},
): HTMLElement {
    const type: AnnotationType = record.noteType && ANNOTATION_META[record.noteType]
        ? record.noteType : 'text';
    const meta = ANNOTATION_META[type];
    const root = document.createElement('div');
    root.className = `desk-note desk-note-${type}`;
    root.dataset.noteType = type;
    root.dataset.annotation = '1';
    root.style.setProperty('--note-color', record.color || meta.color);
    applyTextStyle(root, record);

    const bindTextEdit = (el: HTMLElement, placeholder: string): void => {
        el.classList.add('desk-note-text');
        el.dataset.noteEdit = '1';
        el.spellcheck = false;
        el.textContent = String(record.text ?? '');
        if (!el.textContent) el.dataset.placeholder = placeholder;
        let editing = false;
        let old = '';
        el.addEventListener('dblclick', (event: MouseEvent) => {
            if (editing) return;
            event.preventDefault();
            event.stopPropagation();
            editing = true;
            old = el.textContent || '';
            el.contentEditable = 'true';
            el.classList.add('editing');
            el.focus();
            try {
                const range = document.createRange();
                range.selectNodeContents(el);
                const selection = window.getSelection();
                selection?.removeAllRanges();
                selection?.addRange(range);
            } catch { /* ignore */ }
        });
        el.addEventListener('keydown', (event: KeyboardEvent) => {
            if (!editing) return;
            if (event.key === 'Escape') {
                event.preventDefault();
                el.textContent = old;
                el.blur();
            } else if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                el.blur();
            }
        });
        el.addEventListener('blur', () => {
            if (!editing) return;
            editing = false;
            el.contentEditable = 'false';
            el.classList.remove('editing');
            const text = String(el.innerText || '').replace(/\n+$/, '');
            record.text = text;
            if (!text) {
                el.textContent = '';
                el.dataset.placeholder = placeholder;
            } else {
                el.textContent = text;
            }
            opts.onChange?.(record);
        });
    };

    const iconSpan = (svgText: string): HTMLSpanElement => {
        const span = document.createElement('span');
        span.className = 'desk-note-icon';
        span.innerHTML = svgText;
        return span;
    };

    if (type === 'text') {
        root.classList.add('desk-note-text-only');
        const text = document.createElement('div');
        bindTextEdit(text, '输入文字');
        root.appendChild(text);
        return root;
    }
    if (type === 'price-label') {
        const text = document.createElement('div');
        bindTextEdit(text, '价格标签');
        root.appendChild(text);
        return root;
    }
    if (type === 'pin' || type === 'signpost' || type === 'flag') {
        root.classList.add('desk-note-marker');
        root.appendChild(iconSpan(meta.icon));
        const text = document.createElement('div');
        bindTextEdit(text, meta.label);
        root.appendChild(text);
        return root;
    }
    if (type === 'callout') {
        root.classList.add('desk-note-bubble-wrap');
        const bubble = document.createElement('div');
        bubble.className = 'desk-note-bubble';
        const text = document.createElement('div');
        bindTextEdit(text, '标注');
        bubble.appendChild(text);
        root.appendChild(bubble);
        return root;
    }
    if (type === 'table') {
        root.classList.add('desk-note-card', 'desk-note-table');
        const head = document.createElement('div');
        head.className = 'desk-note-head desk-note-drag-handle';
        head.appendChild(iconSpan(meta.icon));
        const title = document.createElement('div');
        title.className = 'desk-note-title';
        title.textContent = meta.label;
        head.appendChild(title);
        root.appendChild(head);
        const wrap = document.createElement('div');
        wrap.className = 'desk-note-table-wrap';
        const table = normalizeTable(record.table);
        record.table = table;
        const tbl = document.createElement('table');
        table.forEach((row, rowIndex) => {
            const tr = document.createElement('tr');
            row.forEach((cell, colIndex) => {
                const td = document.createElement('td');
                td.textContent = cell;
                td.contentEditable = 'true';
                td.spellcheck = false;
                td.addEventListener('pointerdown', (event: Event) =>
                    event.stopPropagation());
                td.addEventListener('keydown', (event: KeyboardEvent) => {
                    if (event.key === 'Escape'
                            || (event.key === 'Enter' && !event.shiftKey)) {
                        event.preventDefault();
                        td.blur();
                    }
                });
                td.addEventListener('blur', () => {
                    table[rowIndex][colIndex] = String(td.innerText || '');
                    record.table = table;
                    opts.onChange?.(record);
                });
                tr.appendChild(td);
            });
            tbl.appendChild(tr);
        });
        wrap.appendChild(tbl);
        root.appendChild(wrap);
        return root;
    }
    if (type === 'image') {
        root.classList.add('desk-note-image-wrap');
        const scale = Math.max(0.25, Math.min(8,
            Number(record.iconScale) || 1));
        root.style.width = `${Math.round(IMAGE_BASE_WIDTH * scale)}px`;
        root.draggable = false;
        root.addEventListener('dragstart', (event: Event) =>
            event.preventDefault());
        const img = document.createElement('img');
        img.className = 'desk-note-image';
        img.src = String(record.image || '');
        // ★ 图片只看图，不显示文件名 / 图表名，也不带文字说明 ✓
        img.alt = '';
        img.draggable = false;
        img.addEventListener('dragstart', (event: Event) =>
            event.preventDefault());
        root.appendChild(img);
        return root;
    }

    root.classList.add('desk-note-card');
    const head = document.createElement('div');
    head.className = 'desk-note-head';
    head.appendChild(iconSpan(meta.icon));
    const title = document.createElement('div');
    title.className = 'desk-note-title';
    let titleText = meta.label;
    const price = Number(record.price);
    if (type === 'price-note' && Number.isFinite(price)) {
        const formatted = opts.formatPrice ? opts.formatPrice(price) : String(price);
        titleText = `${meta.label} · ${formatted}`;
    }
    title.textContent = titleText;
    head.appendChild(title);
    root.appendChild(head);
    const body = document.createElement('div');
    body.className = 'desk-note-body';
    const text = document.createElement('div');
    bindTextEdit(text, meta.label);
    body.appendChild(text);
    root.appendChild(body);
    return root;
}
