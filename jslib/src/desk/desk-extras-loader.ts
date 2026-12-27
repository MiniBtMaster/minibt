/** 低频辅助模块按需加载：desk-extras.js ✓ */
import { loadPageBundle } from './lazy-page';

export interface DeskExtrasBundle {
    openIndicatorMenu:
        typeof import('./indicator-menu').openIndicatorMenu;
    showPersonalManager:
        typeof import('./indicator-menu').showPersonalManager;
    StrategyManager:
        typeof import('./chart-extras-api').StrategyManager;
    buildChartAiPrompt:
        typeof import('./chart-ai').buildChartAiPrompt;
    piTaskNotice: typeof import('./pi-notice').piTaskNotice;
}

export function loadDeskExtrasBundle(): Promise<DeskExtrasBundle> {
    return loadPageBundle<DeskExtrasBundle>(
        'desk-extras', 'desk-extras.js', 'DeskExtrasBundle');
}
