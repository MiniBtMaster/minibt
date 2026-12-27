/**
 * 页面「回到顶部」圆钮（策略实验室 / 资讯中心共用 ✓）。
 *
 * 复用「指标和策略」页的 `.desk-tv-top` 样式：主题色圆形 + 白色 ↑，
 * 滚过一定距离才出现，点击平滑回到滚动容器顶部。
 */
export function attachBackToTop(
    host: HTMLElement,
    scrollHost: HTMLElement,
    threshold = 120,
): HTMLButtonElement {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'desk-tv-top';
    button.innerHTML = (
        '<svg viewBox="0 0 24 24" width="20" height="20" fill="none"'
        + ' stroke="currentColor" stroke-width="2.6"'
        + ' stroke-linecap="round" stroke-linejoin="round">'
        + '<path d="M12 19V6"/><path d="M6 12l6-6 6 6"/></svg>');
    button.title = '回到顶部';
    button.setAttribute('aria-label', '回到顶部');
    button.addEventListener('click', () => {
        scrollHost.scrollTo?.({ top: 0, behavior: 'smooth' });
        scrollHost.scrollTop = 0;
    });

    const sync = (): void => {
        const scrollable = scrollHost.scrollHeight
            - scrollHost.clientHeight > 8;
        button.classList.toggle(
            'on', scrollable && scrollHost.scrollTop > threshold);
    };
    scrollHost.addEventListener('scroll', sync);
    window.addEventListener('resize', sync);
    host.appendChild(button);
    sync();
    return button;
}
