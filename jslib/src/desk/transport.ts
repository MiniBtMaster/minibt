/**
 * Transport abstraction for the minibt desk app.
 *
 * The desk UI is *transport agnostic*: every user action is sent as one JSON
 * command (`{cmd, payload}`), and every server push is one JS statement calling
 * `window.__desk.applyPatch(...)`.
 *
 * That means the exact same bundle runs in:
 *
 *   - **Qt** desktop window  → `QtTransport`   (QWebChannel → `callbackFunction`)
 *   - **browser / live**     → `SseTransport`  (POST `/callback` + SSE `/events`)
 *   - **minibt-charts**      → `RestTransport` / custom (bring your own backend)
 *   - **unit tests / static** → `MockTransport`
 */

import {
    notePatchApply, notePatchSource, schedulePatchPaint,
} from './client-perf';

export interface DeskCommand {
    cmd: string;
    payload?: unknown;
}

export interface DeskTransport {
    /** stable name, shown in the status bar (`qt` / `sse` / `rest` / `mock`) */
    readonly kind: string;
    /** JS → backend */
    send(command: DeskCommand): void;
    /** true when a backend is actually attached */
    readonly connected: boolean;
}

/**
 * Qt / QWebEngine: pylightcharts rebinds `window.callbackFunction` per backend.
 *
 * ⚠ 页面刚加载时 `window.pythonObject`（QWebChannel 桥）可能还没建立，
 * 此时调用 `callbackFunction` 会抛
 * ``Cannot read properties of undefined (reading 'callback')``。
 * 所以这里**先排队**，每 50ms 轮询桥，就绪后一次性把命令发出去 ✓
 */
export class QtTransport implements DeskTransport {
    readonly kind = 'qt';

    private queue: DeskCommand[] = [];
    private timer: number | undefined;
    private waited = 0;
    private warned = false;

    get connected(): boolean {
        return !!this._bridge();
    }

    private _bridge(): boolean {
        const host = window as unknown as {
            pythonObject?: { callback?: Function };
            callbackFunction?: Function;
        };
        return !!(host.pythonObject && typeof host.callbackFunction === 'function');
    }

    send(command: DeskCommand): void {
        if (this._bridge()) {
            this._invoke(command);
            return;
        }
        this.queue.push(command);
        this._waitForBridge();
    }

    private _invoke(command: DeskCommand): void {
        const fn = (window as unknown as {
            callbackFunction?: (message: string) => void }).callbackFunction;
        if (typeof fn !== 'function') return;
        // pylightcharts wire format:  "<name>_~_<arg0>;;;<arg1>"
        fn(`desk_~_${JSON.stringify(command)}`);
    }

    /** 桥没就绪 → 轮询（最多 15 秒），就绪后 flush 队列 ✓ */
    private _waitForBridge(): void {
        if (this.timer !== undefined) return;
        this.timer = window.setInterval(() => {
            this.waited += 50;
            if (this._bridge()) {
                window.clearInterval(this.timer);
                this.timer = undefined;
                const pending = this.queue;
                this.queue = [];
                for (const command of pending) this._invoke(command);
                return;
            }
            if (this.waited >= 15000 && !this.warned) {
                this.warned = true;
                window.clearInterval(this.timer);
                this.timer = undefined;
                // eslint-disable-next-line no-console
                console.error('[desk] 桥接 15 秒内未就绪：检查 '
                    + 'qwebchannel.js 是否与 desk.html 同目录');
            }
        }, 50);
    }
}

/** Browser shell: `LiveServer` in pylightcharts exposes POST /callback + SSE. */
export class SseTransport implements DeskTransport {
    readonly kind = 'sse';

    private source: EventSource | null = null;
    private ready = false;
    /** 命令先排队，等 SSE 建好再发 —— 否则 `ready` 可能早于 /events 注册，
     *  后端的 boot / chips / rows 补丁会全部丢掉（页面一直停在加载中 ✗）。 */
    private queue: DeskCommand[] = [];

    constructor(private readonly endpoint: string = '/callback',
                private readonly events: string = '/events',
                private readonly token: string = '') {
        this._connect();
    }

    get connected(): boolean {
        return this.ready;
    }

    send(command: DeskCommand): void {
        if (!this.ready) {
            this.queue.push(command);
            return;
        }
        this._post(command);
    }

    close(): void {
        if (this.source) {
            this.source.close();
            this.source = null;
        }
        this.ready = false;
    }

