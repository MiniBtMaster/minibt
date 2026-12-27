/** C Talyx 风格 draw document id/patch 对象模型（纯函数）✓ */
export interface DrawingDocumentItem {
    id?: string;
    type?: string;
    points?: unknown[];
    options?: Record<string, any>;
    pane?: string;
    sync?: string;
    hidden?: boolean;
    name?: string;
    [key: string]: any;
}

export type DrawingPatchOp =
    | { op: 'add'; item: DrawingDocumentItem; index?: number }
    | { op: 'update'; id: string; patch: Record<string, any> }
    | { op: 'replace'; id: string; item: DrawingDocumentItem }
    | { op: 'delete'; id: string }
    | { op: 'reorder'; ids: string[] }
    | { op: 'clear' };

export interface DrawingDocumentPayload {
    key?: string;
    version?: number;
    items?: DrawingDocumentItem[];
    ops?: DrawingPatchOp[];
    conflict?: boolean;
    reason?: string;
}

let localSeq = 0;

export function newDrawingId(): string {
    localSeq += 1;
    return 'dw' + Math.random().toString(36).slice(2, 9)
        + Date.now().toString(36).slice(-4) + localSeq.toString(36);
}

export function ensureDrawingIds(items: unknown): DrawingDocumentItem[] {
    const out: DrawingDocumentItem[] = [];
    const seen = new Set<string>();
    for (const raw of Array.isArray(items) ? items : []) {
        if (!raw || typeof raw !== 'object') continue;
        const item = { ...(raw as Record<string, any>) } as DrawingDocumentItem;
        let id = String(item.id || '').trim();
        if (!id || seen.has(id)) {
            id = newDrawingId();
            while (seen.has(id)) id = newDrawingId();
        }
        item.id = id;
        seen.add(id);
        out.push(item);
    }
    return out;
}

function cloneValue<T>(value: T): T {
    try { return JSON.parse(JSON.stringify(value)) as T; }
    catch { return value; }
}

function sameJson(a: unknown, b: unknown): boolean {
    try { return JSON.stringify(a) === JSON.stringify(b); }
    catch { return a === b; }
}

/** 全量快照 → 最小 patch 操作集合（add / update / delete / reorder）✓ */
export function diffDrawingItems(
    previousRaw: unknown,
    nextRaw: unknown,
): DrawingPatchOp[] {
    const previous = ensureDrawingIds(previousRaw);
    const next = ensureDrawingIds(nextRaw);
    const prevMap = new Map(previous.map((item) => [String(item.id), item]));
    const nextMap = new Map(next.map((item) => [String(item.id), item]));
    const ops: DrawingPatchOp[] = [];
    for (const item of next) {
        const id = String(item.id);
        const prev = prevMap.get(id);
        if (!prev) {
            ops.push({ op: 'add', item: cloneValue(item) });
            continue;
        }
        const patch: Record<string, any> = {};
        for (const field of ['type', 'points', 'options', 'pane', 'sync',
            'hidden', 'name']) {
            if (!sameJson((prev as any)[field], (item as any)[field])) {
                patch[field] = cloneValue((item as any)[field]);
            }
        }
        if (Object.keys(patch).length) {
            ops.push({ op: 'update', id, patch });
        }
    }
    for (const prev of previous) {
        const id = String(prev.id);
        if (!nextMap.has(id)) ops.push({ op: 'delete', id });
    }
    const previousOrder = previous.map((item) => String(item.id))
        .filter((id) => nextMap.has(id));
    const nextOrder = next.map((item) => String(item.id))
        .filter((id) => prevMap.has(id));
    if (!sameJson(previousOrder, nextOrder)) {
        ops.push({ op: 'reorder', ids: next.map((item) => String(item.id)) });
    }
    return ops;
}

