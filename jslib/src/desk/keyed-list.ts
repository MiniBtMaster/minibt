/**
 * P0-3：按 key 增量更新列表（建一次骨架 + 按 key 更新节点值）。
 *
 * 以前 `host.innerHTML = rows.map(...).join('')` 每拍重建整张表：
 * 节点全销毁 → 事件失效 / 滚动位置抖动 / 整表 Recalculate Style。
 * 这里维护 `key → 节点` 缓存：
 *
 *   - 已有 key：只调用 `update`（更新文本 / class），不换节点；
 *   - 新增 key：调 `create` 一次，然后插到正确位置；
 *   - 消失 key：从 DOM 移除并释放缓存；
 *   - 顺序变化：用 `insertBefore` 最小移动（不重建）。
 */

export interface KeyedListOptions<T> {
    key: (item: T, index: number) => string;
    create: (item: T, index: number) => HTMLElement;
    update: (node: HTMLElement, item: T, index: number) => void;
}

export class KeyedList<T> {
    private nodes = new Map<string, HTMLElement>();
    private keysOrder: string[] = [];

    constructor(private readonly host: HTMLElement,
                private readonly options: KeyedListOptions<T>) {}

    get size(): number {
        return this.nodes.size;
    }

    get(key: string): HTMLElement | undefined {
        return this.nodes.get(key);
    }

    keys(): string[] {
        return [...this.keysOrder];
    }

    sync(items: T[]): void {
        const list = Array.isArray(items) ? items : [];
        const nextKeys: string[] = [];
        for (let index = 0; index < list.length; index += 1) {
            nextKeys.push(String(this.options.key(list[index], index)));
        }
        const wanted = new Set(nextKeys);
        for (const [key, node] of Array.from(this.nodes.entries())) {
            if (!wanted.has(key)) {
                node.remove();
                this.nodes.delete(key);
            }
        }
        // 从后往前插：`next` 是当前节点后面应该紧跟的那个节点 ✓
        let next: Node | null = null;
        for (let index = list.length - 1; index >= 0; index -= 1) {
            const item = list[index];
            const key = nextKeys[index];
            let node = this.nodes.get(key);
            if (!node) {
                node = this.options.create(item, index);
                this.nodes.set(key, node);
            }
            this.options.update(node, item, index);
            if (node.parentNode !== this.host || node.nextSibling !== next) {
                this.host.insertBefore(node, next);
            }
            next = node;
        }
        this.keysOrder = nextKeys;
    }

    clear(): void {
        for (const node of this.nodes.values()) node.remove();
        this.nodes.clear();
        this.keysOrder = [];
    }

    /** 清空所有子节点（含表头等非 keyed 节点）并重置缓存 ✓ */
    clearHost(): void {
        this.nodes.clear();
        this.keysOrder = [];
        this.host.textContent = '';
    }
}