    private _post(command: DeskCommand): void {
        // keep-alive friendly, never blocks the UI
        const headers: Record<string, string> = {
            'Content-Type': 'application/json',
        };
        if (this.token) headers['X-Desk-Token'] = this.token;
        void fetch(this.endpoint, {
            method: 'POST',
            headers,
            body: JSON.stringify(command),
        }).catch(() => undefined);
    }

    private _connect(): void {
        if (typeof EventSource === 'undefined') {
            // 老浏览器 / 非浏览器宿主：退化成“只发不收”，至少命令还能到后端
            this.ready = true;
            return;
        }
        let events = this.events;
        if (this.token) {
            const join = events.includes('?') ? '&' : '?';
            events += `${join}token=${encodeURIComponent(this.token)}`;
        }
        const source = new EventSource(events);
        this.source = source;
        source.onopen = () => {
            this.ready = true;
            const pending = this.queue;
            this.queue = [];
            for (const command of pending) this._post(command);
        };
        source.onmessage = (event) => this._apply(event.data);
        source.onerror = () => {
            // EventSource 会自动重连；重连期间先把命令攒着 ✓
            this.ready = false;
        };
    }

    /** 后端下发的是完整 JS 语句：`window.__desk.applyPatch({...});`
     *  SSE 末尾可带 `__desk_src={...}` 源时间标记 ✓ */
    private _apply(script: string): void {
        let code = String(script || '');
        const marker = /\/\*__desk_src=([\s\S]*?)\*\/$/.exec(code);
        if (marker) {
            code = code.slice(0, marker.index);
            try {
                const meta = JSON.parse(marker[1]) as {
                    t?: number; kinds?: string };
                notePatchSource(Number(meta?.t),
                    String(meta?.kinds || ''));
            } catch { /* ignore */ }
        }
        try {
            // eslint-disable-next-line no-eval
            (0, eval)(code);
        } catch (error) {
            // eslint-disable-next-line no-console
            console.error('[desk] 补丁执行失败', error);
        }
        try { schedulePatchPaint(); } catch { /* ignore */ }
    }
}

