/**
 * 图表共用层英文词典按需加载（`desk-chart-en.js`）✓
 *
 * 中文界面直接 resolve（零请求）；英文界面在打开图表前由 chart-loader /
 * local-chart-loader await，避免图表 UI / Canvas 文案先出中文 ✓
 */
import { getAppLanguage } from './app-language';
import { cachedPageBundle, loadPageBundle } from './lazy-page';

export interface ChartEnBundle {
    CHART_EN: Record<string, string>;
}

const GLOBAL_NAME = 'DeskChartEn';
const FILE = 'desk-chart-en.js';

/** 英文词典 chunk：仅英文界面下载；已加载 / 中文界面立即 resolve ✓ */
export function ensureChartEnDict(): Promise<void> {
    if (getAppLanguage() !== 'en') return Promise.resolve();
    if (cachedPageBundle<ChartEnBundle>(GLOBAL_NAME)) return Promise.resolve();
    return loadPageBundle<ChartEnBundle>('chart-en', FILE, GLOBAL_NAME)
        .then(() => undefined)
        .catch((error) => {
            console.warn('[desk] 图表英文词典加载失败', error);
        });
}
