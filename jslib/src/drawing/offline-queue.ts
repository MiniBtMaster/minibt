/** 最后一轮 Item 4：画线离线修改队列（网络恢复后重放）✓ */
export interface OfflineDrawingOp {
    id: string;
    at: number;
    key: string;
    items?: unknown[];
    ops?: any[];
    baseVersion?: number;
    merge?: boolean;
}

export const OFFLINE_QUEUE_KEY = 'minibt.desk.chart.drawingOfflineQueue';
const MAX_QUEUE = 200;

function storage(): Storage | null {
    try { return typeof window !== 'undefined'
        ? window.localStorage || null : null; }
    catch { return null; }
}

export function readOfflineQueue(): OfflineDrawingOp[] {
    try {
        const raw = storage()?.getItem(OFFLINE_QUEUE_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        if (!Array.isArray(parsed)) return [];
        return parsed.filter((row) => row && typeof row === 'object'
            && typeof row.key === 'string')
            .map((row, index) => ({
                id: String(row.id || `off-${index}`),
                at: Number(row.at) || 0,
                key: String(row.key),
                ...(Array.isArray(row.items) ? { items: row.items } : {}),
                ...(Array.isArray(row.ops) ? { ops: row.ops } : {}),
                ...(row.baseVersion !== undefined
                    ? { baseVersion: row.baseVersion } : {}),
                ...(row.merge ? { merge: true } : {}),
            }));
    } catch { return []; }
}

export function writeOfflineQueue(queue: OfflineDrawingOp[]): void {
    try {
        storage()?.setItem(OFFLINE_QUEUE_KEY,
            JSON.stringify((queue || []).slice(-MAX_QUEUE)));
    } catch { /* ignore */ }
}

/** 入队：同一 key 连续完整保存会合并成最后一次全量 items ✓ */
export function enqueueOfflineOp(
    op: Omit<OfflineDrawingOp, 'id' | 'at'> & { id?: string; at?: number },
): OfflineDrawingOp[] {
    const queue = readOfflineQueue();
    const next: OfflineDrawingOp = {
        ...op,
        id: String(op.id || `off-${Date.now()}-${Math.random()
            .toString(36).slice(2, 6)}`),
        at: Number(op.at) || Date.now(),
    };
    if (Array.isArray(next.items)) {
        // 全量保存只保留该 key 最新一份（避免旧快照覆盖新快照）
        const kept = queue.filter((row) => row.key !== next.key
            || Array.isArray(row.ops));
        kept.push(next);
        writeOfflineQueue(kept);
        return kept;
    }
    queue.push(next);
    writeOfflineQueue(queue);
    return queue;
}

export function clearOfflineQueue(): void {
    try { storage()?.removeItem(OFFLINE_QUEUE_KEY); }
    catch { /* ignore */ }
}

/** 按顺序重放；sender 返回 false 时保留剩余队列 ✓ */
export function flushOfflineQueue(
    sender: (op: OfflineDrawingOp) => boolean,
    onSent?: (op: OfflineDrawingOp) => void,
): { sent: number; remaining: number } {
    const queue = readOfflineQueue();
    let index = 0;
    for (; index < queue.length; index += 1) {
        const op = queue[index];
        let ok = false;
        try { ok = sender(op) !== false; }
        catch { ok = false; }
        if (!ok) break;
        try { onSent?.(op); } catch { /* ignore */ }
    }
    const remaining = queue.slice(index);
    if (remaining.length) writeOfflineQueue(remaining);
    else clearOfflineQueue();
    return { sent: index, remaining: remaining.length };
}
