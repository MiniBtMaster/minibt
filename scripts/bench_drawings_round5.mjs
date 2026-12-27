// Item 12：画线空间索引 / 降采样基准（node scripts/bench_drawings_round5.mjs）
const N = Number(process.argv[2] || 1200);
const items = Array.from({ length: N }, (_, i) => ({
    id: i, min: i * 2, max: i * 2 + 3,
}));
function bucket(v, size) { return Math.floor(v / size); }
class Index {
    constructor(size = 16) {
        this.size = size; this.cells = new Map(); this.span = new Set();
        this.itemCells = new Map();
    }
    remove(item) {
        this.span.delete(item);
        for (const c of this.itemCells.get(item) || []) {
            const b = this.cells.get(c); if (b) { b.delete(item); if (!b.size) this.cells.delete(c); }
        }
        this.itemCells.delete(item);
    }
    update(item) {
        this.remove(item);
        const s = bucket(item.min, this.size), e = bucket(item.max, this.size);
        if (e - s > 512) { this.span.add(item); return; }
        const used = [];
        for (let c = s; c <= e; c++) {
            let b = this.cells.get(c); if (!b) { b = new Set(); this.cells.set(c, b); }
            b.add(item); used.push(c);
        }
        this.itemCells.set(item, used);
    }
    query(logical) {
        const c = bucket(logical, this.size), out = new Set(this.span);
        for (let x = c - 1; x <= c + 1; x++) for (const it of this.cells.get(x) || []) out.add(it);
        return [...out];
    }
}
const index = new Index();
let t0 = performance.now();
for (const item of items) index.update(item);
const buildMs = performance.now() - t0;
t0 = performance.now();
let hits = 0;
for (let i = 0; i < 2000; i++) hits += index.query((i * 37) % (N * 2)).length;
const queryMs = performance.now() - t0;
t0 = performance.now();
for (let i = 0; i < 500; i++) { const item = items[i % N]; item.min += 1; item.max += 1; index.update(item); }
const updateMs = performance.now() - t0;
const points = Array.from({ length: 20000 }, (_, i) => ({ x: i, y: Math.sin(i / 20) }));
function decimate(list, max = 800) {
    if (list.length <= max) return list;
    const step = (list.length - 1) / (max - 1), out = [];
    for (let i = 0; i < max; i++) out.push(list[Math.round(i * step)]);
    return out;
}
t0 = performance.now(); const reduced = decimate(points); const decimateMs = performance.now() - t0;
console.log(JSON.stringify({ N, buildMs: +buildMs.toFixed(2), queryMs: +queryMs.toFixed(2),
    queryAvgMs: +(queryMs / 2000).toFixed(4), updateMs: +updateMs.toFixed(2),
    updateAvgMs: +(updateMs / 500).toFixed(4), decimateMs: +decimateMs.toFixed(2),
    hits, reduced: reduced.length }, null, 2));