/** P0-5：前端收到的同一帧补丁合并（K 线增量 / indicator last）✓ */
export function coalesceClientPatches(
        patches: Array<Record<string, any>>):
        Array<Record<string, any>> {
    const out: Array<Record<string, any>> = [];
    const mergeRows = (base: any[], delta: any[]): any[] => {
        const rows = (base || []).map((row) => Array.isArray(row)
            ? [...row] : row);
        for (const row of delta || []) {
            if (!Array.isArray(row) || row.length < 2) continue;
            const stamp = row[0];
            const last = rows[rows.length - 1];
            if (last && Array.isArray(last) && last[0] === stamp) {
                rows[rows.length - 1] = [...row];
            } else if (!last || (Array.isArray(last) && stamp > last[0])) {
                rows.push([...row]);
            } else {
                const at = rows.findIndex((item) => Array.isArray(item)
                    && item[0] === stamp);
                if (at >= 0) rows[at] = [...row];
                else rows.push([...row]);
            }
        }
        return rows;
    };
    const mergeBars = (base: any[], delta: any[]): any[] => {
        const rows = (base || []).map((row) => ({ ...row }));
        for (const row of delta || []) {
            if (!row || typeof row !== 'object') continue;
            const last = rows[rows.length - 1];
            if (last && last.time === row.time) {
                rows[rows.length - 1] = { ...row };
            } else if (!last || Number(row.time) > Number(last.time)) {
                rows.push({ ...row });
            } else {
                const at = rows.findIndex((item) => item.time === row.time);
                if (at >= 0) rows[at] = { ...row };
                    else rows.push({ ...row });
            }
        }
        return rows;
    };
    // 同目标全量快照：同一帧内只留最新一条（与服务端 coalesce_patches 一致）✓
    const snapshotFields: Record<string, string[]> = {
        book: ['symbol', 'page', 'cell'],
        orders: ['symbol', 'cell', 'cell_symbol', 'local', 'page'],
        position: ['symbol', 'cell', 'cell_symbol', 'local', 'page'],
        account: ['symbol', 'page', 'cell', 'key'],
        local_account: ['symbol', 'page', 'cell', 'key', 'local'],
        trading: ['symbol', 'page', 'cell', 'key', 'local'],
        account_kind: ['page', 'cell', 'local'],
        alerts: ['symbol', 'page', 'cell', 'local'],
        risk: [],
    };
    const snapshotIndex = new Map<string, number>();
    for (const patch of patches || []) {
        if (!patch || typeof patch !== 'object') continue;
        const last = out.length ? out[out.length - 1] : null;
        const kind = String(patch.type || '');
        const snapFields = snapshotFields[kind];
        if (snapFields) {
            const key = kind + '|' + snapFields.map((name) => (
                patch[name] === undefined || patch[name] === null
                    ? '' : String(patch[name]))).join('|');
            const at = snapshotIndex.get(key);
            if (at !== undefined) out[at] = null as any;
            snapshotIndex.set(key, out.length);
            out.push(patch);
            continue;
        }
        const sameTarget = (candidate: Record<string, any> | null): boolean => {
            if (!candidate || candidate.type !== patch.type) return false;
            if (String(candidate.symbol || candidate.name || '')
                    !== String(patch.symbol || patch.name || '')) return false;
            if (String(candidate.page || '') !== String(patch.page || '')) {
                return false;
            }
            return String(candidate.cell ?? '') === String(patch.cell ?? '');
        };
        if (last && sameTarget(last)
                && (kind === 'kline' || kind === 'local_kline'
                    || kind === 'compare_kline')) {
            if (patch.replace === false) {
                if (last.replace === false) {
                    out[out.length - 1] = {
                        ...last,
                        ...patch,
                        bars: [...(last.bars || []), ...(patch.bars || [])],
                    };
                } else {
                    out[out.length - 1] = {
                        ...last,
                        ...patch,
                        replace: last.replace,
                        bars: mergeBars(last.bars || [], patch.bars || []),
                    };
                }
                continue;
            }
            out[out.length - 1] = patch;
            continue;
        }
        if (last && sameTarget(last)
                && (kind === 'indicator' || kind === 'local_indicator')
                && String(patch.mode || '') === 'last'
                && String(last.mode || '') === 'last') {
            const items = (last.items || []).map((item: any) => ({
                ...item,
                data: Array.isArray(item.data) ? item.data.map(
                    (row: any) => Array.isArray(row) ? [...row] : row) : item.data,
            }));
            for (const update of patch.items || []) {
                const at = items.findIndex((item: any) =>
                    String(item.key || '') === String(update.key || ''));
                if (at < 0) {
                    items.push({ ...update });
                } else {
                    const old = items[at];
                    items[at] = {
                        ...old,
                        ...update,
                        data: mergeRows(old.data || [], update.data || []),
                    };
                }
            }
            out[out.length - 1] = { ...last, ...patch, items };
            continue;
        }
        out.push(patch);
    }
    return out.filter((item): item is Record<string, any> => !!item);
}

/** P0-2：桌面端本地 WebSocket 通道（ws://127.0.0.1:<port>/ws?token=...）。
 *
 * 和 QtTransport 相比：
 *   - 补丁不再走 `runJavaScript`（Qt 主线程），直接 WebSocket 帧；
 *   - K 线 / 指标 / 回放大数组走二进制帧（Float64Array）而不是 JSON 字符串；
 *   - 连接失败 / 断开时自动回退到 `QtTransport`（QWebChannel 保留 ✓）。
 */
export class WebSocketTransport implements DeskTransport {
    readonly kind = 'ws';

    private ws: WebSocket | null = null;
    private ready = false;
    private closed = false;
    private usingFallback = false;
    private warned = false;
    private queue: DeskCommand[] = [];
    private pendingPatches: Record<string, any>[] = [];
    private patchQueue: Record<string, any>[] = [];
    private patchFrame: number | undefined;
    private flushTimer: number | undefined;
    private readonly fallback: QtTransport | null;

    constructor(private readonly url: string,
                private readonly token: string = '',
                useFallback: boolean = true) {
        this.fallback = useFallback ? new QtTransport() : null;
        this._connect();
    }

    get connected(): boolean {
        if (this.ready) return true;
        return this.usingFallback && !!this.fallback && this.fallback.connected;
    }

    send(command: DeskCommand): void {
        if (this.usingFallback && this.fallback) {
            this.fallback.send(command);
            return;
        }
        if (this.ready && this.ws && this.ws.readyState === WebSocket.OPEN) {
            try {
                this.ws.send(JSON.stringify(command));
                return;
            } catch {
                /* 掉线 → 下面排队等重连 / 回退 */
            }
        }
        this.queue.push(command);
    }

