/** Floating menu shared by the quote page (right click) and the chart toolbar. */

export interface MenuItem {
    label: string;
    /** greyed-out + not clickable */
    disabled?: boolean;
    /** draw a divider above this item */
    separator?: boolean;
    run?: () => void;
    /** 鼠标悬停时预取对应页面 chunk / 样式（不改变点击行为 ✓） */
    prefetch?: () => void;
    /** 行尾的 ✕（删除这条记录等，不会触发 `run` ✓） */
    onDelete?: () => void;
    /** **二级子菜单**（有它就渲染成 `标签 ›`，hover / 点击展开 ✓） */
    submenu?: MenuItem[];
    /** 原生 tooltip（右键菜单项悬停说明 ✓） */
    title?: string;
    /** 左侧图标（SVG / HTML；指标菜单用 ✓） */
    icon?: string;
    /** 右侧快捷键提示（`Ctrl+C` / `Ctrl+X` / `Ctrl+V`，只显示不拦截 ✓） */
    shortcut?: string;
    /** 行尾状态图标（例如眼睛的显示 / 隐藏状态 ✓） */
    trailingIcon?: string;
    /** 分组标题（不可点击，TradingView 风格菜单小节标题） */
    heading?: boolean;
    /** 当前选中项（高亮 + 行尾勾） */
    selected?: boolean;
    /** 菜单文本里要强调的关键词（命中片段包 `<span class="desk-menu-hit">`） ✓ */
    highlight?: string | string[];
    /** 排除词（包 `<span class="desk-menu-hit-exclude">`，与 highlight 区分） ✓ */
    excludeHighlight?: string | string[];
    /** 动态标签：菜单打开期间每秒刷新一次（探测倒计时等） ✓ */
    dynamicLabel?: () => string | null;
    /** 行尾可点击动作按钮（收藏星标等；点击不会触发整行 run ✓） */
    trailingAction?: {
        icon: string;
        title: string;
        active?: boolean;
        onClick: (event: MouseEvent) => void;
    };
}

let current: HTMLDivElement | null = null;

