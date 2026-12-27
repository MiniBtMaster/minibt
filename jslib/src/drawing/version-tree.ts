/** 第 6 轮 Item 12：版本树 / 命名快照 / 跨设备同步（前端纯逻辑）✓ */
export interface VersionNode {
    version: number;
    parent?: number | null;
    at?: number;
    count?: number;
    ops?: unknown;
    labels?: string[];
    branch?: string;
    current?: boolean;
}

export interface NamedSnapshot {
    id: string;
    name: string;
    version: number;
    at?: number;
    count?: number;
    items?: unknown[];
}

export interface SyncDocument {
    version: number;
    updatedAt?: number;
    items: Array<Record<string, any>>;
}

export interface SyncPackage {
    format?: string;
    version?: number;
    exportedAt?: string;
    documents?: Record<string, SyncDocument>;
    snapshots?: Record<string, NamedSnapshot[]>;
}

export function buildVersionTree(
    history: Array<Record<string, any>>, currentVersion: number,
    snapshots: NamedSnapshot[] = [],
): VersionNode[] {
    const rows = (history || []).slice().sort((a, b) =>
        Number(a.version) - Number(b.version));
    const labelsByVersion = new Map<number, string[]>();
    for (const snap of snapshots || []) {
        const v = Number(snap.version);
        const list = labelsByVersion.get(v) || [];
        list.push(String(snap.name || snap.id || ''));
        labelsByVersion.set(v, list);
    }
    const nodes: VersionNode[] = [];
    let previous: number | null = null;
    for (const row of rows) {
        const version = Number(row.version) || 0;
        nodes.push({
            version,
            parent: previous,
            at: Number(row.at) || 0,
            count: Number(row.count) || 0,
            ops: row.ops,
            labels: labelsByVersion.get(version) || [],
            branch: String(row.branch || 'main'),
            current: version === Number(currentVersion),
        });
        previous = version;
    }
    const hasCurrent = nodes.some((node) =>
        node.version === Number(currentVersion));
    if (!hasCurrent && Number(currentVersion) > 0) {
        nodes.push({
            version: Number(currentVersion),
            parent: previous,
            at: Date.now() / 1000,
            count: undefined,
            labels: labelsByVersion.get(Number(currentVersion)) || [],
            branch: 'main',
            current: true,
        });
    }
    return nodes;
}

/** 本地历史 + 快照合并去重，生成简洁树文本（弹窗/导出用）✓ */
export function formatVersionTree(nodes: VersionNode[]): string {
    const lines = ['版本树：'];
    for (const node of nodes || []) {
        const labels = node.labels?.length
            ? ` [${node.labels.join(', ')}]` : '';
        lines.push(`v${node.version}${node.current ? ' (当前)' : ''}`
            + `${labels} · ${node.count ?? '?'} 条`
            + `${node.parent ? ` ← v${node.parent}` : ''}`);
    }
    return lines.join('\n');
}

/** 跨设备同步合并：同一 key 按版本 / 对象 revision 取较新，返回统计 ✓ */
export function mergeSyncPackage(
    local: Record<string, SyncDocument>,
    remote: SyncPackage, mode: 'merge' | 'replace' = 'merge',
): {
    changed: Record<string, boolean>;
    documents: Record<string, SyncDocument>;
    summary: { key: string; localVersion: number; remoteVersion: number;
        action: string; added: number; updated: number; removed: number }[];
} {
    const out: Record<string, SyncDocument> = {};
    for (const [key, doc] of Object.entries(local || {})) {
        out[key] = {
            ...doc,
            items: (doc.items || []).map((item) => ({
                ...item,
                options: { ...(item.options || {}) },
            } as Record<string, any>)),
        };
    }
    const changed: Record<string, boolean> = {};
    const summary: Array<{ key: string; localVersion: number;
        remoteVersion: number; action: string; added: number;
        updated: number; removed: number }> = [];
    const remoteDocs = remote?.documents || {};
    for (const [key, remoteDoc] of Object.entries(remoteDocs)) {
        const localDoc = out[key];
        const localVersion = Number(localDoc?.version || 0);
        const remoteVersion = Number(remoteDoc?.version || 0);
        const localItems = localDoc?.items || [];
        const remoteItems = (remoteDoc?.items || []).map((item) => ({
            ...item,
            options: { ...(item.options || {}) },
        } as Record<string, any>));
        if (!localDoc || mode === 'replace'
                || remoteVersion > localVersion) {
            out[key] = { version: Math.max(localVersion, remoteVersion),
                updatedAt: Number(remoteDoc?.updatedAt || Date.now()),
                items: remoteItems };
            changed[key] = true;
            summary.push({ key, localVersion, remoteVersion,
                action: !localDoc ? 'added'
                    : (mode === 'replace' ? 'replaced' : 'pulled'),
                added: remoteItems.length, updated: 0, removed: 0 });
            continue;
        }
        // 同版本或本地较新：按对象 id + revision 合并（LWW）
        const map = new Map<string, Record<string, any>>();
        for (const item of localItems) {
            if (item?.id) map.set(String(item.id), item);
        }
        let added = 0, updated = 0;
        for (const item of remoteItems) {
            const id = String(item?.id || '');
            if (!id) continue;
            const cur = map.get(id);
            if (!cur) {
                map.set(id, item);
                added += 1;
            } else if (Number(item.revision || 0) > Number(cur.revision || 0)) {
                map.set(id, item);
                updated += 1;
            }
        }
        const merged = [...map.values()];
        if (added || updated) {
            out[key] = {
                version: Math.max(localVersion, remoteVersion) + 1,
                updatedAt: Date.now(), items: merged,
            };
            changed[key] = true;
        } else {
            out[key] = localDoc;
        }
        summary.push({ key, localVersion, remoteVersion,
            action: added || updated ? 'merged' : 'unchanged',
            added, updated, removed: 0 });
    }
    return { changed, documents: out, summary };
}

/** 导出同步包（按 key 输出）✓ */
export function buildSyncPackage(
    documents: Record<string, SyncDocument>,
    snapshots: Record<string, NamedSnapshot[]> = {},
): string {
    return JSON.stringify({
        format: 'minibt-drawings-sync',
        version: 1,
        exportedAt: new Date().toISOString(),
        documents,
        snapshots,
    }, null, 2);
}

export function parseSyncPackage(text: string): {
    ok: boolean; package?: SyncPackage; error?: string;
} {
    try {
        const parsed = JSON.parse(String(text || ''));
        if (!parsed || typeof parsed !== 'object'
                || !parsed.documents || typeof parsed.documents !== 'object') {
            return { ok: false, error: '不是同步包文件' };
        }
        return { ok: true, package: parsed as SyncPackage };
    } catch (error) {
        return { ok: false, error: String(error) };
    }
}
