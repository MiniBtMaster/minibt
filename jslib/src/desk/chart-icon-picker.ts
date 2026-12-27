/** 图表图标选择器（左侧画线工具栏底部入口）✓
 *
 * 三个页签：表情符号 / 贴纸 / 图标。
 * 贴纸是内置彩色 SVG，图标是单色 currentColor SVG。
 */
import {
    MARKER_ICON_GROUPS, MARKER_STICKERS, glyphIconSvg,
    stickerDataUrl, type ChartIconChoice, type ChartIconKind,
} from './chart-icon-catalog';

const STYLE_ID = 'desk-chart-icon-picker-style';
const TAB_KEY = 'minibt.desk.iconPicker.tab';
const CSS = `
.desk-ip { position: fixed; z-index: 14000; width: 306px;
  max-height: min(460px, calc(100vh - 16px)); display: flex; flex-direction: column;
  padding: 0; overflow: hidden;
  border: 1px solid var(--desk-border); border-radius: 8px;
  background: var(--desk-panel); color: var(--desk-text);
  box-shadow: 0 14px 36px rgba(0,0,0,.45); }
.desk-ip-body { flex: 1; min-height: 0; overflow: auto; padding: 8px; }
.desk-ip-title { color: var(--desk-muted); font-size: 11px;
  margin: 2px 0 6px 2px; }
.desk-ip-section { color: var(--desk-muted); font-size: 10.5px;
  letter-spacing: .04em; margin: 10px 0 5px 2px; }
.desk-ip-section:first-child { margin-top: 0; }
.desk-ip-grid { display: grid; grid-template-columns: repeat(8, 1fr);
  gap: 3px; }
.desk-ip-item { width: 31px; height: 31px; border: 0; border-radius: 5px;
  background: transparent; cursor: pointer; font-size: 21px;
  line-height: 31px; padding: 0; color: var(--desk-text);
  display: inline-flex; align-items: center; justify-content: center; }
.desk-ip-item:hover { background: var(--desk-hover); }
.desk-ip-item svg { width: 20px; height: 20px; display: block; pointer-events: none; }
.desk-ip-stickers { display: grid; grid-template-columns: repeat(3, 1fr);
  gap: 6px; }
.desk-ip-sticker { height: 82px; border: 1px solid transparent;
  border-radius: 7px; background: transparent; cursor: pointer; padding: 4px;
  display: flex; align-items: center; justify-content: center; }
.desk-ip-sticker:hover { background: var(--desk-hover);
  border-color: var(--desk-border); }
.desk-ip-sticker img { width: 72px; height: 72px; object-fit: contain;
  display: block; pointer-events: none; }
.desk-ip-tabs { display: flex; border-top: 1px solid var(--desk-border);
  background: var(--desk-panel); flex: 0 0 auto; }
.desk-ip-tab { flex: 1; height: 34px; border: 0; border-top: 2px solid transparent;
  background: transparent; color: var(--desk-muted); font-size: 12px;
  cursor: pointer; padding: 0; }
.desk-ip-tab:hover { color: var(--desk-text); background: var(--desk-hover); }
.desk-ip-tab.active { color: var(--desk-accent);
  border-top-color: var(--desk-accent); font-weight: 600; }
`;

const ICONS = [
    '😀', '😃', '😄', '😁', '😆', '😅', '😂', '🤣',
    '😊', '😇', '🙂', '🙃', '😉', '😌', '😍', '🥰',
    '😘', '😗', '😙', '😚', '😋', '😛', '😝', '😜',
    '🤪', '🤨', '🧐', '🤓', '😎', '🥳', '😏', '😒',
    '😞', '😔', '😟', '😕', '🙁', '😣', '😖', '😫',
    '😩', '🥺', '😢', '😭', '😤', '😠', '😡', '🤬',
    '🤯', '😳', '🥵', '🥶', '😱', '😨', '😰', '😥',
    '😓', '🤗', '🤔', '🤭', '🤫', '🤥', '😶', '😐',
    '😑', '😬', '🙄', '😯', '😦', '😧', '😮', '😲',
    '🥱', '😴', '🤤', '😪', '😵', '🤐', '🥴', '🤢',
    '🤮', '🤧', '😷', '🤒', '🤕', '🤑', '🤠', '😈',
    '👿', '👹', '👺', '🤡', '💩', '👻', '💀', '☠️',
    '👽', '👾', '🤖', '🎃', '😺', '😸', '😹', '😻',
    '😼', '😽', '🙀', '😿', '😾', '💋', '💌', '💘',
    '💝', '💖', '💗', '💓', '💞', '💕', '💟', '❣️',
    '❤️', '🧡', '💛', '💚', '💙', '💜', '🖤', '🤍',
];

const TABS: Array<{kind: ChartIconKind; label: string}> = [
    {kind: 'emoji', label: '表情符号'},
    {kind: 'sticker', label: '贴纸'},
    {kind: 'icon', label: '图标'},
];

let current: HTMLDivElement | null = null;
let dismiss: ((event: MouseEvent) => void) | null = null;
let activeTab: ChartIconKind = 'emoji';

function ensureStyle(): void {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement('style');
    style.id = STYLE_ID;
    style.textContent = CSS;
    document.head.appendChild(style);
}

