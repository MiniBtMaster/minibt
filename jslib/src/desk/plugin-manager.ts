/** P5-1 desktop plugin manager shared helpers (pure view-model formatting). */
export interface PluginManagerItem {
    id: string;
    type?: string;
    version?: string;
    enabled?: boolean;
    certified?: boolean;
    certification_note?: string;
    permission_risks?: Record<string, string>;
}

export function hasHighRisk(item: PluginManagerItem): boolean {
    return Object.values(item.permission_risks || {}).some((level) => level === 'high');
}

export function pluginManagerSummary(payload: {
    summary?: Record<string, number>;
    items?: PluginManagerItem[];
}): string {
    const summary = payload.summary || {};
    const items = payload.items || [];
    const high = items.filter(hasHighRisk).length;
    return [
        `total=${summary.total ?? items.length}`,
        `enabled=${summary.enabled ?? items.filter((item) => item.enabled).length}`,
        `certified=${summary.certified ?? items.filter((item) => item.certified).length}`,
        `high_risk=${summary.high_risk ?? high}`,
    ].join(' ');
}

export function pluginRiskLabel(item: PluginManagerItem): string {
    const entries = Object.entries(item.permission_risks || {});
    if (!entries.length) return 'none';
    return entries.map(([key, level]) => `${key}:${level}`).join(', ');
}

export function pluginActionState(item: PluginManagerItem): {
    canCertify: boolean;
    canDisable: boolean;
    badge: string;
} {
    const enabled = item.enabled !== false;
    return {
        canCertify: Boolean(item.id),
        canDisable: Boolean(item.id) && enabled,
        badge: item.certified ? 'certified' : (enabled ? 'enabled' : 'disabled'),
    };
}

export function pluginDetailView(item: PluginManagerItem): {
    id: string;
    title: string;
    risk: string;
    note: string;
} {
    return {
        id: String(item.id || ''),
        title: `${item.id} (${item.type || 'module'} v${item.version || '?'})`,
        risk: pluginRiskLabel(item),
        note: String(item.certification_note || ''),
    };
}

export function renderPluginRows(items: PluginManagerItem[]): string {
    return (items || []).map((item) => {
        const state = pluginActionState(item);
        const detail = pluginDetailView(item);
        return `<tr data-id="${detail.id}"><td>${detail.title}</td>`
            + `<td>${state.badge}</td><td>${detail.risk}</td>`
            + `<td>${detail.note}</td></tr>`;
    }).join('');
}

export function filterPlugins(
    items: PluginManagerItem[],
    query: string,
): PluginManagerItem[] {
    const needle = String(query || '').trim().toLowerCase();
    if (!needle) return [...(items || [])];
    return (items || []).filter((item) =>
        String(item.id || '').toLowerCase().includes(needle)
        || String(item.type || '').toLowerCase().includes(needle)
        || String(item.certification_note || '').toLowerCase().includes(needle));
}
