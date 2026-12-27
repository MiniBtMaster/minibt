/**
 * ChartPage 懒加载（P1-4 续）✓
 *
 * `chart-page.ts` 是首屏最大的一块（实时图表页），只有真正打开实时图表 /
 * 恢复工作区 / 讯息联动开图时才需要。加载完挂到全局 `DeskChartBundle`。
 */
import type {
    ChartPage as ChartPageImpl, ChartPageOptions,
} from './chart-page';
import { ensureChartEnDict } from './chart-en-loader';
import {
    cachedPageBundle, ensureChartCommonExtra, ensureLightweightCharts,
    ensureOrderedBundles, loadPageBundle,
} from './lazy-page';

interface ChartBundle {
    ChartPage: new (options: ChartPageOptions) => ChartPageImpl;
}

let chartCtor: ChartBundle['ChartPage'] | null = null;
let pending: Promise<ChartBundle['ChartPage']> | null = null;

export function chartConstructor(): ChartBundle['ChartPage'] | null {
    if (chartCtor) return chartCtor;
    const cached = cachedPageBundle<ChartBundle>('DeskChartBundle');
    if (cached) chartCtor = cached.ChartPage;
    return chartCtor;
}

function ensureChartCore(): Promise<void> {
    if (cachedPageBundle<Record<string, unknown>>('DeskChartCommon')) {
        return ensureLightweightCharts();
    }
    return ensureLightweightCharts()
        .then(() => loadPageBundle<Record<string, unknown>>(
            'chart-core', 'desk-chart-core.js', 'DeskChartCommon'))
        .then(() => undefined);
}

function ensureChartPageAssets(): Promise<void> {
    if (cachedPageBundle<Record<string, unknown>>('DeskChartCommon')) {
        return ensureChartCore()
            .then(() => ensureChartCommonExtra())
            .then(() => loadPageBundle<ChartBundle>(
                'chart', 'desk-chart.js', 'DeskChartBundle'))
            .then(() => undefined);
    }
    // ★ LWC / core / 低频公共 / 页面包并行下载、按序执行（不再串行等三次）✓
    return ensureOrderedBundles([
        { key: 'lightweight-charts', file: 'lightweight-charts.js',
          globalName: 'LightweightCharts' },
        { key: 'chart-core', file: 'desk-chart-core.js',
          globalName: 'DeskChartCommon' },
        { key: 'chart-common-extra', file: 'desk-chart-common-extra.js',
          globalName: 'DeskChartCommonExtra' },
        { key: 'chart', file: 'desk-chart.js',
          globalName: 'DeskChartBundle' },
    ]);
}

export function ensureChartPage(): Promise<ChartBundle['ChartPage']> {
    const ready = chartConstructor();
    if (ready) return Promise.resolve(ready);
    if (!pending) {
        // ★ 英文界面：先拉图表英文词典（中文界面零开销，立即 resolve ✓）
        pending = ensureChartEnDict()
            .then(() => ensureChartPageAssets())
            .then(() => {
                const bundle = cachedPageBundle<ChartBundle>(
                    'DeskChartBundle');
                if (!bundle) {
                    throw new Error(
                        'desk-chart.js 加载了但没有挂上 DeskChartBundle');
                }
                chartCtor = bundle.ChartPage;
                return chartCtor;
            })
            .catch((error) => {
                pending = null;
                throw error;
            });
    }
    return pending;
}
