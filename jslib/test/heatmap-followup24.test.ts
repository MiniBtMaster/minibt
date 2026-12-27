// 热力图后续 5 项（二十四期）：chart-core 瘦身（导出/分享拆包）/
// 设置页子页悬停预取 / 规则导入策略与批量删除撤销 / 审计导出自动刷新 /
// 日历新增日期预览 + dist 与提交产物一致性 CI
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
    parseCalendarOverridePreview,
} from '../src/desk/calendar-override-preview';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const shared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');
const settingsPage = readFileSync('src/desk/settings-page.ts', 'utf8');
const chartCommon = readFileSync('src/desk/chart-common.ts', 'utf8');
const chartPage = readFileSync('src/desk/chart-page.ts', 'utf8');
const localChartPage = readFileSync('src/desk/local-chart-page.ts', 'utf8');
const reportBundle = readFileSync('src/desk/chart-report-bundle.ts', 'utf8');
const reportLoader = readFileSync('src/desk/chart-report-loader.ts', 'utf8');
const panelsLoader = readFileSync(
    'src/desk/settings-panels-loader.ts', 'utf8');
const pagesLoader = readFileSync('src/desk/settings-pages-loader.ts', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const routeBudget = readFileSync('scripts/check-route-budget.mjs', 'utf8');
const chunkScript = readFileSync('scripts/check-chunk-manifest.mjs', 'utf8');

describe('热力图后续 5 项（二十四期）', () => {
    it('chart-core 瘦身：导出/分享报告独立 chunk，页面按需加载', () => {
        expect(chartCommon).not.toContain('DrawingsSync');
        expect(chartCommon).not.toContain('buildReplayTicket');
        expect(chartPage).toContain("from './drawings-sync'");
        expect(chartPage).toContain("from './replay-ticket'");
        expect(localChartPage).toContain("from './drawings-sync'");
        expect(localChartPage).toContain("from './replay-ticket'");
        expect(reportBundle).toContain('buildShareReportHtml');
        expect(reportBundle).toContain('buildChartExport');
        expect(reportLoader).toContain('DeskChartReport');
        expect(reportLoader).toContain('desk-chart-report.js');
        expect(reportLoader).toContain('chartReportBundleNow');
        expect(shared).toContain('chartReportBundleNow');
        expect(shared).toContain('loadChartReportBundle');
        expect(shared).not.toContain("from './chart-export'");
        expect(shared).not.toContain("from './share-report'");
        expect(rollup).toContain('chart-report-bundle.ts');
        expect(rollup).toContain('DeskChartReport');
        expect(postbuild).toContain("'desk-chart-report.js'");
        expect(routeBudget).toContain("'desk-chart-report.js'");
    });

    it('设置页子页：导航悬停 / 聚焦预取对应懒加载 chunk', () => {
        expect(panelsLoader).toContain('prefetchPageBundle');
        expect(panelsLoader).toContain('prefetchSettingsPanels');
        expect(panelsLoader).toContain('desk-settings-panels.js');
        expect(pagesLoader).toContain('prefetchPageBundle');
        expect(pagesLoader).toContain('prefetchSettingsPages');
        expect(pagesLoader).toContain('prefetchSettingsSim');
        expect(settingsPage).toContain('pointerenter');
        expect(settingsPage).toContain("addEventListener('focus'");
        expect(settingsPage).toContain('_prefetchFor');
        expect(settingsPage).toContain("key === 'chart-config'");
        expect(settingsPage).toContain("key === 'alerts'");
    });

    it('规则管理：导入策略（覆盖/跳过/重命名）与批量删除撤销', () => {
        expect(quote).toContain('lastRemovedDeltaRules');
        expect(quote).toContain('_undoLastRemovedDeltaRules');
        expect(quote).toContain('desk-rule-batch-undo');
        expect(quote).toContain('撤销上次删除');
        expect(quote).toContain('撤销最近一次批量删除');
        expect(quote).toContain("strategy: 'overwrite' | 'skip' | 'rename'");
        expect(quote).toContain('覆盖同名规则');
        expect(quote).toContain('跳过同名规则');
        expect(quote).toContain('重命名后导入');
        expect(quote).toContain('renamePrefix');
        expect(quote).toContain('renameSuffix');
        expect(quote).toContain("suffix || ' (导入)'");
        expect(quote).toContain('desk-rule-import-strategy');
        expect(quote).toContain('可撤销');
    });

    it('审计导出菜单打开时刷新 exports 文件状态', () => {
        expect(sideRail).toContain('onRefreshExports');
        expect(sideRail).toContain('_refreshExportFiles');
        expect(sideRail).toContain('lastExportRefreshAt');
        expect(sideRail).toContain('this._refreshExportFiles();');
        expect(shared).toContain(
            "onRefreshExports: () => this.options.onCommand?.('exports', {})");
    });

    it('日历覆盖预览新增日期列表 + dist / 提交产物一致性检查', () => {
        expect(settingsPage).toContain('preview.newDays.slice(0, 20)');
        const preview = parseCalendarOverridePreview(JSON.stringify([
            '2026-10-01', '2032-04-01',
        ]), 'CN');
        expect(preview.newDays).toEqual(['2032-04-01']);

        expect(chunkScript).toContain('DIST_DIR');
        expect(chunkScript).toContain('jslib/dist');
        expect(chunkScript).toContain('a.equals(b)');
        expect(chunkScript).toContain('outOfSync');
        expect(chunkScript).toContain('missingDist');
    });
});
