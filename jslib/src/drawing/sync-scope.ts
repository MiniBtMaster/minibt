/** 最后一轮 Item 6：多布局 / 跨品种画线同步范围与筛选 ✓ */
export interface SyncFilter {
    mode: 'all' | 'selected' | 'group';
    selectedIds?: string[];
    group?: string;
}

export interface SyncScopeOptions extends SyncFilter {
    scope: 'current' | 'layout' | 'key';
    direction?: 'push' | 'pull';
    deleteSync?: boolean;
}

export function normalizeSyncFilter(raw: unknown): SyncFilter {
    const data = raw && typeof raw === 'object'
        ? raw as Record<string, any> : {};
    const mode = String(data.mode || 'all');
    return {
        mode: mode === 'selected' || mode === 'group' ? mode : 'all',
        ...(Array.isArray(data.selectedIds)
            ? { selectedIds: data.selectedIds.map(String) } : {}),
        ...(data.group ? { group: String(data.group) } : {}),
    };
}

export function filterItemsForSync<T extends Record<string, any>>(
    items: T[], filter: SyncFilter = { mode: 'all' },
): T[] {
    const list = Array.isArray(items) ? items : [];
    if (filter.mode === 'selected') {
        const ids = new Set((filter.selectedIds || []).map(String));
        return list.filter((item) => ids.has(String(item?.id || '')));
    }
    if (filter.mode === 'group') {
        const group = String(filter.group || '');
        if (!group) return [];
        return list.filter((item) => String(item?.options?.group
            ?? item?.group ?? '') === group);
    }
    return list.slice();
}

/** 把 incoming 合并到 local：按 id 覆盖/新增；deleteMissing 时删除本地已同步旧项 ✓ */
export function mergeSyncScopeItems<T extends Record<string, any>>(
    local: T[], incoming: T[], deleteSync = true,
): { items: T[]; changed: boolean; added: number; updated: number;
    removed: number } {
    const localList = Array.isArray(local) ? local.map((item) =>
        JSON.parse(JSON.stringify(item))) : [];
    const incomingList = Array.isArray(incoming) ? incoming : [];
    const byId = new Map<string, T>();
    for (const item of localList) {
        if (item && item.id) byId.set(String(item.id), item);
    }
    let added = 0, updated = 0, removed = 0;
    const incomingIds = new Set(incomingList.map((item) =>
        String(item?.id || '')).filter(Boolean));
    if (deleteSync) {
        for (let i = localList.length - 1; i >= 0; i -= 1) {
            const item = localList[i];
            const id = String(item?.id || '');
            const synced = item?.sync === 'layout'
                || !!item?.options?.sync;
            if (synced && id && !incomingIds.has(id)) {
                localList.splice(i, 1);
                removed += 1;
            }
        }
    }
    const next = localList.slice();
    for (const raw of incomingList) {
        if (!raw || !raw.id) continue;
        const id = String(raw.id);
        const copy = JSON.parse(JSON.stringify(raw));
        const index = next.findIndex((item) => String(item?.id || '') === id);
        if (index < 0) {
            next.push(copy);
            added += 1;
        } else if (JSON.stringify(next[index]) !== JSON.stringify(copy)) {
            next[index] = copy;
            updated += 1;
        }
    }
    return { items: next, changed: added + updated + removed > 0,
        added, updated, removed };
}

export const SYNC_SCOPE_LABELS: Record<string, string> = {
    current: '仅当前格',
    layout: '同布局所有格',
    key: '同键所有图表 / 窗口',
};
