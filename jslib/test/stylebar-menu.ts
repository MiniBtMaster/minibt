/** 测试辅助：打开画线悬浮条「更多」菜单并读取 / 点击菜单项 ✓ */
export function openStyleBarMore(box: any): Array<{ row: any; label: string }> {
    const doc = (globalThis as any).document;
    const bar = box?.styleBar
        || doc.body.querySelector('.drawing-style-bar');
    const more = bar?.querySelector?.('.drawing-style-more');
    if (!more) return [];
    more.click();
    const menus = doc.body.querySelectorAll('.desk-menu') || [];
    const menu = menus[menus.length - 1];
    if (!menu) return [];
    const rows = menu.querySelectorAll('.desk-menu-item') || [];
    return rows.map((row: any) => ({
        row,
        label: String(row.querySelector?.('.desk-menu-label')
            ?.textContent || ''),
    }));
}

export function styleBarMenuLabels(box: any): string[] {
    return openStyleBarMore(box).map((item) => item.label);
}

export function clickStyleBarMenu(box: any, key: string): boolean {
    const items = openStyleBarMore(box);
    const hit = items.find((item) => item.label === key
        || item.label.startsWith(key));
    if (!hit) return false;
    hit.row.click();
    return true;
}