function escapeMenuHtml(text: string): string {
    return text.replace(/[&<>"']/g, (ch) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    } as Record<string, string>)[ch] || ch);
}

/** 菜单文本关键词强调（返回安全 HTML；支持多个关键词，最多标 16 处） ✓
 *  include → `.desk-menu-hit`；exclude → `.desk-menu-hit-exclude` ✓ */
function highlightMenuLabel(label: string,
                            keyword?: string | string[],
                            excludeKeyword?: string | string[]): string {
    const toTokens = (value?: string | string[]): string[] => (
        (Array.isArray(value) ? value : [value])
            .map((item) => String(item || '').trim()).filter(Boolean)
            .sort((a, b) => b.length - a.length).slice(0, 8));
    const include = toTokens(keyword);
    const exclude = toTokens(excludeKeyword);
    if (!include.length && !exclude.length) return escapeMenuHtml(label);
    const lower = label.toLowerCase();
    const ranges: Array<{ start: number; end: number; cls: string }> = [];
    const collect = (tokens: string[], cls: string): void => {
        for (const token of tokens) {
            const target = token.toLowerCase();
            let cursor = 0;
            while (ranges.length < 16) {
                const index = lower.indexOf(target, cursor);
                if (index < 0) break;
                const end = index + token.length;
                const overlap = ranges.some((item) =>
                    index < item.end && end > item.start);
                if (!overlap) ranges.push({ start: index, end, cls });
                cursor = index + Math.max(1, target.length);
            }
        }
    };
    collect(include, 'desk-menu-hit');
    collect(exclude, 'desk-menu-hit-exclude');
    ranges.sort((a, b) => a.start - b.start);
    const out: string[] = [];
    let cursor = 0;
    for (const item of ranges) {
        if (item.start < cursor) continue;
        out.push(escapeMenuHtml(label.slice(cursor, item.start)));
        out.push(`<span class="${item.cls}">`);
        out.push(escapeMenuHtml(label.slice(item.start, item.end)));
        out.push('</span>');
        cursor = item.end;
    }
    out.push(escapeMenuHtml(label.slice(cursor)));
    return out.join('');
}
/** 一级菜单行 → 它展开的二级菜单（**按行登记**，收起才不会漏 ✓） */
const subMenus = new Map<HTMLElement, HTMLDivElement>();
let dismissHandler: ((event: MouseEvent) => void) | null = null;
/** 动态标签刷新器（菜单关闭时清空） ✓ */
let liveEntries: Array<{ el: HTMLElement; fn: () => string | null }> = [];
let liveTimer: number | null = null;

function stopLiveTimer(): void {
    if (liveTimer !== null && typeof window !== 'undefined') {
        window.clearInterval(liveTimer);
    }
    liveTimer = null;
}

function ensureLiveTimer(): void {
    if (liveTimer !== null || typeof window === 'undefined') return;
    liveTimer = window.setInterval(() => {
        liveEntries = liveEntries.filter((entry) => entry.el.isConnected);
        for (const entry of liveEntries) {
            try {
                const value = entry.fn();
                if (value !== null && value !== undefined) {
                    entry.el.textContent = value;
                }
            } catch { /* ignore */ }
        }
        if (!liveEntries.length) stopLiveTimer();
    }, 1000);
}

/** 收起某一行的二级菜单 ✓ */
function closeSub(owner: HTMLElement): void {
    const node = subMenus.get(owner);
    if (!node) return;
    node.remove();
    subMenus.delete(owner);
}

/** 只留 `keep` 那一行（`null` = 全收）✓
 *
 * ★ 不能把 `keep` 所在的**父级子菜单**一起收掉：三级菜单（AI 分析行情 →
 *   技术面分析 → 当前周期…）打开子菜单时，如果父菜单被移除，`row` 的
 *   `getBoundingClientRect()` 全是 0 → 子菜单飞到窗口左上角 ✗。
 *   所以祖先菜单必须保留 ✓
 */
function closeSubsExcept(keep: HTMLElement | null): void {
    for (const [owner, node] of Array.from(subMenus)) {
        if (keep && (owner === keep || node.contains(keep))) continue;
        node.remove();
        subMenus.delete(owner);
    }
}

const subNodes = (): HTMLDivElement[] => Array.from(subMenus.values());

/** 当前是否有菜单开着（PI「发送方式」菜单再按 Enter = 排队发送 ✓ 用） */
export function menuOpen(): boolean {
    return !!current;
}

export function closeMenu(): void {
    if (dismissHandler) {
        document.removeEventListener('mousedown', dismissHandler);
        dismissHandler = null;
    }
    stopLiveTimer();
    liveEntries = [];
    closeSubsExcept(null);
    current?.remove();
    current = null;
}

/**
 * 画一个菜单（`items` → DOM），返回容器 ✓
 *
 * 二级子菜单：`item.submenu` 存在时这一行右边画 `›`，hover / 点击展开一层
 * （周期菜单的 秒 / 分 / 时 / 天 就是这种结构 ✓）。
 */
function buildMenu(items: MenuItem[], className = 'desk-menu',
                  depth = 0): HTMLDivElement {
    const menu = document.createElement('div');
    menu.className = className;
    for (const item of items) {
        if (item.separator) {
            const line = document.createElement('div');
            line.className = 'desk-menu-sep';
            menu.appendChild(line);
            // ★ 用户 2026-12-25：`{label:'', separator:true}` 是**纯分隔线** →
            //   不能再画一行空菜单项（以前会多出一个空白项 ✗）
            //   ⚠ `{label:'X', separator:true}` 是「这一项**上面**加分隔线」→ 照旧 ✓
            if (!String(item.label || '').trim()) continue;
        }
        if (item.heading) {
            const heading = document.createElement('div');
            heading.className = 'desk-menu-heading';
            heading.textContent = item.label;
            menu.appendChild(heading);
            continue;
        }
        const row = document.createElement('div');
        row.className = 'desk-menu-item';
        if (item.selected) row.classList.add('selected');
        if (item.prefetch) {
            row.addEventListener('mouseenter', () => {
                try { item.prefetch?.(); } catch { /* ignore */ }
            });
        }
        if (item.title) row.title = item.title;
        if (item.icon) {
            const icon = document.createElement('span');
            icon.className = 'desk-menu-icon';
            icon.innerHTML = item.icon;
            row.appendChild(icon);
        }
        const text = document.createElement('span');
        text.className = 'desk-menu-label';
        if (item.highlight || item.excludeHighlight) {
            text.innerHTML = highlightMenuLabel(
                item.label, item.highlight, item.excludeHighlight);
        } else {
            text.textContent = item.label;
        }
        row.appendChild(text);
        if (item.dynamicLabel) {
            const fn = item.dynamicLabel;
            const initial = fn();
            if (initial !== null && initial !== undefined) {
                text.textContent = initial;
            }
            liveEntries.push({ el: text, fn });
            ensureLiveTimer();
        }
        if (item.shortcut) {
            // ★ 图标 + 文本 + **快捷键**（用户 2026-12-26：右键菜单三件套 ✓）
            const key = document.createElement('span');
            key.className = 'desk-menu-shortcut';
            key.textContent = item.shortcut;
            row.appendChild(key);
        }
        if (item.trailingIcon) {
            const icon = document.createElement('span');
            icon.className = 'desk-menu-trailing';
            icon.innerHTML = item.trailingIcon;
            row.appendChild(icon);
        }
        if (item.trailingAction) {
            const action = item.trailingAction;
            const button = document.createElement('button');
            button.type = 'button';
            button.className = 'desk-menu-trail-btn'
                + (action.active ? ' on' : '');
            button.title = action.title;
            button.setAttribute('aria-label', action.title);
            button.setAttribute('aria-pressed', action.active ? 'true' : 'false');
            button.innerHTML = action.icon;
            button.addEventListener('click', (event) => {
                event.preventDefault();
                event.stopPropagation();
                action.onClick(event);
            });
            row.appendChild(button);
        }

        if (item.submenu && item.submenu.length) {
            row.classList.add('has-submenu');
            const arrow = document.createElement('span');
            arrow.className = 'desk-menu-arrow';
            arrow.textContent = '›';
            row.appendChild(arrow);
            if (item.disabled) row.classList.add('disabled');
            // ★ 悬停状态自己记（不用 `:hover`：菜单可能在 Qt webview 里，
            //   而且测试用的 DOM stub 也没有 matches() ✓）
            let rowHover = false;
            let subHover = false;
            let hideTimer = 0;
            const scheduleHide = () => {
                window.clearTimeout(hideTimer);
                hideTimer = window.setTimeout(() => {
                    if (rowHover || subHover) return;
                    closeSub(row);
                }, 160);
            };
            const openSub = () => {
                window.clearTimeout(hideTimer);
                if (subMenus.get(row)) return;
                closeSubsExcept(row);          // 同时只留一个二级菜单 ✓
                const sub = buildMenu(item.submenu!,
                                      'desk-menu desk-menu-sub', depth + 1);
                // ★ 先放到屏幕外，避免 QtWebEngine / 首次布局时在左上角
                //   闪一下；测完尺寸再定位 ✓
                sub.style.left = '-9999px';
                sub.style.top = '-9999px';
                document.body.appendChild(sub);
                subMenus.set(row, sub);
                const place = () => {
                    if (!sub.isConnected) return;
                    const box = row.getBoundingClientRect();
                    const size = sub.getBoundingClientRect();
                    // 右侧不够 → 放到行的左边（再兜底夹进视口）✓
                    let left = box.right + 2;
                    if (left + size.width > window.innerWidth - 6) {
                        left = box.left - size.width - 2;
                    }
                    left = Math.max(6, Math.min(left,
                        window.innerWidth - size.width - 6));
                    const top = Math.max(6, Math.min(box.top - 6,
                        window.innerHeight - size.height - 6));
                    sub.style.left = `${left}px`;
                    sub.style.top = `${top}px`;
                };
                // 菜单刚挂载时尺寸 / 父行位置可能还没稳定：同步 + 下一帧 + 50ms
                // 各校正一次（特别针对「技术面」这种二级菜单）✓
                place();
                window.requestAnimationFrame?.(place);
                window.setTimeout(place, 50);
                // ★ 鼠标**离开二级菜单本身**也要收（用户实测 2026-11-17：
                //   以前只有一级行有 mouseleave，子菜单一展开就再也收不起来 ✗）
                sub.addEventListener('mouseenter', () => {
                    subHover = true;
                    window.clearTimeout(hideTimer);
                });
                sub.addEventListener('mouseleave', () => {
                    subHover = false;
                    scheduleHide();
                });
            };
            row.addEventListener('mouseenter', () => {
                rowHover = true;
                openSub();
            });
            row.addEventListener('mouseleave', () => {
                rowHover = false;
                scheduleHide();
            });
            row.addEventListener('click', (event) => {
                event.stopPropagation();
                if (subMenus.get(row)) closeSub(row);
                else openSub();
            });
        } else if (item.disabled) {
            row.classList.add('disabled');
        } else {
            row.addEventListener('click', () => {
                closeMenu();
                item.run?.();
            });
        }

        // ★ 移到**一级菜单的别的行**（尤其是不带子菜单的行）就把已展开的
        //   二级菜单收掉，否则「已保存的布局」多了会一直挡住下面的
        //   「布局管理…」等菜单项（用户实测 2026-11-17 ✗）。
        //   ⚠ 只在 `depth === 0` 上挂：二级菜单**自己的行**也挂的话，鼠标一进
        //   子菜单里任意一项就把父级子菜单收了 → 又立刻重新展开 → 菜单疯狂
        //   闪烁（用户实测 2026-11-17 第二次反馈 ✗）。
        if (depth === 0 && !row.classList.contains('has-submenu')) {
            row.addEventListener('mouseenter', () => closeSubsExcept(null));
        }

        if (item.onDelete) {
            const remove = document.createElement('button');
            remove.className = 'desk-menu-remove';
            remove.textContent = '✕';
            remove.title = '删除这条记录（文件不会删）';
            remove.addEventListener('click', (event) => {
                event.stopPropagation();       // 别触发 run ✓
                closeMenu();
                item.onDelete?.();
            });
            row.appendChild(remove);
        }
        menu.appendChild(row);
    }
    return menu;
}

/** Show `items` at viewport coordinates (keeps the menu inside the window). */
export function showMenu(x: number, y: number, items: MenuItem[]): void {
    closeMenu();
    const menu = buildMenu(items);
    document.body.appendChild(menu);
    current = menu;

    const box = menu.getBoundingClientRect();
    const left = Math.min(x, window.innerWidth - box.width - 6);
    const top = Math.min(y, window.innerHeight - box.height - 6);
    menu.style.left = `${Math.max(6, left)}px`;
    menu.style.top = `${Math.max(6, top)}px`;

    const dismiss = (event: MouseEvent) => {
        const node = event.target as Node;
        if (current && !current.contains(node)
            && !subNodes().some((sub) => sub.contains(node))) {
            closeMenu();
            document.removeEventListener('mousedown', dismiss);
        }
    };
    dismissHandler = dismiss;
    document.addEventListener('mousedown', dismiss);
}

/**
 * 以 `(x, y)` 为**右上角**画菜单（`+` 按钮用：菜单向左下展开 ✓）
 *
 * 和 `showMenu` 的区别：`showMenu` 把 `(x, y)` 当左上角，价格轴在最右边时
 * 菜单会被挤到屏幕右下角；这里让菜单右上角贴着鼠标 / `+`，更符合
 * TradingView 的价格轴菜单 ✓
 */
export function showMenuTopRight(x: number, y: number,
                                 items: MenuItem[]): void {
    closeMenu();
    const menu = buildMenu(items);
    document.body.appendChild(menu);
    current = menu;

    const box = menu.getBoundingClientRect();
    let left = x - box.width;
    let top = y;
    left = Math.max(6, Math.min(left, window.innerWidth - box.width - 6));
    top = Math.max(6, Math.min(top, window.innerHeight - box.height - 6));
    menu.style.left = `${left}px`;
    menu.style.top = `${top}px`;

    const dismiss = (event: MouseEvent) => {
        const node = event.target as Node;
        if (current && !current.contains(node)
            && !subNodes().some((sub) => sub.contains(node))) {
            closeMenu();
            document.removeEventListener('mousedown', dismiss);
        }
    };
    dismissHandler = dismiss;
    document.addEventListener('mousedown', dismiss);
}

/** Same menu, anchored under a toolbar button. */
export function showMenuBelow(anchor: HTMLElement, items: MenuItem[]): void {
    const box = anchor.getBoundingClientRect();
    showMenu(box.left, box.bottom + 2, items);
}

/** Menu anchored to the right of a vertical toolbar button (rails / 分类菜单同款 ✓). */
export function showMenuRight(anchor: HTMLElement, items: MenuItem[]): void {
    const box = anchor.getBoundingClientRect();
    showMenu(box.right + 6, box.top, items);
}
