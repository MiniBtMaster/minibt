/**
 * 多布局画线：**共用一个画线工具** + 按「合约|周期」持久化 ✓
 *
 * 用户 2026-10-29 需求：
 *  1. 多图表布局里所有图共用一个画线工具，统一由工具栏「画线」按钮显隐；
 *  2. 画线本地持久化，键 = `合约|周期`（同一个品种不同周期各画各的，
 *     **不**把一个品种所有周期的画线混到一起 —— 之前验证过会乱 ✗）。
 *
 * 实现要点：
 *  * pylightcharts 的 `ToolBox.saveDrawings()` 会调用
 *    `window.callbackFunction('save_drawings<handlerId>_~_<json>')` →
 *    这里 hook 住这条消息，按 handlerId 找到「哪一格」，再把画线交给 desk
 *    后端存盘（Qt / 浏览器两种壳都走同一条 `callbackFunction` ✓）；
 *  * 每格的工具箱**都建出来但默认隐藏**（不建的话 `loadDrawings()` 无处可载），
 *    工具栏按钮只显示**当前格**那一个 → 视觉上就是“共用一个工具”；
 *  * 同键的多格（比如左右两图都是 ag2612|1分）拿到同一份画线 ✓。
 */

import {
    applyDrawingPatch, diffDrawingItems, replayPatchHistory,
    type DrawingPatchOp,
} from '../drawing/document';
import {
    enqueueOfflineOp, flushOfflineQueue, readOfflineQueue,
} from '../drawing/offline-queue';

interface CellInfo {
    /** handler id（`Handler` 构造时给的那个，save_drawings 回调里带 ✓） */
    id: string;
    /** 持久化键：`<合约>|<周期秒>` ✓ */
    key: string;
    /** pylightcharts `Handler`（要 `.toolBox` / `.createToolBox()`） */
    handler: unknown;
}

interface BoxLike {
    div?: HTMLElement;
    loadDrawings?: (items: unknown[]) => void;
    clearDrawings?: () => void;
    /** `ToolBox.repositionDrawings()`：K 线到齐后按时间重新对齐 ✓ */
    repositionDrawings?: () => void;
    /** `ToolBox.drawingCount()`：自检「内容还在、画布空了」✓ */
    drawingCount?: () => number;
    /** `ToolBox.drawingBusy()`：正在画 / 正在拖 → 不要重载 ✓ */
    drawingBusy?: () => boolean;
    /** 副图 pane 出现后重试挂载暂存的画线 ✓ */
    retryPaneDrawings?: () => void;
    setDrawingsVisible?: (visible: boolean) => void;
}

export interface DrawingsSyncOptions {
    /** 当前每格（每次调用都现算：换合约 / 换周期 / 换布局后 ✓） */
    cells: () => CellInfo[];
    /** 存一份画线（空数组 = 删除该键） */
    save: (key: string, items: unknown[]) => void;
    /** C 文档 patch 通道：发送最小操作集合（add/update/delete/reorder）✓ */
    patch?: (key: string, ops: DrawingPatchOp[], baseVersion?: number,
        items?: unknown[], merge?: boolean) => void;
    onConflict?: (payload: {
        key?: string; version?: number; ops?: DrawingPatchOp[];
        items?: unknown[]; reason?: string;
    }) => void;
    /** 请求某个键的画线（后端随后推 `{type:'drawings', key, items}` ✓） */
    request?: (key: string) => void;
    /** 写一行运行日志（排障：收包 / 自愈 / 加载失败 ✓） */
    log?: (text: string, level?: string) => void;
    /**
     * **兜底格**：回调里的 handlerId 对不上任何已知格时用它（当前活跃格）✓
     *
     * 用户实测（2026-11-16，左右布局）：**格 1** 的右键「Delete Drawing」
     * 删不掉画线，只有「删除所有画线」有效；格 2 正常。
     * 根因是回调里的 id 与 `cellHandlerIds[0]` 不一致（重建格子 / 单格→多格
     * 时旧 id 残留）→ `SAVERS.get(id)` 落空，删除结果被丢弃 ✗。
     */
    fallback?: () => { id: string; key: string } | null;
    /** 本地保存成功后（布局级同步 / 外部集成用 ✓） */
    onSaved?: (key: string, items: unknown[], previous?: unknown[]) => void;
    /** 用户修改画线前（撤销栈记操作前快照）✓ */
    beforeSave?: () => void;
    /** 用户修改画线后（撤销栈提交）✓ */
    onChange?: () => void;
    /** 最后一轮 Item 4：同步状态 / 在线判断（离线队列重放）✓ */
    onStatus?: (status: 'syncing' | 'synced' | 'offline' | 'conflict',
        text?: string) => void;
    isOnline?: () => boolean;
}

