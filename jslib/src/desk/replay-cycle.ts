/**
 * 回放周期菜单：支持天勤日线以内**任意整数秒**（17 / 120 / 3400 …）✓
 *
 * 回放工具条的「更换周期」以前只有固定 7 档，图表上设了 120 秒等自定义
 * 周期时无法从回放菜单选择；这里把「当前图表周期 / 当前回放自定义周期」
 * 一并放进菜单，并保留自定义输入入口。
 */
export interface ReplayCyclePreset {
    cycle: number;
    label: string;
}

export interface ReplayCycleOption {
    cycle: number;
    label: string;
    checked: boolean;
}

export function replayCycleLabel(cycle: number): string {
    const value = Math.max(1, Math.round(Number(cycle) || 60));
    if (value % 86400 === 0) return `${value / 86400}天`;
    if (value % 3600 === 0) return `${value / 3600}时`;
    if (value % 60 === 0) return `${value / 60}分`;
    return `${value}秒`;
}

export function replayCycleOptions(
    chartCycle: number,
    replayCycle: number,
    presets: ReadonlyArray<ReplayCyclePreset>,
): ReplayCycleOption[] {
    const chart = Math.max(1, Math.round(Number(chartCycle) || 60));
    const current = replayCycle > 0
        ? Math.max(1, Math.round(Number(replayCycle)))
        : chart;
    const presetCycles = new Set(presets.map((item) => item.cycle));
    const out: ReplayCycleOption[] = [];
    const seen = new Set<number>();

    const add = (cycle: number, label: string, suffix = '') => {
        if (!cycle || seen.has(cycle)) return;
        seen.add(cycle);
        out.push({
            cycle,
            label: `${label}${suffix}`,
            checked: cycle === current,
        });
    };

    // 自定义图表周期（如 120 秒 / 17 秒）不在固定档位里 → 菜单直接可选 ✓
    if (!presetCycles.has(chart)) {
        add(chart, replayCycleLabel(chart), '（当前图表周期）');
    }
    if (!presetCycles.has(current)) {
        add(current, replayCycleLabel(current), '（当前回放周期）');
    }
    for (const item of presets) {
        add(item.cycle, item.label);
    }
    return out;
}
