/** A2 多图联动维度模型（纯函数，可单测）✓ */

export interface ChartLinkDims {
    /** 同步品种（把一格换到的合约同步到其它未锁格） */
    symbol: boolean;
    /** 同步周期 */
    cycle: boolean;
    /** 同步十字线（同品种精确价格，不同品种只对齐时间） */
    crosshair: boolean;
    /** 点击 K 线 / 时间轴 → 兄弟格跳到并居中同一时间 */
    time: boolean;
    /** 拖拽缩放 / 平移 → 同步可见时间范围 */
    range: boolean;
}

export const LINK_DIM_KEYS: Array<keyof ChartLinkDims> = [
    'symbol', 'cycle', 'crosshair', 'time', 'range',
];

export const LINK_DIM_LABELS: Record<keyof ChartLinkDims, string> = {
    symbol: '同步品种',
    cycle: '同步周期',
    crosshair: '同步十字线',
    time: '同步时间点击',
    range: '同步可见范围',
};

export const DEFAULT_LINK_DIMS: ChartLinkDims = {
    symbol: false,
    cycle: false,
    crosshair: true,
    time: true,
    range: true,
};

export const LINK_DIMS_STORAGE_KEY = 'minibt.desk.chart.linkDims';
export const LINK_ENABLED_STORAGE_KEY = 'minibt.desk.chart.linkEnabled';

export function normalizeLinkDims(raw: unknown): ChartLinkDims {
    const out: ChartLinkDims = { ...DEFAULT_LINK_DIMS };
    if (!raw || typeof raw !== 'object') return out;
    const source = raw as Record<string, unknown>;
    for (const key of LINK_DIM_KEYS) {
        if (key in source) out[key] = source[key] !== false
            && source[key] !== 0 && source[key] !== '0';
    }
    return out;
}

export function linkDimsFromJson(text: string | null | undefined): ChartLinkDims {
    if (!text) return { ...DEFAULT_LINK_DIMS };
    try {
        return normalizeLinkDims(JSON.parse(String(text)));
    } catch {
        return { ...DEFAULT_LINK_DIMS };
    }
}

export function linkDimsToJson(dims: ChartLinkDims): string {
    return JSON.stringify(normalizeLinkDims(dims));
}

export function anyLinkDim(dims: ChartLinkDims): boolean {
    return LINK_DIM_KEYS.some((key) => !!dims[key]);
}

export function linkDimActive(dims: ChartLinkDims, master: boolean,
                             key: keyof ChartLinkDims): boolean {
    return !!master && !!dims[key];
}

/** 十字线风格：同品种精确价格 / 不同品种只投影时间竖线 ✓ */
export function crosshairLinkMode(
    sourceSymbol: string,
    targetSymbol: string,
): 'price' | 'time' {
    const source = String(sourceSymbol || '');
    const target = String(targetSymbol || '');
    if (!source || !target) return 'time';
    return source === target ? 'price' : 'time';
}

export function linkEnabledFromJson(text: string | null | undefined): boolean {
    if (text === null || text === undefined) return true;
    const value = String(text).trim().toLowerCase();
    return !(value === '0' || value === 'false' || value === 'off'
        || value === 'no');
}

export function linkEnabledToJson(enabled: boolean): string {
    return enabled ? '1' : '0';
}

export function linkButtonTitle(master: boolean,
                                dims: ChartLinkDims): string {
    if (!master) return '联动：关闭（点击设置联动维度）';
    const parts = LINK_DIM_KEYS.filter((key) => dims[key])
        .map((key) => LINK_DIM_LABELS[key]);
    return `联动：${parts.length ? parts.join(' / ') : '无维度'}`;
}
