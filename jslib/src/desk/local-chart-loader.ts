/**
 * LocalChartPage 懒加载（P1-4）✓
 *
 * `local-chart-page.ts` 和实时图表页几乎一样大，但只有打开本地图表 /
 * 指标和策略卡片时才需要。包加载完挂到全局 `DeskLocalChartBundle`，
 * 之后同步构造；未加载时由 `app.ts` 排队，加载完再执行打开动作。
 */
import type {
    ChartPageOptions, LocalChartPage as LocalChartPageImpl,
} from './local-chart-page';
import { ensureChartEnDict } from './chart-en-loader';
import {
    cachedPageBundle, ensureChartCommonExtra, ensureLightweightCharts,
    ensureOrderedBundles, loadPageBundle,
} from './lazy-page';

interface LocalChartBundle {
    LocalChartPage: new (options: ChartPageOptions) => LocalChartPageImpl;
}

let chartCtor: LocalChartBundle['LocalChartPage'] | null = null;
let pending: Promise<LocalChartBundle['LocalChartPage']> | null = null;

export function localChartConstructor():
        LocalChartBundle['LocalChartPage'] | null {
    if (chartCtor) return chartCtor;
    const cached = cachedPageBundle<LocalChartBundle>('DeskLocalChartBundle');
    if (cached) chartCtor = cached.LocalChartPage;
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

function ensureLocalChartAssets(): Promise<void> {
    if (cachedPageBundle<Record<string, unknown>>('DeskChartCommon')) {
        return ensureChartCore()
            .then(() => ensureChartCommonExtra())
            .then(() => loadPageBundle<LocalChartBundle>(
                'local-chart', 'desk-local-chart.js',
                'DeskLocalChartBundle'))
            .then(() => undefined);
    }
    // ★ LWC / core / 低频公共 / 本地图表页并行下载、按序执行 ✓
    return ensureOrderedBundles([
        { key: 'lightweight-charts', file: 'lightweight-charts.js',
          globalName: 'LightweightCharts' },
        { key: 'chart-core', file: 'desk-chart-core.js',
          globalName: 'DeskChartCommon' },
        { key: 'chart-common-extra', file: 'desk-chart-common-extra.js',
          globalName: 'DeskChartCommonExtra' },
        { key: 'local-chart', file: 'desk-local-chart.js',
          globalName: 'DeskLocalChartBundle' },
    ]);
}

export function ensureLocalChartPage():
        Promise<LocalChartBundle['LocalChartPage']> {
    const ready = localChartConstructor();
    if (ready) return Promise.resolve(ready);
    if (!pending) {
        // ★ 英文界面：先拉图表英文词典（中文界面零开销，立即 resolve ✓）
        pending = ensureChartEnDict()
            .then(() => ensureLocalChartAssets())
            .then(() => {
                const bundle = cachedPageBundle<LocalChartBundle>(
                    'DeskLocalChartBundle');
                if (!bundle) {
                    throw new Error(
                        'desk-local-chart.js 加载了但没有挂上 DeskLocalChartBundle');
                }
                chartCtor = bundle.LocalChartPage;
                return chartCtor;
            })
            .catch((error) => {
                pending = null;
                throw error;
            });
    }
    return pending;
}