/** handlerId → 保存回调（`save_drawings<id>_~_<json>` 用 ✓） */
const SAVERS = new Map<string, (json: string) => void>();
/** key → 保存回调（id 兜底时按 key 找 ✓） */
const KEY_SAVERS = new Map<string, (json: string) => void>();
/** 最后注册的兜底（一页一个 ChartPage，够用 ✓） */
let FALLBACK: (() => { id: string; key: string } | null) | null = null;
let hooked = false;

/** 跨窗口 / 跨页同步：BroadcastChannel + localStorage（同源窗口）✓ */
const SYNC_STORAGE_KEY = 'minibt.desk.drawingsSync';
const SYNC_CHANNEL_NAME = 'minibt-desk-drawings';

function installHook(): void {
    if (hooked) return;
    hooked = true;
    const host = window as unknown as { callbackFunction?: Function };
    const wrap = (): void => {
        const original = host.callbackFunction;
        if (typeof original !== 'function') return;
        if ((original as unknown as { __deskDrawings?: boolean }).__deskDrawings) {
            return;
        }
        const hookedFn = function (this: unknown, message: string) {
            const text = String(message ?? '');
            if (text.startsWith('save_drawings')) {
                const rest = text.slice('save_drawings'.length);
                const cut = rest.indexOf('_~_');
                if (cut > 0) {
                    const id = rest.slice(0, cut);
                    let saver = SAVERS.get(id);
                    if (!saver && FALLBACK) {
                        // ★ id 对不上（重建格子后旧 id 残留）→ 用活跃格兜底，
                        //   否则格 1 的"删除画线"会被静默丢弃 ✗
                        const cell = FALLBACK();
                        if (cell?.key) {
                            saver = (json: string) => {
                                const target = FALLBACK?.() || cell;
                                const byKey = KEY_SAVERS.get(target.key);
                                if (byKey) byKey(json);
                            };
                            SAVERS.set(id, saver);   // 记住，下次直接命中 ✓
                        }
                    }
                    if (saver) {
                        try {
                            saver(rest.slice(cut + 3));
                        } catch {
                            /* 解析失败不打断画线 ✓ */
                        }
                        return;
                    }
                }
            }
            return original.apply(this, arguments as never);
        };
        (hookedFn as unknown as { __deskDrawings?: boolean })
            .__deskDrawings = true;
        host.callbackFunction = hookedFn as unknown as Function;
    };
    wrap();
    // Qt 壳 / pylightcharts 可能在页面加载后才绑定 callbackFunction → 补装 ✓
    window.setTimeout(wrap, 800);
    window.setTimeout(wrap, 3000);
}

export class DrawingsSync {
    /** `key -> 画线列表`（后端推来 / 本地保存后都缓一份，换格不用再问 ✓） */
    private readonly cache = new Map<string, unknown[]>();
    private readonly ids = new Set<string>();
    /** 每个格**已经画上去**的内容指纹（避免无谓 clear→load 丢线 ✓） */
    private readonly applied = new WeakMap<object, string>();
    /** 本页实例 id：跨窗口广播时忽略自己的回声 ✓ */
    private readonly clientId = 'd' + Math.random().toString(36).slice(2)
        + Date.now().toString(36);
    private channel: BroadcastChannel | null = null;
    private lastPollAt = 0;
    private readonly versions = new Map<string, number>();
    private readonly conflicts = new Map<string, {
        key?: string; version?: number; ops?: DrawingPatchOp[];
        items?: unknown[]; reason?: string;
    }>();
    private readonly histories = new Map<string, Array<{
        version: number; ops: DrawingPatchOp[];
    }>>();

