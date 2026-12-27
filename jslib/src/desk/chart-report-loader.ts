/** 图表导出 / 分享报告按需加载（desk-chart-report.js）✓ */
import { loadPageBundle } from './lazy-page';

export type ChartReportBundle =
    typeof import('./chart-report-bundle');

export function loadChartReportBundle(): Promise<ChartReportBundle> {
    return loadPageBundle<ChartReportBundle>(
        'chart-report', 'desk-chart-report.js', 'DeskChartReport');
}

/** 同步取已加载的报表模块（未加载返回 null）✓ */
export function chartReportBundleNow(): ChartReportBundle | null {
    if (typeof window === 'undefined') return null;
    const raw = (window as unknown as Record<string, unknown>)
        .DeskChartReport;
    return raw ? raw as ChartReportBundle : null;
}
