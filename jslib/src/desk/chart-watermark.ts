/**
 * 全图表水印（代码 / 名称）—— 设置与右键菜单共用同一个状态 ✓
 *
 * 水印是图表容器上的**半透明覆盖层**，不挡鼠标，不参与 K 线布局；
 * 每个图表格一个节点，切换设置时原地更新（打开着的图表立即生效 ✓）。
 */
export interface WatermarkOptions {
    on: boolean;
    mode: string;
    code: string;
    name?: string;
}

const STYLE = [
    'position:absolute',
    'inset:0',
    'display:flex',
    'align-items:center',
    'justify-content:center',
    'pointer-events:none',
    'user-select:none',
    'font-size:64px',
    'font-weight:700',
    'letter-spacing:2px',
    'opacity:0.08',
    'color:var(--desk-fg, currentColor)',
    'white-space:nowrap',
    'overflow:hidden',
    'z-index:2',
].join(';');

function directNode(host: HTMLElement): HTMLDivElement | null {
    for (const child of Array.from(host.children)) {
        if ((child as HTMLElement).classList.contains('desk-chart-watermark')) {
            return child as HTMLDivElement;
        }
    }
    return null;
}

export function updateChartWatermark(host: HTMLElement,
                                     options: WatermarkOptions): void {
    if (!host) return;
    let node = directNode(host);
    if (!options.on) {
        node?.remove();
        return;
    }
    const title = String(options.mode === 'name'
        ? (options.name || options.code) : options.code);
    if (!title) {
        node?.remove();
        return;
    }
    if (!node) {
        node = document.createElement('div');
        node.className = 'desk-chart-watermark';
        node.style.cssText = STYLE;
        const position = window.getComputedStyle(host).position;
        if (!position || position === 'static') {
            host.style.position = 'relative';
        }
        host.appendChild(node);
    }
    node.textContent = title;
}

/** 设置值 → 布尔（后端 settings 是 JSON，true / 1 / 'true' 都认 ✓） */
export function watermarkEnabled(value: unknown): boolean {
    if (value === undefined || value === null || value === '') return true;
    return !(value === false || value === 0 || value === 'false'
        || value === '0' || value === 'off');
}

export function watermarkMode(value: unknown): string {
    return String(value || 'name').toLowerCase() === 'code' ? 'code' : 'name';
}