    constructor(private readonly options: DrawingsSyncOptions) {
        this._installCrossWindow();
        try {
            const host = window as unknown as {
                addEventListener?: (name: string,
                    fn: (ev: any) => void) => void;
            };
            host.addEventListener?.('online', () => this.flushOffline());
        } catch { /* ignore */ }
    }

    private _online(): boolean {
        try {
            const explicit = this.options.isOnline?.();
            if (explicit === false) return false;
            if (explicit === true) return true;
            if (typeof navigator !== 'undefined'
                    && navigator.onLine === false) return false;
        } catch { /* ignore */ }
        return true;
    }

    private _persist(key: string, items: unknown[], ops: DrawingPatchOp[],
                     baseVersion: number, forceSave = false): void {
        if (!this._online()) {
            enqueueOfflineOp({ key, items, ops, baseVersion });
            this.options.onStatus?.('offline', '离线，已保存到待同步队列');
            return;
        }
        this.options.onStatus?.('syncing', `正在保存 ${key}`);
        try {
            if (!forceSave && this.options.patch && ops.length) {
                this.options.patch(key, ops, baseVersion, items);
            } else {
                this.options.save(key, items);
            }
            this.options.onStatus?.('synced', `已同步 ${key}`);
        } catch (error) {
            enqueueOfflineOp({ key, items, ops, baseVersion });
            this.options.onStatus?.('offline', `保存失败已入队：${String(error)}`);
        }
    }

    /** 网络恢复 / 定时调用：重放离线队列 ✓ */
    flushOffline(): number {
        if (!this._online()) return 0;
        const pending = readOfflineQueue().length;
        if (!pending) return 0;
        const result = flushOfflineQueue((op) => {
            if (!this._online()) return false;
            if (op.ops && op.ops.length && this.options.patch) {
                this.options.patch(op.key, op.ops, op.baseVersion,
                    op.items as unknown[] | undefined, op.merge);
            } else {
                this.options.save(op.key, op.items || []);
            }
            return true;
        });
        if (result.sent) {
            this.options.log?.(
                `画线离线队列并发送出 ${result.sent} 条`
                + (result.remaining ? `，剩余 ${result.remaining}` : ''));
            this.options.onStatus?.(result.remaining ? 'offline' : 'synced',
                result.remaining
                    ? `仍有 ${result.remaining} 条待同步`
                    : `离线修改已同步（${result.sent} 条）`);
        }
        return result.sent;
    }

    private _installCrossWindow(): void {
        try {
            if (typeof BroadcastChannel !== 'undefined') {
                this.channel = new BroadcastChannel(SYNC_CHANNEL_NAME);
                this.channel.onmessage = (event: MessageEvent) => {
                    const data = event?.data;
                    if (!data || data.clientId === this.clientId) return;
                    this.apply({ key: data.key, items: data.items,
                        version: data.version });
                };
            }
        } catch { this.channel = null; }
        try {
            const host = window as unknown as {
                addEventListener?: (name: string, fn: (ev: any) => void) => void;
            };
            host.addEventListener?.('storage', (event: any) => {
                if (String(event?.key || '') !== SYNC_STORAGE_KEY) return;
                try {
                    const data = JSON.parse(String(event?.newValue || ''));
                    if (!data || data.clientId === this.clientId) return;
                    this.apply({ key: data.key, items: data.items,
                        version: data.version });
                } catch { /* ignore */ }
            });
        } catch { /* ignore */ }
    }

    private _broadcast(key: string, items: unknown[]): void {
        const payload = { key, items, clientId: this.clientId,
            version: this.versions.get(key) ?? 0, at: Date.now() };
        try { this.channel?.postMessage(payload); } catch { /* ignore */ }
        try {
            if (typeof window !== 'undefined' && window.localStorage) {
                window.localStorage.setItem(SYNC_STORAGE_KEY,
                    JSON.stringify(payload));
            }
        } catch { /* ignore */ }
    }

    private _signature(key: string, items: unknown[]): string {
        let body = '';
        try { body = JSON.stringify(items); }
        catch { body = `len:${items.length}`; }
        return `${key}|${body}`;
    }