    close(): void {
        this.closed = true;
        this.ready = false;
        if (this.flushTimer !== undefined) {
            window.clearTimeout(this.flushTimer);
            this.flushTimer = undefined;
        }
        if (this.patchFrame !== undefined) {
            try {
                (globalThis as unknown as {
                    cancelAnimationFrame?: (id: number) => void;
                }).cancelAnimationFrame?.(this.patchFrame);
            } catch { /* ignore */ }
            this.patchFrame = undefined;
        }
        this.patchQueue = [];
        try {
            this.ws?.close();
        } catch {
            /* 已关闭 */
        }
        this.ws = null;
    }

    private _connect(): void {
        if (typeof WebSocket === 'undefined') {
            this._switchFallback('no WebSocket');
            return;
        }
        let url = String(this.url || '');
        if (this.token) {
            const join = url.includes('?') ? '&' : '?';
            url += `${join}token=${encodeURIComponent(this.token)}`;
        }
        try {
            const ws = new WebSocket(url);
            ws.binaryType = 'arraybuffer';
            this.ws = ws;
            ws.onopen = () => {
                this.ready = true;
                const pending = this.queue;
                this.queue = [];
                for (const command of pending) {
                    try {
                        ws.send(JSON.stringify(command));
                    } catch {
                        this.queue.push(command);
                    }
                }
            };
            ws.onmessage = (event: MessageEvent) => {
                if (typeof event.data === 'string') {
                    this._onText(event.data);
                } else if (event.data instanceof ArrayBuffer) {
                    const decoded = decodeBinaryFrame(event.data);
                    if (decoded) {
                        if (typeof decoded.sourceMs === 'number') {
                            const kinds = decoded.patches?.length
                                ? decoded.patches.map((p) => String(
                                    (p as Record<string, any>).type || ''))
                                    .join(',')
                                : String((decoded.patch as Record<string, any>)?.type || '');
                            notePatchSource(decoded.sourceMs, kinds);
                        }
                        if (decoded.patches && decoded.patches.length > 0) {
                            for (const patch of decoded.patches) {
                                this._applyPatch(patch);
                            }
                        } else {
                            this._applyPatch(decoded.patch);
                        }
                    }
                }
            };
            ws.onerror = () => {
                if (!this.closed) this._switchFallback('error');
            };
            ws.onclose = () => {
                this.ready = false;
                if (!this.closed) this._switchFallback('close');
            };
        } catch (error) {
            this._switchFallback(String(error));
        }
    }

    /** WS 连接失败 / 断开 → 回退 QWebChannel（保持旧通道可用 ✓） */
    private _switchFallback(reason: string): void {
        if (this.usingFallback || this.closed) return;
        this.usingFallback = true;
        this.ready = false;
        if (!this.warned) {
            this.warned = true;
            // eslint-disable-next-line no-console
            console.warn('[desk] WS 通道不可用（' + reason + '）→ 回退 Qt 通道');
        }
        const pending = this.queue;
        this.queue = [];
        if (this.fallback) {
            for (const command of pending) this.fallback.send(command);
        }
    }

    private _onText(text: string): void {
        let message: any;
        try {
            message = JSON.parse(text);
        } catch {
            return;
        }
        if (!message || typeof message !== 'object') return;
        if (typeof message.t === 'number') {
            const kinds = message.type === 'patch'
                ? String(message.patch?.type || '')
                : (message.patches || []).map(
                    (p: Record<string, any>) => String(p?.type || '')).join(',');
            notePatchSource(message.t, kinds);
        }
        if (message.type === 'patch') {
            this._applyPatch(message.patch);
        } else if (message.type === 'patch_batch') {
            for (const patch of message.patches || []) this._applyPatch(patch);
        }
    }

    /** P0-5：收到补丁先入队，同一帧只 flush 一次（并把同目标增量合并）✓ */
    private _applyPatch(patch: Record<string, any>): void {
        if (!patch || typeof patch !== 'object') return;
        this.patchQueue.push(patch);
        if (this.patchFrame !== undefined) return;
        const raf = (globalThis as unknown as {
            requestAnimationFrame?: (cb: () => void) => number;
        }).requestAnimationFrame;
        if (typeof raf === 'function') {
            this.patchFrame = raf(() => {
                this.patchFrame = undefined;
                this._flushPatchQueue();
            });
        } else {
            this.patchFrame = window.setTimeout(() => {
                this.patchFrame = undefined;
                this._flushPatchQueue();
            }, 0) as unknown as number;
        }
    }

