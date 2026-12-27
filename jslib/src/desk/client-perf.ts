/**
 * 前端端到端性能指标（P0-3 补充）✓
 *
 * * longtask：`PerformanceObserver('longtask')` 的主线程长任务；
 * * rAF lag：每帧间隔超出 16.67ms 的落后量；
 * * source-to-screen：后端补丁带 `t`（epoch ms）→ 收到 / 下一次绘制完成；
 * * 每 5 秒由 `app.ts` 汇总一次上报 `client_perf`，后端进 `perf_report()['client']`。
 *
 * 无浏览器环境（Node 单测）全部函数安全降级 ✓
 */

interface Bucket {
    values: number[];
    count: number;
}

function bucket(): Bucket {
    return { values: [], count: 0 };
}

const MAX_SAMPLES = 1200;
const MAX_RESOURCES = 80;

interface ResourceSample {
    file: string;
    initiator: string;
    start_ms: number;
    duration_ms: number;
    transfer_kb: number;
    decoded_kb: number;
}

const state = {
    longtask: bucket(),
    raf: bucket(),
    patchTransport: bucket(),
    patchPaint: bucket(),
    pending: [] as Array<{ sourceMs: number; receivedMs: number; kind: string }>,
    patchSamples: [] as Array<Record<string, unknown>>,
    longtaskEvents: [] as Array<Record<string, unknown>>,
    rafEvents: [] as Array<Record<string, unknown>>,
    resources: [] as ResourceSample[],
    resourceSeen: new Set<string>(),
    chunkTimings: {} as Record<string, {
        count: number; last_ms: number; max_ms: number; total_ms: number;
    }>,
    phases: {} as Record<string, {
        count: number; last_ms: number; max_ms: number;
    }>,
    longtaskBySource: {} as Record<string, number>,
    prefetch: {
        requests: 0,
        hits: 0,
        misses: 0,
        files: {} as Record<string, { hits: number; misses: number }>,
    },
    patchByType: {} as Record<string, {
        count: number; total_ms: number; max_ms: number;
    }>,
    started: false,
    lastRafAt: 0,
    windowStart: Date.now(),
    paintScheduled: false,
    fcpMs: 0,
};

function captureFcp(): void {
    if (state.fcpMs > 0) return;
    try {
        const entries = (performance as unknown as {
            getEntriesByType?: (type: string) => Array<{
                name?: string; startTime?: number }>;
        }).getEntriesByType?.('paint') || [];
        for (const entry of entries) {
            if (entry.name === 'first-contentful-paint'
                    && Number(entry.startTime) > 0) {
                state.fcpMs = Number(entry.startTime);
                return;
            }
        }
    } catch { /* ignore */ }
}

function nowEpoch(): number {
    try {
        if (typeof performance !== 'undefined'
                && typeof performance.now === 'function'
                && Number.isFinite(performance.timeOrigin)) {
            return performance.timeOrigin + performance.now();
        }
    } catch { /* ignore */ }
    return Date.now();
}

function push(b: Bucket, value: number): void {
    const number = Number(value);
    if (!Number.isFinite(number) || number < 0) return;
    b.count += 1;
    b.values.push(number);
    if (b.values.length > MAX_SAMPLES) {
        b.values.splice(0, b.values.length - MAX_SAMPLES);
    }
}

function percentile(sorted: number[], q: number): number {
    if (!sorted.length) return 0;
    const index = Math.min(sorted.length - 1,
        Math.max(0, Math.ceil(sorted.length * q) - 1));
    return sorted[index];
}

function stats(b: Bucket): Record<string, number> {
    const ordered = b.values.slice().sort((a, c) => a - c);
    const total = ordered.reduce((sum, v) => sum + v, 0);
    const max = ordered.length ? ordered[ordered.length - 1] : 0;
    return {
        count: b.count,
        samples: ordered.length,
        avg_ms: ordered.length ? Number((total / ordered.length).toFixed(3)) : 0,
        p50_ms: Number(percentile(ordered, 0.50).toFixed(3)),
        p95_ms: Number(percentile(ordered, 0.95).toFixed(3)),
        p99_ms: Number(percentile(ordered, 0.99).toFixed(3)),
        max_ms: Number(Number(max).toFixed(3)),
    };
}

