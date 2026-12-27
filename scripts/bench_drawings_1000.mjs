// 第 6 轮 Item 10：1000+ 画线压测脚本（node scripts/bench_drawings_1000.mjs 1200）
const N = Math.max(100, Number(process.argv[2] || 1200));
const items = Array.from({ length: N }, (_, i) => ({
    id: `b${i}`, type: i % 5 === 0 ? 'HorizontalLine' : 'TrendLine',
    points: [{ x: (i % 300) * 0.5, price: 100 + Math.sin(i / 13) * 20 },
        { x: (i % 300) * 0.5 + 4, price: 105 }],
}));
const CELL = 16;
const cells = new Map(); const span = new Set(); const itemCells = new Map();
const bucket = (v) => Math.floor(v / CELL);
function update(item) {
    for (const c of itemCells.get(item) || []) {
        const b = cells.get(c); if (b) { b.delete(item); if (!b.size) cells.delete(c); }
    }
    const xs = item.points.map((p) => p.x);
    const s = bucket(Math.min(...xs)), e = bucket(Math.max(...xs));
    if (item.type === 'HorizontalLine' || e - s > 512) { span.add(item); return; }
    const used = [];
    for (let c = s; c <= e; c += 1) {
        let b = cells.get(c); if (!b) { b = new Set(); cells.set(c, b); }
        b.add(item); used.push(c);
    }
    itemCells.set(item, used);
}
const t0 = performance.now();
for (const item of items) update(item);
const buildMs = performance.now() - t0;
const t1 = performance.now();
let hits = 0;
for (let i = 0; i < 5000; i += 1) {
    const c = bucket((i * 37) % 150); const out = new Set(span);
    for (let x = c - 1; x <= c + 1; x += 1) {
        for (const it of cells.get(x) || []) out.add(it);
    }
    hits += out.size;
}
const queryMs = performance.now() - t1;
const t2 = performance.now();
for (let i = 0; i < 1000; i += 1) {
    const item = items[i % items.length];
    item.points[0].x += 1; update(item);
}
const updateMs = performance.now() - t2;
console.log(JSON.stringify({
    count: N,
    buildMs: +buildMs.toFixed(2),
    queryMs: +queryMs.toFixed(2),
    queryAvgMs: +(queryMs / 5000).toFixed(4),
    updateMs: +updateMs.toFixed(2),
    hits,
}, null, 2));
if (buildMs + queryMs + updateMs > 5000) process.exit(1);
