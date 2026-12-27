/** 周期分组 / 周期标签 / 持仓侧结构（P2-3：chart-page 与 local-chart-page 共用）。 */

export const CYCLE_GROUPS: Array<{
    label: string;
    items: Array<{ value: number; label: string }>;
}> = [
    { label: '秒', items: [{ value: 1, label: '1秒' },
                          { value: 5, label: '5秒' },
                          { value: 15, label: '15秒' },
                          { value: 30, label: '30秒' }] },
    { label: '分', items: [{ value: 60, label: '1分' },
                          { value: 180, label: '3分' },
                          { value: 300, label: '5分' },
                          { value: 900, label: '15分' },
                          { value: 1800, label: '30分' },
                          { value: 2700, label: '45分' }] },
    { label: '时', items: [{ value: 3600, label: '1时' },
                          { value: 7200, label: '2时' },
                          { value: 14400, label: '4时' }] },
    { label: '天', items: [{ value: 86400, label: '1天' },
                          { value: 172800, label: '2天' },
                          { value: 259200, label: '3天' },
                          { value: 604800, label: '1周' },
                          { value: 2592000, label: '1月' }] },
];

export const CYCLES: Array<{ value: number; label: string }> =
    CYCLE_GROUPS.flatMap((group) => group.items);

export function cycleLabel(cycle: number): string {
    const known = CYCLES.find((item) => item.value === cycle);
    if (known) return known.label;
    const value = Math.max(1, Math.round(Number(cycle) || 60));
    if (value % 86400 === 0) return `${value / 86400}天`;
    if (value % 3600 === 0) return `${value / 3600}时`;
    if (value % 60 === 0) return `${value / 60}分`;
    return `${value}秒`;
}

export interface PosSide {
    volume?: number | null;
    avg?: number | null;
    profit?: number | null;
    side?: string;
}