    private _flushPatchQueue(): void {
        const pending = this.patchQueue;
        this.patchQueue = [];
        const merged = coalesceClientPatches(pending);
        for (const patch of merged) this._applyPatchNow(patch);
        schedulePatchPaint();
    }

    private _applyPatchNow(patch: Record<string, any>): void {
        if (!patch || typeof patch !== 'object') return;
        const host = window as unknown as {
            __desk?: { applyPatch?: (value: Record<string, any>) => void };
        };
        const apply = host.__desk?.applyPatch;
        if (typeof apply === 'function') {
            let started: number | null = null;
            try {
                if (typeof performance !== 'undefined'
                        && typeof performance.now === 'function') {
                    started = performance.now();
                }
            } catch { /* ignore */ }
            apply.call(host.__desk, patch);
            if (started !== null) {
                try {
                    notePatchApply(String(patch.type || 'unknown'),
                        performance.now() - started);
                } catch { /* ignore */ }
            }
            return;
        }
        // desk.js 刚解析、registerDesk 还没跑完 → 先攒着，下一拍再喂 ✓
        this.pendingPatches.push(patch);
        if (this.flushTimer === undefined) {
            this.flushTimer = window.setTimeout(() => {
                this.flushTimer = undefined;
                const pending = this.pendingPatches;
                this.pendingPatches = [];
                for (const item of pending) this._applyPatchNow(item);
            }, 30);
        }
    }
}

/** 二进制帧解码（和 `minibt/desk/binary.py` 完全对应 ✓）。 */
export function decodeBinaryFrame(buffer: ArrayBuffer): {
    patch: Record<string, any>;
    patches?: Array<Record<string, any>>;
    sourceMs?: number;
} | null {
    if (!buffer || buffer.byteLength < 8) return null;
    const view = new DataView(buffer);
    const magic = view.getUint32(0, false);
    if (magic !== 0x44535031 && magic !== 0x44535032) return null;  // DSP1 / DSP2
    const headerLen = view.getUint32(4, true);
    if (8 + headerLen > buffer.byteLength) return null;
    let header: any;
    try {
        const raw = new Uint8Array(buffer, 8, headerLen);
        header = JSON.parse(new TextDecoder('utf-8').decode(raw));
    } catch {
        return null;
    }
    let offset = 8 + headerLen;
    const restore = (patch: Record<string, any>, blobs: any): number => {
        for (const blob of (blobs || []) as Array<Record<string, any>>) {
            const count = Number(blob.count || 0);
            const path = (blob.path || []) as Array<string | number>;
            if (blob.shape === 'records') {
                const fields = (blob.fields || []) as string[];
                const cols = fields.length;
                const total = count * cols;
                if (offset + total * 8 > buffer.byteLength) break;
                const arr = new Float64Array(buffer, offset, total);
                offset += total * 8;
                const rows = new Array(count);
                for (let i = 0; i < count; i += 1) {
                    const row: Record<string, number> = {};
                    const base = i * cols;
                    for (let c = 0; c < cols; c += 1) {
                        row[fields[c]] = arr[base + c];
                    }
                    rows[i] = row;
                }
                setBinaryPath(patch, path, rows);
            } else if (blob.shape === 'pairs') {
                const total = count * 2;
                if (offset + total * 8 > buffer.byteLength) break;
                const arr = new Float64Array(buffer, offset, total);
                offset += total * 8;
                const rows = new Array(count);
                for (let i = 0; i < count; i += 1) {
                    rows[i] = [arr[i * 2], arr[i * 2 + 1]];
                }
                setBinaryPath(patch, path, rows);
            } else if (blob.shape === 'matrix') {
                const cols = Math.max(0, Number(blob.cols || 0));
                const total = count * cols;
                if (offset + total * 8 > buffer.byteLength) break;
                const arr = new Float64Array(buffer, offset, total);
                offset += total * 8;
                const rows = new Array(count);
                for (let i = 0; i < count; i += 1) {
                    const row = new Array(cols);
                    const base = i * cols;
                    for (let c = 0; c < cols; c += 1) {
                        row[c] = arr[base + c];
                    }
                    rows[i] = row;
                }
                setBinaryPath(patch, path, rows);
            } else if (blob.shape === 'series') {
                const total = count;
                if (offset + total * 8 > buffer.byteLength) break;
                const arr = new Float64Array(buffer, offset, total);
                offset += total * 8;
                setBinaryPath(patch, path, Array.from(arr));
            }
        }
        return offset;
    };
    const sourceMs = Number(header?.t);
    const meta = Number.isFinite(sourceMs) && sourceMs > 0 ? { sourceMs } : {};
    if (magic === 0x44535032 && header?.type === 'binary_batch') {
        const patches: Array<Record<string, any>> = [];
        for (const item of (header.patches || []) as Array<Record<string, any>>) {
            const patch = item?.patch;
            if (!patch || typeof patch !== 'object') continue;
            offset = restore(patch, item.blobs);
            patches.push(patch);
        }
        if (!patches.length) return null;
        return { patch: patches[0], patches, ...meta };
    }
    const patch = header && header.patch;
    if (!patch || typeof patch !== 'object') return null;
    restore(patch, header.blobs);
    return { patch, ...meta };
}

