/** 主图 : 每个副图的高度比例（右键「比例」菜单 / 窗格拖动共用）✓
 *
 * 独立成小模块：图表核心包要 `normalizePaneRatio`，但右键菜单本体已移到
 * 按需加载的 `chart-extras` chunk，避免把整张菜单打进核心 ✓ */
export const PANE_RATIOS = [2, 3, 4, 5] as const;
export const DEFAULT_PANE_RATIO = 3;

export function normalizePaneRatio(value: unknown): number {
    const ratio = Math.round(Number(value));
    return (PANE_RATIOS as readonly number[]).includes(ratio)
        ? ratio : DEFAULT_PANE_RATIO;
}