    /** 重建格子 / 换合约 / 换周期 / 换布局后调用 ✓ */
    refresh(): void {
        installHook();
        FALLBACK = this.options.fallback || null;
        const cells = this.options.cells();
        const alive = new Set(cells.map((cell) => cell.id));
        for (const id of [...this.ids]) {
            if (!alive.has(id)) {
                SAVERS.delete(id);
                this.ids.delete(id);
            }
        }
        for (const cell of cells) {
            if (!cell.id) continue;
            this.ids.add(cell.id);
            const save = (json: string) =>
                this._onSave(cell.key, json, cell.id);
            SAVERS.set(cell.id, save);
            KEY_SAVERS.set(cell.key, save);
            // ★ 有些版本里 handler 的 id 与记录的不同（重建格子后旧 id 残留）
            //   → 把**当前** handler 的 id 也注册一遍，双保险 ✓
            const liveId = String((cell.handler as unknown as { id?: string })
                ?.id || '');
            if (liveId && liveId !== cell.id) SAVERS.set(liveId, save);
            this._applyTo(cell);
        }
    }

    /** 后端 / 其它窗口推来的 `{type:'drawings', key, items}` ✓ */
    apply(payload: { key?: string; items?: unknown[];
        version?: number; conflict?: boolean }): void {
        const key = String(payload.key || '');
        if (!key) return;
        const version = Number(payload.version);
        if (Number.isFinite(version) && version >= 0) {
            this.versions.set(key, version);
        }
        const items = Array.isArray(payload.items) ? payload.items : [];
        const previous = this.cache.get(key);
        const changed = !previous
            || this._signature(key, previous) !== this._signature(key, items);
        this.cache.set(key, items);
        if (changed) {
            this.options.log?.(`画线收到：${key}（${items.length} 条）`);
        }
        for (const cell of this.options.cells()) {
            if (cell.key === key) this._applyTo(cell);
        }
    }

    /** C 文档 patch 补丁：优先用后端完整 items，否则本地应用 ops ✓ */
    applyPatch(payload: {
        key?: string; version?: number; items?: unknown[];
        ops?: DrawingPatchOp[]; conflict?: boolean;
    }): void {
        const key = String(payload?.key || '');
        if (!key) return;
        if (payload?.conflict) {
            this.conflicts.set(key, payload);
            this.options.onStatus?.('conflict', `画线版本冲突：${key}`);
            try { this.options.onConflict?.(payload); } catch { /* ignore */ }
            return;
        }
        const version = Number(payload?.version);
        if (Number.isFinite(version) && version >= 0) {
            this.versions.set(key, version);
        }
        const ops = Array.isArray(payload?.ops) ? payload.ops : [];
        if (ops.length && Number.isFinite(version)) {
            const list = this.histories.get(key) || [];
            if (!list.some((row) => row.version === version)) {
                list.push({ version, ops });
                if (list.length > 100) list.splice(0, list.length - 100);
                this.histories.set(key, list);
            }
        }
        const items = Array.isArray(payload?.items)
            ? payload.items
            : applyDrawingPatch(this.cache.get(key) || [], ops);
        this.apply({ key, items, version });
    }

    /** Item 14：解决版本冲突（采用服务器 / 强制合并本地）✓ */
    resolveConflict(key: string, choice: 'theirs' | 'mine',
                    ops?: DrawingPatchOp[]): boolean {
        const pending = this.conflicts.get(String(key || ''));
        if (!pending) return false;
        this.conflicts.delete(String(key || ''));
        if (choice === 'mine' && this.options.patch) {
            this.options.patch(String(key || ''), ops || pending.ops || [],
                Number(pending.version) || 0, undefined, true);
            return true;
        }
        this.apply({ key: pending.key, items: pending.items,
            version: pending.version });
        return true;
    }

    pendingConflict(key: string): boolean {
        return this.conflicts.has(String(key || ''));
    }

    itemsOf(key: string): unknown[] {
        return [...(this.cache.get(String(key || '')) || [])];
    }

    versionOf(key: string): number {
        return Number(this.versions.get(String(key || '')) || 0);
    }

    historyOf(key: string): Array<{ version: number; ops: DrawingPatchOp[] }> {
        return [...(this.histories.get(String(key || '')) || [])];
    }

    /** Item 12：回放本地补丁历史并返回恢复后的 items（不直接落盘）✓ */
    replayHistory(key: string, initialItems?: unknown): unknown[] {
        const base = initialItems !== undefined
            ? initialItems : (this.cache.get(String(key || '')) || []);
        return replayPatchHistory(base,
            this.histories.get(String(key || '')) || []).items;
    }

