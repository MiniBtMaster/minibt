/** Item 15：画线逻辑坐标空间索引（粗筛 hover 候选，降低大数量画线遍历）✓ */
export class DrawingSpatialIndex<T> {
    private cells = new Map<number, Set<T>>();
    private spanning = new Set<T>();
    private itemCells = new Map<T, number[]>();
    private readonly cellSize: number;

    constructor(cellSize = 16) {
        this.cellSize = Math.max(1, Number(cellSize) || 16);
    }

    clear(): void {
        this.cells.clear();
        this.spanning.clear();
        this.itemCells.clear();
    }

    /** Item 12：移除某对象占用（增量更新前清理旧桶）✓ */
    remove(item: T): void {
        this.spanning.delete(item);
        const cells = this.itemCells.get(item);
        if (cells) {
            for (const cell of cells) {
                const bucket = this.cells.get(cell);
                if (!bucket) continue;
                bucket.delete(item);
                if (!bucket.size) this.cells.delete(cell);
            }
        }
        this.itemCells.delete(item);
    }

    /** Item 12：对象移动/改形状时只更新它自己的桶（O(k)）✓ */
    update(item: T, minX = 0, maxX = 0, always = false): void {
        this.remove(item);
        if (always || !Number.isFinite(minX) || !Number.isFinite(maxX)) {
            this.add(item, minX, maxX, true);
            return;
        }
        const start = this.bucket(minX);
        const end = this.bucket(maxX);
        if (end - start > 512) {
            this.add(item, minX, maxX, true);
            return;
        }
        const used: number[] = [];
        for (let cell = start; cell <= end; cell += 1) {
            let bucket = this.cells.get(cell);
            if (!bucket) {
                bucket = new Set<T>();
                this.cells.set(cell, bucket);
            }
            bucket.add(item);
            used.push(cell);
        }
        this.itemCells.set(item, used);
    }

    private bucket(value: number): number {
        return Math.floor(Number(value) / this.cellSize);
    }

    add(item: T, minX = 0, maxX = 0, always = false): void {
        if (always || !Number.isFinite(minX) || !Number.isFinite(maxX)) {
            this.spanning.add(item);
            return;
        }
        const start = this.bucket(minX);
        const end = this.bucket(maxX);
        if (end - start > 512) {
            this.spanning.add(item);
            return;
        }
        const used: number[] = [];
        for (let cell = start; cell <= end; cell += 1) {
            let bucket = this.cells.get(cell);
            if (!bucket) {
                bucket = new Set<T>();
                this.cells.set(cell, bucket);
            }
            bucket.add(item);
            used.push(cell);
        }
        this.itemCells.set(item, used);
    }

    query(x: number, padCells = 1): T[] {
        if (!Number.isFinite(Number(x))) return [...this.spanning];
        const center = this.bucket(Number(x));
        const out = new Set<T>(this.spanning);
        const pad = Math.max(0, Math.floor(Number(padCells) || 0));
        for (let cell = center - pad; cell <= center + pad; cell += 1) {
            const bucket = this.cells.get(cell);
            if (!bucket) continue;
            for (const item of bucket) out.add(item);
        }
        return [...out];
    }

    size(): number {
        return this.cells.size + (this.spanning.size ? 1 : 0);
    }
}

/** Item 15：长折线降采样（缩放很小时限制重绘点数）✓ */
export function decimatePolyline<T extends { x: number; y: number }>(
    points: T[], maxPoints = 800,
): T[] {
    const max = Math.max(2, Math.floor(Number(maxPoints) || 800));
    if (!Array.isArray(points) || points.length <= max) {
        return Array.isArray(points) ? points : [];
    }
    const step = (points.length - 1) / (max - 1);
    const out: T[] = [];
    for (let i = 0; i < max; i += 1) {
        out.push(points[Math.round(i * step)]);
    }
    return out;
}