function loadTab(): ChartIconKind {
    try {
        const saved = window.localStorage.getItem(TAB_KEY);
        if (saved === 'emoji' || saved === 'sticker' || saved === 'icon') {
            activeTab = saved;
        }
    } catch { /* ignore */ }
    return activeTab;
}

function saveTab(kind: ChartIconKind): void {
    activeTab = kind;
    try {
        window.localStorage.setItem(TAB_KEY, kind);
    } catch { /* ignore */ }
}

function close(): void {
    if (dismiss) {
        document.removeEventListener('mousedown', dismiss, true);
        dismiss = null;
    }
    current?.remove();
    current = null;
}

function pickButton(
        className: string,
        title: string,
        content: HTMLElement | string,
        onPick: () => void): HTMLButtonElement {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = className;
    button.title = title;
    if (typeof content === 'string') {
        button.innerHTML = content;
    } else {
        button.appendChild(content);
    }
    button.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        close();
        onPick();
    });
    return button;
}

function renderEmoji(onPick: (choice: ChartIconChoice) => void): DocumentFragment {
    const frag = document.createDocumentFragment();
    const title = document.createElement('div');
    title.className = 'desk-ip-section';
    title.textContent = '表情符号';
    const grid = document.createElement('div');
    grid.className = 'desk-ip-grid';
    for (const icon of ICONS) {
        grid.appendChild(pickButton('desk-ip-item', icon, icon,
            () => onPick({kind: 'emoji', value: icon, label: icon})));
    }
    frag.append(title, grid);
    return frag;
}

function renderStickers(onPick: (choice: ChartIconChoice) => void):
DocumentFragment {
    const frag = document.createDocumentFragment();
    const title = document.createElement('div');
    title.className = 'desk-ip-section';
    title.textContent = '贴纸';
    const grid = document.createElement('div');
    grid.className = 'desk-ip-stickers';
    for (const item of MARKER_STICKERS) {
        const img = document.createElement('img');
        img.src = stickerDataUrl(item.id);
        img.alt = item.label;
        img.draggable = false;
        const button = pickButton('desk-ip-sticker', item.label, img,
            () => onPick({
                kind: 'sticker', value: item.id, label: item.label,
            }));
        button.dataset.stickerId = item.id;
        grid.appendChild(button);
    }
    frag.append(title, grid);
    return frag;
}

function renderIcons(onPick: (choice: ChartIconChoice) => void):
DocumentFragment {
    const frag = document.createDocumentFragment();
    for (const group of MARKER_ICON_GROUPS) {
        const title = document.createElement('div');
        title.className = 'desk-ip-section';
        title.textContent = group.title;
        const grid = document.createElement('div');
        grid.className = 'desk-ip-grid';
        for (const item of group.items) {
            const svg = glyphIconSvg(item.id) || '';
            grid.appendChild(pickButton('desk-ip-item', item.label, svg,
                () => onPick({
                    kind: 'icon', value: item.id, label: item.label,
                })));
        }
        frag.append(title, grid);
    }
    return frag;
}

export function openChartIconPicker(
        anchor: HTMLElement,
        onPick: (choice: ChartIconChoice) => void): void {
    ensureStyle();
    close();
    const initialTab = loadTab();
    const box = document.createElement('div');
    box.className = 'desk-ip';
    const body = document.createElement('div');
    body.className = 'desk-ip-body';
    const tabs = document.createElement('div');
    tabs.className = 'desk-ip-tabs';

    const paint = (kind: ChartIconKind) => {
        body.textContent = '';
        if (kind === 'sticker') {
            body.appendChild(renderStickers(onPick));
        } else if (kind === 'icon') {
            body.appendChild(renderIcons(onPick));
        } else {
            body.appendChild(renderEmoji(onPick));
        }
        body.scrollTop = 0;
        tabs.querySelectorAll<HTMLButtonElement>('.desk-ip-tab')
            .forEach((tab) => tab.classList.toggle('active',
                tab.dataset.kind === kind));
    };

    for (const tab of TABS) {
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'desk-ip-tab';
        button.dataset.kind = tab.kind;
        button.textContent = tab.label;
        button.addEventListener('click', (event) => {
            event.preventDefault();
            event.stopPropagation();
            saveTab(tab.kind);
            paint(tab.kind);
        });
        tabs.appendChild(button);
    }

    box.append(body, tabs);
    document.body.appendChild(box);
    paint(initialTab);
    const rect = anchor.getBoundingClientRect();
    const size = box.getBoundingClientRect();
    let left = rect.right + 6;
    if (left + size.width > window.innerWidth - 8) {
        left = Math.max(8, rect.left - size.width - 6);
    }
    let top = Math.min(rect.bottom - size.height,
        window.innerHeight - size.height - 8);
    top = Math.max(8, top);
    box.style.left = `${left}px`;
    box.style.top = `${top}px`;
    current = box;
    dismiss = (event: MouseEvent) => {
        if (box.contains(event.target as Node) || anchor.contains(event.target as Node)) {
            return;
        }
        close();
    };
    window.setTimeout(() => {
        if (dismiss) document.addEventListener('mousedown', dismiss, true);
    }, 0);
}

export function closeChartIconPicker(): void {
    close();
}