    /** 清掉某个键（所有同键的格一起清，后端也删掉 ✓） */
    clear(key: string): void {
        if (!key) return;
        this.options.beforeSave?.();
        this.cache.set(key, []);
        for (const cell of this.options.cells()) {
            if (cell.key !== key) continue;
            this._box(cell)?.clearDrawings?.();
        }
        KEY_SAVERS.set(key, (json) => this._onSave(key, json));
        this._markApplied(key, [], '');
        this._broadcast(key, []);
        this._persist(key, [], [], this.versions.get(key) ?? 0, true);
        this.options.onSaved?.(key, []);
        this.options.onChange?.();
    }

    /** 撤销 / 重做用：当前所有画线键的深拷贝（key = 合约|周期）✓ */
    snapshot(): Record<string, unknown[]> {
        const out: Record<string, unknown[]> = {};
        for (const key of [...this.cache.keys()].sort()) {
            const items = this.cache.get(key) || [];
            try {
                out[key] = JSON.parse(JSON.stringify(items)) as unknown[];
            } catch {
                out[key] = [];
            }
        }
        return out;
    }

    /**
     * 撤销 / 重做恢复画线：直接写缓存、重载到画布并保存到后端 ✓
     *
     * 不触发 beforeSave / onChange（避免恢复过程产生新的历史记录）。
     */
    restore(store: Record<string, unknown[]>): void {
        const keys = new Set<string>([
            ...this.cache.keys(),
            ...Object.keys(store || {}),
        ]);
        for (const key of keys) {
            const raw = store && Object.prototype.hasOwnProperty.call(store, key)
                ? store[key] : [];
            const items = Array.isArray(raw) ? raw : [];
            let next: unknown[] = [];
            try {
                next = JSON.parse(JSON.stringify(items)) as unknown[];
            } catch {
                next = [];
            }
            const previous = this.cache.get(key) || [];
            const changed = JSON.stringify(previous) !== JSON.stringify(next);
            this.cache.set(key, next);
            for (const cell of this.options.cells()) {
                if (cell.key === key) this._applyTo(cell, true);
            }
            if (changed) {
                this._broadcast(key, next);
                this.options.save(key, next);
            }
        }
    }

    /** 隐藏 / 显示**所有格**的画线（保留数据，不删除 ✓） */
    setDrawingsVisible(visible: boolean): void {
        for (const cell of this.options.cells()) {
            this._box(cell)?.setDrawingsVisible?.(visible);
        }
    }

    /** 工具箱显隐：**只显示当前格**（多布局共用一个 ✓） */
    showToolBox(visible: boolean, activeId: string): void {
        for (const cell of this.options.cells()) {
            const box = this._box(cell);
            if (!box?.div) continue;
            box.div.style.display = visible && cell.id === activeId
                ? 'flex' : 'none';
        }
    }

    /**
     * **按时间重新对齐所有画线**（K 线到了 / 窗口长度变了 时调 ✓）
     *
     * 用户 2026-11-26：重新打开**同周期同合约**的图表，画线的起点跑到另一个
     * 日期上。原因：`loadDrawings()` 是在页面刚打开、`series.data()` 还空着
     * 的时候跑的 → 那时只能保住保存的 `logical`（旧窗口里的 bar 序号）；
     * 新窗口的 bar 数量不同 → 序号就不对了 ✗。K 线到齐后必须再按 `time` 换一次
     * （`ToolBox.repositionDrawings()`），画线才会回到真正画它的那根 bar 上 ✓
     */
    reposition(): void {
        for (const cell of this.options.cells()) {
            const box = this._box(cell);
            try {
                box?.repositionDrawings?.();
            } catch {
                /* 对齐失败不影响 K 线 / 其它格 ✓ */
            }
        }
    }

    private _markApplied(key: string, items: unknown[], skipId: string): void {
        const signature = this._signature(key, items);
        for (const cell of this.options.cells()) {
            if (cell.key !== key) continue;
            if (skipId && cell.id === skipId) continue;
            const owner = (cell.handler || cell) as object;
            this.applied.set(owner, signature);
        }
    }

