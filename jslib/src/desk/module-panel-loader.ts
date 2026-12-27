/** 模块面板（模块 SDK 声明式面板）按需加载：desk-module-panel.js ✓ */
import { loadPageBundle } from './lazy-page';

export interface ModulePanelBundle {
    ModulePanelPage: typeof import('./module-panel').ModulePanelPage;
    buildModulePanelBody:
        typeof import('./module-panel').buildModulePanelBody;
}

export function loadModulePanelBundle(): Promise<ModulePanelBundle> {
    return loadPageBundle<ModulePanelBundle>(
        'module-panel', 'desk-module-panel.js', 'DeskModulePanelBundle');
}
