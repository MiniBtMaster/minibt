/** 第 6 轮 Item 10：画线性能与压测工具 ✓ */
import { DrawingSpatialIndex, decimatePolyline } from './spatial-index';
import { diffDrawingItems, applyDrawingPatch } from './document';

export interface PerfBenchmarkResult {
    count: number;
    indexBuildMs: number;
    queryMs: number;
    queryAvgMs: number;
    updateMs: number;
    patchMs: number;
    decimateMs: number;
    reducedPoints: number;
    totalMs: number;
}

function now(): number {
    if (typeof performance !== 'undefined'
            && typeof performance.now === 'function') {
        return performance.now();
    }
    return Date.now();
}

export function generateBenchmarkItems(count = 1200): Array<Record<string, any>> {
    const n = Math.max(1, Math.floor(Number(count) || 1200));
    const out: Array<Record<string, any>> = [];
    for (let i = 0; i < n; i += 1) {
        const base = 100 + Math.sin(i / 13) * 20;
        const logical = (i % 300) * 0.5;
        const type = i % 5 === 0 ? 'HorizontalLine'
            : (i % 7 === 0 ? 'Box' : 'TrendLine');
        out.push({
            id: `bench-${i}`,
            type,
            revision: 1,
            points: type === 'HorizontalLine'
                ? [{ time: 1700000000 + i * 60, logical, price: base }]
                : [
                    { time: 1700000000 + i * 60, logical,
                        price: base },
                    { time: 1700000060 + i * 60, logical: logical + 4,
                        price: base + Math.sin(i) * 3 },
                ],
            options: { lineColor: i % 2 ? '#26a69a' : '#ef5350',
                width: 2, group: i % 10 === 0 ? 'g1' : '' },
        });
    }
    return out;
}

/** 1000+ 画线本地压测（空间索引 / 查询 / 增量更新 / patch / 降采样）✓ */
export function benchmarkDrawings(count = 1200): PerfBenchmarkResult {
    const start = now();
    const items = generateBenchmarkItems(count);
    const index = new DrawingSpatialIndex<Record<string, any>>(16);
    const t0 = now();
    for (const item of items) {
        const x = Number(item.points?.[0]?.logical) || 0;
        const x2 = Number(item.points?.[
            (item.points?.length || 1) - 1]?.logical) || x;
        index.add(item, Math.min(x, x2), Math.max(x, x2),
            item.type === 'HorizontalLine');
    }
    const indexBuildMs = now() - t0;
    const t1 = now();
    let hits = 0;
    for (let i = 0; i < 2000; i += 1) {
        hits += index.query((i * 37) % 160, 1).length;
    }
    const queryMs = now() - t1;
    const t2 = now();
    for (let i = 0; i < 500; i += 1) {
        const item = items[i % items.length];
        const x = Number(item.points?.[0]?.logical) || 0;
        index.update(item, x + (i % 3), x + 4 + (i % 3), false);
    }
    const updateMs = now() - t2;
    const t3 = now();
    const next = items.slice();
    next[0] = { ...next[0], points: [{ ...(next[0].points?.[0] || {}),
        price: 999 }] };
    const ops = diffDrawingItems(items, next);
    const applied = applyDrawingPatch(items, ops);
    const patchMs = now() - t3;
    const t4 = now();
    const line = Array.from({ length: 12000 }, (_, i) => ({
        x: i, y: Math.sin(i / 20),
    }));
    const reduced = decimatePolyline(line, 800);
    const decimateMs = now() - t4;
    void hits;
    void applied;
    return {
        count: items.length,
        indexBuildMs: Number(indexBuildMs.toFixed(2)),
        queryMs: Number(queryMs.toFixed(2)),
        queryAvgMs: Number((queryMs / 2000).toFixed(4)),
        updateMs: Number(updateMs.toFixed(2)),
        patchMs: Number(patchMs.toFixed(2)),
        decimateMs: Number(decimateMs.toFixed(2)),
        reducedPoints: reduced.length,
        totalMs: Number((now() - start).toFixed(2)),
    };
}
