/** 设置页图表配置子页按需加载：desk-settings-panels.js ✓ */
import { loadPageBundle, prefetchPageBundle } from './lazy-page';

export interface SettingsPanelsBundle {
    renderChartConfig:
        typeof import('./settings-chart-panel').renderChartConfig;
    renderChartColors:
        typeof import('./settings-chart-panel').renderChartColors;
}

export function loadSettingsPanelsBundle(): Promise<SettingsPanelsBundle> {
    return loadPageBundle<SettingsPanelsBundle>(
        'settings-panels', 'desk-settings-panels.js',
        'DeskSettingsPanelsBundle');
}

/** 导航悬停预取（只下载到缓存，不执行脚本）✓ */
export function prefetchSettingsPanels(): void {
    prefetchPageBundle('desk-settings-panels.js');
}