export function recordClientLongTask(ms: number, source = '',
                                    startAt = 0): void {
    push(state.longtask, ms);
    const key = String(source || 'unknown').slice(0, 80);
    state.longtaskBySource[key] = Number((
        (state.longtaskBySource[key] || 0) + Math.max(0, Number(ms) || 0)
    ).toFixed(2));
    if (startAt > 0) {
        state.longtaskEvents.push({
            at: Math.round(startAt),
            ms: Math.round(Number(ms) || 0),
            source: key,
        });
        if (state.longtaskEvents.length > 16) state.longtaskEvents.shift();
    }
}

/** 记录关键启动 / 交互阶段耗时（如首次打开报价页） ✓ */
export function recordClientPhase(name: string, ms: number): void {
    const key = String(name || 'phase').slice(0, 80);
    const value = Math.max(0, Number(ms) || 0);
    const current = state.phases[key] || { count: 0, last_ms: 0, max_ms: 0 };
    current.count += 1;
    current.last_ms = Number(value.toFixed(2));
    current.max_ms = Number(Math.max(current.max_ms, value).toFixed(2));
    state.phases[key] = current;
}

/** 记录懒加载 chunk 的插入 → onload（下载 + 解析执行）耗时 ✓ */
export function recordClientChunk(file: string, ms: number,
                                   source = ''): void {
    const name = String(file || 'chunk').slice(0, 120);
    const key = source ? `${name} (${source})` : name;
    const value = Math.max(0, Number(ms) || 0);
    const current = state.chunkTimings[key] || {
        count: 0, last_ms: 0, max_ms: 0, total_ms: 0,
    };
    current.count += 1;
    current.last_ms = Number(value.toFixed(2));
    current.max_ms = Number(Math.max(current.max_ms, value).toFixed(2));
    current.total_ms = Number((current.total_ms + value).toFixed(2));
    state.chunkTimings[key] = current;
}

