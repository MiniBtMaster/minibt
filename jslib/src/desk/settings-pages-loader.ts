/** 设置页中低频子页按需加载：desk-settings-pages.js / desk-settings-sim.js ✓ */
import { loadPageBundle, prefetchPageBundle } from './lazy-page';

export interface SettingsPagesBundle {
    renderAlerts: typeof import('./settings-pages-panel').renderAlerts;
    renderInfoSources:
        typeof import('./settings-pages-panel').renderInfoSources;
}

export interface SettingsSimBundle {
    renderSim: typeof import('./settings-sim-panel').renderSim;
}

export function loadSettingsPagesBundle(): Promise<SettingsPagesBundle> {
    return loadPageBundle<SettingsPagesBundle>(
        'settings-pages', 'desk-settings-pages.js',
        'DeskSettingsPagesBundle');
}

export function loadSettingsSimBundle(): Promise<SettingsSimBundle> {
    return loadPageBundle<SettingsSimBundle>(
        'settings-sim', 'desk-settings-sim.js',
        'DeskSettingsSimBundle');
}

/** 导航悬停预取（只下载到缓存，不执行脚本）✓ */
export function prefetchSettingsPages(): void {
    prefetchPageBundle('desk-settings-pages.js');
}

export function prefetchSettingsSim(): void {
    prefetchPageBundle('desk-settings-sim.js');
}