/** 应用 patch 操作到本地对象列表（用于远端 patch / 测试）✓ */
export function applyDrawingPatch(
    itemsRaw: unknown,
    ops: DrawingPatchOp[] | undefined,
): DrawingDocumentItem[] {
    let items = ensureDrawingIds(itemsRaw).map((item) => cloneValue(item));
    for (const raw of ops || []) {
        if (!raw || typeof raw !== 'object') continue;
        const op = String((raw as any).op || '').toLowerCase();
        const did = String((raw as any).id || '');
        const findIndex = (id: string): number =>
            items.findIndex((item) => String(item.id || '') === id);
        if (op === 'add') {
            const item = cloneValue((raw as any).item
                || (raw as any)) as DrawingDocumentItem;
            item.id = String(item.id || did || newDrawingId());
            const at = findIndex(item.id);
            if (at >= 0) items[at] = item;
            else {
                const index = Number((raw as any).index);
                if (Number.isInteger(index) && index >= 0
                        && index <= items.length) {
                    items.splice(index, 0, item);
                } else items.push(item);
            }
        } else if (op === 'update') {
            const at = findIndex(did);
            if (at < 0) continue;
            const patch = ((raw as any).patch
                && typeof (raw as any).patch === 'object')
                ? (raw as any).patch : raw as Record<string, any>;
            const target = items[at];
            if (patch.options && typeof patch.options === 'object') {
                target.options = { ...(target.options || {}),
                    ...cloneValue(patch.options) };
            }
            for (const field of ['type', 'points', 'pane', 'sync', 'hidden',
                'name']) {
                if (Object.prototype.hasOwnProperty.call(patch, field)) {
                    (target as any)[field] = cloneValue(patch[field]);
                }
            }
        } else if (op === 'replace') {
            const at = findIndex(did);
            const item = cloneValue((raw as any).item
                || raw) as DrawingDocumentItem;
            item.id = String(item.id || did || newDrawingId());
            if (at >= 0) items[at] = item;
            else items.push(item);
        } else if (op === 'delete') {
            const at = findIndex(did);
            if (at >= 0) items.splice(at, 1);
        } else if (op === 'reorder') {
            const ids = Array.isArray((raw as any).ids)
                ? (raw as any).ids.map((value: unknown) => String(value)) : [];
            const order = new Map(ids.map((id: string, index: number) =>
                [id, index]));
            items = items.map((item, index) => ({ item, index }))
                .sort((a, b) => {
                    const ai = order.get(String(a.item.id));
                    const bi = order.get(String(b.item.id));
                    const av = ai === undefined || ai === null
                        ? 10 ** 9 : Number(ai);
                    const bv = bi === undefined || bi === null
                        ? 10 ** 9 : Number(bi);
                    return av === bv ? a.index - b.index : av - bv;
                }).map((entry) => entry.item);
        } else if (op === 'clear') {
            items = [];
        }
    }
    return items;
}

export function documentDocumentOf(payload: any): {
    key: string; version: number; items: DrawingDocumentItem[];
} {
    const key = String(payload?.key || payload?.id || '');
    const version = Number(payload?.version);
    const items = ensureDrawingIds(payload?.items);
    return { key, version: Number.isFinite(version) ? version : 0, items };
}

/** Item 12：回放文档操作日志（多版本 ops 序列）✓ */
export function replayPatchHistory(
    initialItems: unknown,
    history: Array<{ version?: number; ops?: DrawingPatchOp[] }
        | DrawingPatchOp[]>,
): { items: DrawingDocumentItem[]; versions: number[] } {
    let items = ensureDrawingIds(initialItems);
    const versions: number[] = [];
    for (const entry of history || []) {
        const ops = Array.isArray(entry)
            ? entry as DrawingPatchOp[]
            : (entry?.ops || []);
        items = applyDrawingPatch(items, ops);
        if (!Array.isArray(entry) && entry?.version !== undefined) {
            versions.push(Number(entry.version));
        }
    }
    return { items, versions };
}

/** Item 13：整布局画线包（版本 + 校验和）✓ */
export function drawingBundleChecksum(keys: Record<string, unknown>): string {
    const text = JSON.stringify(keys || {});
    let hash = 5381;
    for (let i = 0; i < text.length; i += 1) {
        hash = ((hash * 33) ^ text.charCodeAt(i)) >>> 0;
    }
    return hash.toString(16);
}

export function encodeDrawingBundle(
    keys: Record<string, unknown>,
    extras?: Record<string, unknown>,
): string {
    const payload: Record<string, unknown> = {
        format: 'minibt-drawings-bundle',
        version: 1,
        exportedAt: new Date().toISOString(),
        keys: keys || {},
        checksum: extras && Object.keys(extras).length
            ? drawingBundleChecksum({ keys: keys || {}, extras })
            : drawingBundleChecksum(keys || {}),
    };
    if (extras && Object.keys(extras).length) payload.extras = extras;
    return JSON.stringify(payload, null, 2);
}

export function decodeDrawingBundle(text: string): {
    ok: boolean; reason?: string;
    keys: Record<string, unknown[]>; count: number;
    extras?: Record<string, unknown>;
} {
    try {
        const parsed = JSON.parse(String(text || ''));
        if (!parsed || parsed.format !== 'minibt-drawings-bundle') {
            return { ok: false, reason: '不是画线包文件', keys: {}, count: 0 };
        }
        const keys = parsed.keys && typeof parsed.keys === 'object'
            ? parsed.keys as Record<string, unknown[]> : {};
        const extras = parsed.extras && typeof parsed.extras === 'object'
            ? parsed.extras as Record<string, unknown> : undefined;
        const validChecksum = parsed.checksum
            && (parsed.checksum === drawingBundleChecksum(keys)
                || (extras && parsed.checksum
                    === drawingBundleChecksum({ keys, extras })));
        if (parsed.checksum && !validChecksum) {
            return { ok: false, reason: '校验和不匹配（文件已损坏）',
                keys: {}, count: 0 };
        }
        const clean: Record<string, unknown[]> = {};
        let count = 0;
        for (const [key, value] of Object.entries(keys)) {
            if (!Array.isArray(value)) continue;
            clean[key] = value;
            count += value.length;
        }
        return { ok: true, keys: clean, count,
            ...(extras ? { extras } : {}) };
    } catch {
        return { ok: false, reason: 'JSON 解析失败', keys: {}, count: 0 };
    }
}