    private _onSave(key: string, json: string, sourceId = ''): void {
        let items: unknown[] = [];
        try {
            const parsed = JSON.parse(json) as unknown;
            items = Array.isArray(parsed) ? parsed : [];
        } catch {
            return;                       // 坏数据不落盘 ✓
        }
        this.options.beforeSave?.();
        const previous = this.cache.get(key) || [];
        this.cache.set(key, items);
        const signature = this._signature(key, items);
        for (const cell of this.options.cells()) {
            if (cell.key !== key) continue;
            if (sourceId && cell.id === sourceId) {
                // 发起保存的格画布已经是最新内容 → 标记指纹，避免后端回声重载 ✓
                const owner = (cell.handler || cell) as object;
                this.applied.set(owner, signature);
            } else {
                this._applyTo(cell, true);
            }
        }
        this._broadcast(key, items);
        const ops = diffDrawingItems(previous, items);
        this._persist(key, items, ops, this.versions.get(key) ?? 0,
            !this.options.patch || !ops.length);
        this.options.onSaved?.(key, items, previous);
        this.options.onChange?.();
    }

    private _box(cell: CellInfo): BoxLike | null {
        const handler = cell.handler as unknown as {
            toolBox?: BoxLike;
            createToolBox?: () => void;
        } | null;
        if (!handler) return null;
        // 不建工具箱的话 `loadDrawings()` 无处可载（隐藏着也要建 ✓）
        if (!handler.toolBox) handler.createToolBox?.();
        return handler.toolBox || null;
    }

    /**
     * **自检 / 自愈**：缓存里明明有画线，但画布上一个都没有 → 重新加载 ✓
     *
     * 用户 2026-11-26：重启后画线先正常显示，过一会又“消失”了（落盘文件
     * 一直是好的）—— 说明前端某个路径把画布清掉了又没重新加载（换布局重建
     * 格子 / 工具箱被替换 / 切合约的兜底清理…）。这里每 2 秒查一次：
     * 有内容、没正在画 → 补回来；正常情况一次都不做（几乎零开销）✓
     */
    ensure(): void {
        const now = Date.now();
        if (this.options.request && now - this.lastPollAt > 5000) {
            this.lastPollAt = now;
            const keys = new Set(this.options.cells()
                .map((cell) => cell.key).filter(Boolean));
            for (const key of keys) this.options.request(key);
        }
        for (const cell of this.options.cells()) {
            const items = this.cache.get(cell.key);
            if (!items || !items.length) continue;
            const box = this._box(cell);
            if (!box?.drawingCount) continue;
            try {
                box.retryPaneDrawings?.();
                if (box.drawingBusy?.()) continue;
                if ((Number(box.drawingCount()) || 0) > 0) continue;
            } catch {
                continue;
            }
            // ★ 画布上有内容却空了 → 记一行日志（下次复现就能定位是谁清的 ✓）
            this.options.log?.(
                `画线自愈：${cell.key} 画布被清空，重新加载 ${items.length} 条`,
                'warning');
            this._applyTo(cell, true);
        }
    }

    private _applyTo(cell: CellInfo, force = false): void {
        const box = this._box(cell);
        if (!box) return;
        const items = this.cache.get(cell.key);
        if (items === undefined) {
            // 没缓存过 → 先问后端；**别先清空**（清完要等一个来回才能补上，
            // 这段时间画线就“闪没了”✗）
            if (force) box.clearDrawings?.();
            this.options.request?.(cell.key);
            return;
        }
        // ★ 内容指纹（不只是条数）：后端推来「同样条数但坐标 / 样式变了」
        //   的画线时，不能被条数 memo 误判为未变化而跳过重载 ✓
        let body = '';
        try {
            body = JSON.stringify(items);
        } catch {
            body = `len:${items.length}`;
        }
        const signature = `${cell.key}|${body}`;
        const owner = (cell.handler || cell) as object;
        if (!force) {
            // ★ 同一份内容已经在画布上 → 不要再清一次重画
            //   （以前每次 refresh 都 clear→load，中间任何异常/重建都会丢线 ✗）
            if (this.applied.get(owner) === signature) return;
        }
        this.applied.set(owner, signature);
        box.clearDrawings?.();
        if (items.length) box.loadDrawings?.(items);
    }
}