function resourceFile(name: string): string {
    const raw = String(name || '');
    if (!raw) return '';
    try {
        const path = new URL(raw, 'http://desk.local/').pathname;
        return path.replace(/^\//, '');
    } catch {
        const parts = raw.split(/[\\/]/);
        return parts[parts.length - 1] || raw;
    }
}

function recordResourceEntry(entry: Record<string, unknown>): void {
    const name = String(entry.name || '');
    if (!name) return;
    const initiator = String(entry.initiatorType || '');
    const file = resourceFile(name);
    // 只关心脚本 / 样式，避免把大量行情拼图 data URL 混进来 ✓
    if (initiator && initiator !== 'script' && initiator !== 'link'
            && initiator !== 'other' && !/\.(?:js|css)(?:\?|$)/.test(file)) {
        return;
    }
    if (!/\.(?:js|css)(?:\?|$)/.test(file)) return;
    const start = Number(entry.startTime) || 0;
    const duration = Number(entry.duration) || 0;
    const transfer = Number(entry.transferSize) || 0;
    const decoded = Number(entry.decodedBodySize) || 0;
    const key = `${file}@${Math.round(start)}@${Math.round(duration)}`;
    if (state.resourceSeen.has(key)) return;
    state.resourceSeen.add(key);
    if (state.resourceSeen.size > MAX_RESOURCES * 4) {
        state.resourceSeen.clear();
    }
    state.resources.push({
        file,
        initiator: initiator || 'resource',
        start_ms: Number(start.toFixed(1)),
        duration_ms: Number(duration.toFixed(1)),
        transfer_kb: Number((transfer / 1024).toFixed(1)),
        decoded_kb: Number((decoded / 1024).toFixed(1)),
    });
    if (state.resources.length > MAX_RESOURCES) {
        state.resources.splice(0, state.resources.length - MAX_RESOURCES);
    }
}

export function recordClientRafLag(ms: number): void {
    push(state.raf, ms);
}

/** 预取状态跨 chunk 共享（各 bundle 的 client-perf 模块实例独立）✓ */
function prefetchState(): {
    requests: number; hits: number; misses: number;
    files: Record<string, { hits: number; misses: number }>;
} {
    if (typeof window !== 'undefined') {
        const host = window as unknown as {
            __deskPrefetchState?: {
                requests: number; hits: number; misses: number;
                files: Record<string, { hits: number; misses: number }>;
            };
        };
        if (!host.__deskPrefetchState) {
            host.__deskPrefetchState = { requests: 0, hits: 0, misses: 0, files: {} };
        }
        return host.__deskPrefetchState;
    }
    return state.prefetch;
}

/** 悬停 / 空闲预取请求了某个 chunk（计入命中率分母）✓ */
export function notePrefetchRequest(file: string): void {
    const name = String(file || '').slice(0, 120);
    if (!name) return;
    const p = prefetchState();
    p.requests += 1;
    if (!p.files[name]) p.files[name] = { hits: 0, misses: 0 };
}

/** 真正加载某个 chunk 时记一次结果：预取过 = hit，否则 = miss ✓ */
export function notePrefetchLoad(file: string, prefetched: boolean): void {
    const name = String(file || '').slice(0, 120);
    if (!name) return;
    const p = prefetchState();
    const row = p.files[name];
    if (!row) return;              // 非预取候选 chunk 不计入（避免稀释）
    if (prefetched) {
        row.hits += 1;
        p.hits += 1;
    } else {
        row.misses += 1;
        p.misses += 1;
    }
}

/** 预取命中率快照（hit_rate = hits / (hits + misses)）✓ */
export function prefetchStats(): Record<string, unknown> {
    const p = prefetchState();
    const total = p.hits + p.misses;
    return {
        requests: p.requests,
        hits: p.hits,
        misses: p.misses,
        hit_rate: total ? Number((p.hits / total).toFixed(3)) : 0,
        files: Object.entries(p.files).map(([file, row]) => ({
            file,
            hits: row.hits,
            misses: row.misses,
            hit_rate: (row.hits + row.misses)
                ? Number((row.hits / (row.hits + row.misses)).toFixed(3))
                : 0,
        })),
    };
}

/** 失败记录（chunk 加载失败 / 工作区恢复失败）：诊断包里直接看 ✓ */
export interface ClientFailure {
    kind: string;
    name: string;
    error: string;
    at: number;
}

const memoryFailures: ClientFailure[] = [];

function failuresState(): ClientFailure[] {
    if (typeof window !== 'undefined') {
        const host = window as unknown as {
            __deskClientFailures?: ClientFailure[];
        };
        if (!Array.isArray(host.__deskClientFailures)) {
            host.__deskClientFailures = [];
        }
        return host.__deskClientFailures;
    }
    return memoryFailures;
}

/** 记一次失败（跨 chunk 共享；最多保留最近 40 条 ✓） */
export function recordClientFailure(
    kind: string, name: string, error: unknown,
): void {
    const row: ClientFailure = {
        kind: String(kind || 'error').slice(0, 40),
        name: String(name || '').slice(0, 120),
        error: String(
            (error as { message?: string })?.message ?? error ?? ''
        ).slice(0, 300),
        at: Date.now(),
    };
    const list = failuresState();
    list.push(row);
    if (list.length > 40) list.splice(0, list.length - 40);
}

/** 失败列表查询（第二十九期）：默认按时间倒序（最新在前），可按 kind 过滤 / 限制条数 ✓ */
export interface ClientFailureQuery {
    /** 精确匹配（`restore:chart`）或分组前缀（`chunk` / `restore`）✓ */
    kind?: string;
    /** 只返回最新的 N 条 */
    limit?: number;
    /** 排序：`desc`（默认，最新在前）/ `asc`（旧在前） */
    order?: 'asc' | 'desc';
}

/** 失败列表快照（诊断包 / 设置页用 ✓） */
export function clientFailures(
    query: ClientFailureQuery = {},
): ClientFailure[] {
    const kind = String(query.kind || '').trim();
    const order = query.order === 'asc' ? 'asc' : 'desc';
    const indexed = failuresState().map((row, index) => ({ row, index }));
    const filtered = kind
        ? indexed.filter(({ row }) => row.kind === kind
            || row.kind.startsWith(`${kind}:`))
        : indexed;
    filtered.sort((a, b) => (
        a.row.at !== b.row.at
            ? (order === 'asc' ? a.row.at - b.row.at : b.row.at - a.row.at)
            : (order === 'asc' ? a.index - b.index : b.index - a.index)
    ));
    const out = filtered.map(({ row }) => row);
    const limit = Number(query.limit) || 0;
    return limit > 0 ? out.slice(0, limit) : out;
}

/** 按补丁类型累计 apply 耗时（定位最贵的 patch 类型 ✓） */
export function notePatchApply(kind: string, ms: number): void {
    const number = Number(ms);
    if (!Number.isFinite(number) || number < 0) return;
    const key = String(kind || 'unknown').slice(0, 60);
    const row = state.patchByType[key] || {
        count: 0, total_ms: 0, max_ms: 0,
    };
    row.count += 1;
    row.total_ms += number;
    row.max_ms = Math.max(row.max_ms, number);
    state.patchByType[key] = row;
}

function patchTypeStats(): Array<Record<string, unknown>> {
    return Object.entries(state.patchByType)
        .map(([type, row]) => ({
            type,
            count: row.count,
            avg_ms: row.count ? Number((row.total_ms / row.count).toFixed(3)) : 0,
            max_ms: Number(row.max_ms.toFixed(3)),
            total_ms: Number(row.total_ms.toFixed(2)),
        }))
        .sort((a, b) => Number(b.total_ms) - Number(a.total_ms))
        .slice(0, 20);
}

/** 收到一条带 source timestamp 的补丁（后面等下一帧画完再记延迟）✓ */
export function notePatchSource(sourceMs?: number, kind = ''): void {
    const stamp = Number(sourceMs);
    if (!Number.isFinite(stamp) || stamp <= 0) return;
    if (state.pending.length >= 500) state.pending.shift();
    state.pending.push({
        sourceMs: stamp, receivedMs: nowEpoch(),
        kind: String(kind || '').slice(0, 120),
    });
}

/** 补丁已应用到 DOM 后调用：在下一帧（绘制后）结算 source-to-screen ✓ */
export function schedulePatchPaint(): void {
    if (state.paintScheduled || !state.pending.length) return;
    state.paintScheduled = true;
    const finish = (): void => {
        state.paintScheduled = false;
        const pending = state.pending.splice(0);
        if (!pending.length) return;
        const paintedAt = nowEpoch();
        for (const item of pending) {
            const transportMs = item.receivedMs - item.sourceMs;
            const paintMs = paintedAt - item.sourceMs;
            push(state.patchTransport, transportMs);
            push(state.patchPaint, paintMs);
            state.patchSamples.push({
                kind: item.kind,
                src: Math.round(item.sourceMs),
                transport_ms: Number(transportMs.toFixed(1)),
                paint_ms: Number(paintMs.toFixed(1)),
                frame_ms: Number((paintedAt - item.receivedMs).toFixed(1)),
            });
            if (state.patchSamples.length > 32) state.patchSamples.shift();
        }
    };
    const raf = (globalThis as unknown as {
        requestAnimationFrame?: (cb: () => void) => number;
    }).requestAnimationFrame;
    if (typeof raf === 'function') {
        raf(() => raf(() => finish()));
    } else if (typeof setTimeout === 'function') {
        setTimeout(finish, 0);
    } else {
        finish();
    }
}

function startObservers(): void {
    // longtask
    try {
        const Observer = (globalThis as unknown as {
            PerformanceObserver?: new (cb: (list: {
                getEntries(): Array<{ duration: number; startTime?: number }>;
            }) => void) => {
                observe(options: Record<string, unknown>): void;
                disconnect(): void;
            };
        }).PerformanceObserver;
        if (typeof Observer === 'function') {
            const observer = new Observer((list) => {
                for (const entry of list.getEntries()) {
                    const raw = entry as unknown as Record<string, unknown>;
                    const attribution = Array.isArray(raw.attribution)
                        ? (raw.attribution as Array<Record<string, unknown>>)[0]
                        : null;
                    const source = String(
                        attribution?.name || attribution?.containerName
                        || attribution?.containerType || '');
                    let startAt = 0;
                    try {
                        startAt = Date.now() - (performance.now()
                            - (Number(entry.startTime) || 0));
                    } catch { startAt = 0; }
                    recordClientLongTask(Number(entry.duration) || 0,
                        source, startAt);
                }
            });
            try {
                observer.observe({ entryTypes: ['longtask'] });
            } catch {
                observer.observe({ type: 'longtask', buffered: false });
            }
        }
    } catch { /* ignore */ }
    // rAF frame lag
    const raf = (globalThis as unknown as {
        requestAnimationFrame?: (cb: () => void) => number;
    }).requestAnimationFrame;
    if (typeof raf !== 'function') return;
    const tick = (): void => {
        try {
            const hidden = typeof document !== 'undefined'
                && !!document.hidden;
            if (hidden) {
                state.lastRafAt = 0;
            } else {
                const now = performance.now();
                if (state.lastRafAt > 0) {
                    const delta = now - state.lastRafAt;
                    if (delta > 0 && delta < 5000) {
                        const lag = Math.max(0, delta - 16.67);
                        recordClientRafLag(lag);
                        if (lag > 10) {
                            state.rafEvents.push({
                                at: Date.now(),
                                lag_ms: Number(lag.toFixed(1)),
                            });
                            if (state.rafEvents.length > 32) {
                                state.rafEvents.shift();
                            }
                        }
                    }
                }
                state.lastRafAt = now;
            }
        } catch { /* ignore */ }
        raf(tick);
    };
    raf(tick);
}

export function initClientPerf(): void {
    if (state.started) return;
    state.started = true;
    state.windowStart = Date.now();
    try {
        (window as unknown as {
            __deskRecordChunk?: (file: string, ms: number,
                                 source?: string) => void;
            __deskPrefetchStats?: () => Record<string, unknown>;
        }).__deskRecordChunk = recordClientChunk;
        (window as unknown as {
            __deskPrefetchStats?: () => Record<string, unknown>;
        }).__deskPrefetchStats = prefetchStats;
    } catch { /* ignore */ }
    captureFcp();
    try {
        const perf = performance as unknown as {
            getEntriesByType?: (type: string) => Array<Record<string, unknown>>;
        };
        // 启动前已经加载完的 desk.js / styles.css 等也要进瀑布 ✓
        for (const entry of perf.getEntriesByType?.('resource') || []) {
            recordResourceEntry(entry);
        }
    } catch { /* ignore */ }
    try {
        const Observer = (globalThis as unknown as {
            PerformanceObserver?: new (cb: (list: {
                getEntries(): Array<Record<string, unknown>>;
            }) => void) => { observe(o: Record<string, unknown>): void };
        }).PerformanceObserver;
        if (typeof Observer === 'function') {
            const observer = new Observer((list) => {
                for (const entry of list.getEntries()) {
                    if (entry.name === 'first-contentful-paint') {
                        state.fcpMs = Number(entry.startTime || 0);
                    }
                }
            });
            try { observer.observe({ entryTypes: ['paint'] }); } catch { /* ignore */ }
            const resourceObserver = new Observer((list) => {
                for (const entry of list.getEntries()) recordResourceEntry(entry);
            });
            try {
                resourceObserver.observe({ entryTypes: ['resource'] });
            } catch { /* ignore */ }
        }
    } catch { /* ignore */ }
    try { startObservers(); } catch { /* ignore */ }
}

function longtaskStats(): Record<string, unknown> {
    const base = stats(state.longtask);
    const top = Object.entries(state.longtaskBySource)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 8)
        .map(([source, ms]) => ({ source, ms }));
    return { ...base, attributions: top,
        events: state.longtaskEvents.slice() };
}