export function decodeBinaryPatch(buffer: ArrayBuffer): Record<string, any> | null {
    const frame = decodeBinaryFrame(buffer);
    return frame ? frame.patch : null;
}

function setBinaryPath(root: Record<string, any>,
                       path: Array<string | number>, value: unknown): void {
    if (!path.length) return;
    let current: any = root;
    for (let i = 0; i < path.length - 1; i += 1) {
        const key = path[i];
        const next = path[i + 1];
        if (current[key] === undefined || current[key] === null) {
            current[key] = typeof next === 'number' ? [] : {};
        }
        current = current[key];
    }
    current[path[path.length - 1]] = value;
}

/** minibt-charts / any REST backend: override `send` or pass a URL. */
export class RestTransport implements DeskTransport {
    readonly kind = 'rest';
    readonly connected = true;

    constructor(private readonly endpoint: string,
                private readonly headers: Record<string, string> = {}) {}

    send(command: DeskCommand): void {
        void fetch(this.endpoint, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', ...this.headers },
            body: JSON.stringify(command),
        }).catch(() => undefined);
    }
}

/** No backend: records commands so tests / demos can assert on them. */
export class MockTransport implements DeskTransport {
    readonly kind = 'mock';
    readonly connected = false;
    readonly sent: DeskCommand[] = [];

    send(command: DeskCommand): void {
        this.sent.push(command);
    }

    /** test helper: get the payload of the last command with that name */
    last(cmd: string): DeskCommand | undefined {
        for (let i = this.sent.length - 1; i >= 0; i -= 1) {
            if (this.sent[i].cmd === cmd) return this.sent[i];
        }
        return undefined;
    }
}

export interface DeskBootstrap {
    /** `'qt' | 'sse' | 'rest' | 'mock'`; absent → auto-detect */
    transport?: string;
    /** REST endpoint (only used when transport === 'rest') */
    endpoint?: string;
    theme?: string;
    title?: string;
    /** browser shell：POST /events 的本地令牌（Qt 不用 ✓） */
    token?: string;
    /** P0-2：桌面 WS 地址（`ws://127.0.0.1:<port>/ws`）✓ */
    wsUrl?: string;
}

/**
 * Pick a transport from the host page.
 *
 *  - `window.__deskConfig` (written by the Python shell) wins;
 *  - QWebChannel ready (`window.pythonObject`) → Qt;
 *  - served over http(s) with a live server → Sse;
 *  - otherwise Mock (static preview / tests).
 */
export function detectTransport(config: DeskBootstrap = {}): DeskTransport {
    const wanted = (config.transport || '').toLowerCase();
    if (wanted === 'rest' && config.endpoint) {
        return new RestTransport(config.endpoint);
    }
    if (wanted === 'ws' || wanted === 'websocket') {
        if (config.wsUrl) return new WebSocketTransport(config.wsUrl, config.token || '');
        return new QtTransport();
    }
    if (wanted === 'sse') return new SseTransport(config.endpoint || '/callback', '/events', config.token || '');
    if (wanted === 'mock') return new MockTransport();
    if (wanted === 'qt') return new QtTransport();
    if (config.wsUrl) return new WebSocketTransport(config.wsUrl, config.token || '');
    if (typeof (window as any).pythonObject !== 'undefined') return new QtTransport();
    if (/^https?:$/.test(window.location.protocol)) return new SseTransport('/callback', '/events', config.token || '');
    // ★ file:// 只可能是 Qt 壳（desk.html）：QWebChannel 是**页面加载后**才注入的，
    //   这时 `pythonObject` 还不存在 —— 不能因此退回 Mock（那就永远发不出 ready ✗）。
    //   `QtTransport` 会排队等桥就绪，正好用在这里 ✓
    if (window.location.protocol === 'file:') return new QtTransport();
    return new MockTransport();
}
