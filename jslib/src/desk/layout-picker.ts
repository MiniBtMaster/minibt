/**
 * TradingView 风格布局图标 + 46 宫格选择器 ✓
 *
 * 图标不是 92 张图片，而是从同一份 `DeskLayoutSpec.cells` 生成 SVG：
 * 深色 / 浅色只由当前主题的 `currentColor` 决定，主题切换不需要换资源。
 */
import type { DeskLayoutSpec } from './layout-spec';

/** 生成一个布局预览 SVG（不带事件，picker / 工具栏共用 ✓） */
export function layoutIconSvg(spec: DeskLayoutSpec, className = ''): string {
    const cols = Math.max(1, spec.cols || 1);
    const rows = Math.max(1, spec.rows || 1);
    const pad = 2.2;
    const box = 20;
    const cw = box / cols;
    const ch = box / rows;
    const cells = (spec.cells || []).map(([c, r, cs, rs]) => {
        const x = pad + c * cw + 0.6;
        const y = pad + r * ch + 0.6;
        const w = Math.max(1, cw * Math.max(1, cs) - 1.2);
        const h = Math.max(1, ch * Math.max(1, rs) - 1.2);
        return `<rect x="${x}" y="${y}" width="${w}" height="${h}" `
            + 'rx="0.8" fill="none" stroke="currentColor" stroke-width="1.15"/>';
    }).join('');
    return `<svg class="desk-layout-icon ${className}" viewBox="0 0 24 24" `
        + 'width="22" height="22" aria-hidden="true">'
        + `<rect x="${pad}" y="${pad}" width="${box}" height="${box}" `
        + 'rx="2" fill="none" stroke="currentColor" stroke-width="1.15"/>'
        + cells + '</svg>';
}

export interface LayoutPickerSaved {
    label: string;
    disabled?: boolean;
    run: () => void;
}

export interface LayoutPickerAction {
    label: string;
    disabled?: boolean;
    run: () => void;
}

export interface LayoutPickerOptions {
    layouts: DeskLayoutSpec[];
    currentKey?: string;
    /** 当前策略需要的格数：少于它的布局禁用 ✓ */
    strategyCells?: number;
    saved?: LayoutPickerSaved[];
    actions?: LayoutPickerAction[];
    onPick: (spec: DeskLayoutSpec) => void;
}

/** 一个能同时放 46 个图标的下拉；9 列 × 最多 6 行 ✓ */
export function openLayoutPicker(anchor: HTMLElement,
                                 options: LayoutPickerOptions): HTMLElement {
    const old = document.querySelector('.desk-layout-picker');
    old?.remove();

    const panel = document.createElement('div');
    panel.className = 'desk-layout-picker';
    const head = document.createElement('div');
    head.className = 'desk-layout-picker-head';
    head.textContent = '布局';
    const close = document.createElement('button');
    close.className = 'desk-layout-picker-close';
    close.textContent = '✕';
    close.title = '关闭';
    head.appendChild(close);
    panel.appendChild(head);

    const grid = document.createElement('div');
    grid.className = 'desk-layout-grid';
    for (const spec of options.layouts) {
        const button = document.createElement('button');
        button.className = 'desk-layout-choice'
            + (spec.key === options.currentKey ? ' on' : '');
        button.dataset.key = spec.key;
        button.title = `${spec.label}（${spec.cells.length} 格）`;
        button.innerHTML = layoutIconSvg(spec);
        const count = spec.cells.length;
        button.disabled = !!options.strategyCells
            && count < options.strategyCells;
        if (button.disabled) {
            button.title += `；策略需要 ${options.strategyCells} 格`;
        }
        button.addEventListener('click', () => {
            if (button.disabled) return;
            options.onPick(spec);
            dismiss();
        });
        grid.appendChild(button);
    }
    panel.appendChild(grid);

    if (options.saved && options.saved.length) {
        const label = document.createElement('div');
        label.className = 'desk-layout-picker-label';
        label.textContent = '已保存的布局';
        panel.appendChild(label);
        for (const item of options.saved) {
            const button = document.createElement('button');
            button.className = 'desk-layout-action';
            button.textContent = item.label;
            button.disabled = !!item.disabled;
            button.addEventListener('click', () => {
                if (button.disabled) return;
                item.run();
                dismiss();
            });
            panel.appendChild(button);
        }
    }

    if (options.actions && options.actions.length) {
        const line = document.createElement('div');
        line.className = 'desk-layout-picker-sep';
        panel.appendChild(line);
        for (const item of options.actions) {
            const button = document.createElement('button');
            button.className = 'desk-layout-action';
            button.textContent = item.label;
            button.disabled = !!item.disabled;
            button.addEventListener('click', () => {
                if (button.disabled) return;
                item.run();
                dismiss();
            });
            panel.appendChild(button);
        }
    }

    document.body.appendChild(panel);
    // 放在按钮下方；靠近右/下边缘时自动翻到上方 / 左移 ✓
    const rect = anchor.getBoundingClientRect();
    const width = panel.offsetWidth || 360;
    const height = panel.offsetHeight || 320;
    let left = Math.min(rect.left, window.innerWidth - width - 8);
    let top = rect.bottom + 6;
    if (top + height > window.innerHeight - 8) {
        top = Math.max(8, rect.top - height - 6);
    }
    panel.style.left = `${Math.max(8, left)}px`;
    panel.style.top = `${top}px`;

    const dismiss = () => {
        document.removeEventListener('mousedown', onOutside, true);
        document.removeEventListener('keydown', onKey, true);
        panel.remove();
    };
    const onOutside = (event: MouseEvent) => {
        const target = event.target as Node | null;
        if (target && (panel.contains(target) || anchor.contains(target))) {
            return;
        }
        dismiss();
    };
    const onKey = (event: KeyboardEvent) => {
        if (event.key === 'Escape') dismiss();
    };
    close.addEventListener('click', dismiss);
    // 下一拍挂，避免本次点击立刻把自己关掉 ✓
    window.setTimeout(() => {
        document.addEventListener('mousedown', onOutside, true);
        document.addEventListener('keydown', onKey, true);
    }, 0);
    return panel;
}
