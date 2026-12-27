/** 持仓线 / 挂单线 / 预警线左侧标签上的「操作」按钮 ✓ */
import { showMenu, type MenuItem } from './menu';

const MORE_ICON = '<svg width="12" height="12" viewBox="0 0 24 24" '
    + 'fill="currentColor" aria-hidden="true">'
    + '<circle cx="5" cy="12" r="1.8"/><circle cx="12" cy="12" r="1.8"/>'
    + '<circle cx="19" cy="12" r="1.8"/></svg>';

/**
 * 在标签右侧加一个图标按钮；鼠标移到标签上才显示 ✓
 *
 * 标签本身原本是 `pointer-events:none`（不挡图表），这里只给带按钮的标签
 * 打开 pointer-events，按钮本身仍由 CSS 控制 hover 显隐。
 */
export function addBadgeAction(
        badge: HTMLElement,
        onClick: (event: MouseEvent) => void): HTMLButtonElement {
    badge.classList.add('has-action');
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'desk-badge-action';
    button.title = '操作';
    button.innerHTML = MORE_ICON;
    button.addEventListener('mousedown', (event) => {
        event.preventDefault();
        event.stopPropagation();
    });
    button.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        onClick(event);
    });
    badge.appendChild(button);
    return button;
}

/** 在标签按钮旁打开操作菜单（锚在鼠标位置） */
export function openBadgeMenu(event: MouseEvent, items: MenuItem[]): void {
    showMenu(Math.round(event.clientX) + 2, Math.round(event.clientY) + 2,
             items);
}