export function clientPerfSnapshot(reset = false):
        Record<string, unknown> {
    captureFcp();
    const snapshot = {
        longtask: longtaskStats(),
        raf: { ...stats(state.raf), events: state.rafEvents.slice() },
        patch: {
            transport: stats(state.patchTransport),
            paint: stats(state.patchPaint),
            by_type: patchTypeStats(),
            samples: state.patchSamples.slice(),
        },
        resources: state.resources.slice().sort(
            (a, b) => a.start_ms - b.start_ms),
        chunks: Object.entries(state.chunkTimings).map(([file, row]) => ({
            file,
            count: row.count,
            last_ms: row.last_ms,
            max_ms: row.max_ms,
            avg_ms: row.count ? Number((row.total_ms / row.count).toFixed(2)) : 0,
        })),
        phases: Object.entries(state.phases).map(([name, row]) => ({
            name,
            count: row.count,
            last_ms: row.last_ms,
            max_ms: row.max_ms,
        })),
        prefetch: prefetchStats(),
        failures: clientFailures(),
        fcp_ms: Number(state.fcpMs.toFixed(2)),
        window_s: Number(((Date.now() - state.windowStart) / 1000).toFixed(2)),
    };
    if (reset) {
        state.longtask = bucket();
        state.longtaskBySource = {};
        state.raf = bucket();
        state.patchTransport = bucket();
        state.patchPaint = bucket();
        state.patchByType = {};
        state.patchSamples = [];
        state.longtaskEvents = [];
        state.rafEvents = [];
        state.prefetch = { requests: 0, hits: 0, misses: 0, files: {} };
        state.windowStart = Date.now();
    }
    return snapshot;
}

export function resetClientPerf(): void {
    state.longtask = bucket();
    state.longtaskBySource = {};
    state.raf = bucket();
    state.patchTransport = bucket();
    state.patchPaint = bucket();
    state.patchByType = {};
    state.patchSamples = [];
    state.longtaskEvents = [];
    state.rafEvents = [];
    state.pending = [];
    state.resources = [];
    state.resourceSeen.clear();
    state.chunkTimings = {};
    state.phases = {};
    state.prefetch = { requests: 0, hits: 0, misses: 0, files: {} };
    state.paintScheduled = false;
    state.lastRafAt = 0;
    state.windowStart = Date.now();
}
