// 热力图后续 5 项（二十三期）：设置页模拟账户子页拆包 / chart-core 全局浏览器懒加载 /
// 规则批量阈值与导入预览 / 日历覆盖 diff 与后端 dry_run / 审计文件校验与 chunk 清单 CI
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
    parseCalendarOverridePreview,
} from '../src/desk/calendar-override-preview';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const appTs = readFileSync('src/desk/app.ts', 'utf8');
const settingsPage = readFileSync('src/desk/settings-page.ts', 'utf8');
const simPanel = readFileSync('src/desk/settings-sim-panel.ts', 'utf8');
const pagesPanel = readFileSync('src/desk/settings-pages-panel.ts', 'utf8');
const simBundle = readFileSync('src/desk/settings-sim-bundle.ts', 'utf8');
const pagesBundle = readFileSync('src/desk/settings-pages-bundle.ts', 'utf8');
const pagesLoader = readFileSync('src/desk/settings-pages-loader.ts', 'utf8');
const shared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');
const globalBundle = readFileSync(
    'src/desk/chart-global-browser-bundle.ts', 'utf8');
const globalUi = readFileSync('src/desk/global-browser-ui.ts', 'utf8');
const calendarPreview = readFileSync(
    'src/desk/calendar-override-preview.ts', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const routeBudget = readFileSync('scripts/check-route-budget.mjs', 'utf8');
const chunkScript = readFileSync('scripts/check-chunk-manifest.mjs', 'utf8');
const pkg = readFileSync('package.json', 'utf8');
const ci = readFileSync('../.github/workflows/ci.yml', 'utf8');
const commandsExport = readFileSync(
    '../minibt/desk/commands_export.py', 'utf8');
const marketCalendar = readFileSync(
    '../minibt/desk/market_calendar.py', 'utf8');
const commandsQuote = readFileSync(
    '../minibt/desk/commands_quote.py', 'utf8');

describe('热力图后续 5 项（二十三期）', () => {
    it('设置页模拟账户子页独立 chunk（mini-chart 不再进 pages）', () => {
        expect(simPanel).toContain('export function renderSim');
        expect(simPanel).toContain('applyCash');
        expect(simPanel).toContain("from './mini-chart'");
        expect(pagesPanel).not.toContain('renderMiniChart');
        expect(pagesPanel).not.toContain('renderSim');
        expect(pagesPanel).toContain("from './app-language'");
        expect(simBundle).toContain('renderSim');
        expect(pagesBundle).toContain('renderAlerts, renderInfoSources');
        expect(pagesLoader).toContain('loadSettingsSimBundle');
        expect(pagesLoader).toContain('desk-settings-sim.js');
        expect(pagesLoader).toContain('DeskSettingsSimBundle');
        expect(settingsPage).toContain('loadSettingsSimBundle');
        expect(settingsPage).toContain("key === 'sim'");
        expect(rollup).toContain('settings-sim-bundle.ts');
        expect(postbuild).toContain("'desk-settings-sim.js'");
        expect(routeBudget).toContain("'desk-settings-sim.js': 25");
    });

    it('chart-core 全局画线浏览器 UI 懒加载（tool-registry / extra-tools 移出）', () => {
        expect(shared).not.toContain("from '../drawing/global-browser'");
        expect(shared).toContain("'chart-global-browser'");
        expect(shared).toContain('desk-chart-global-browser.js');
        expect(shared).toContain('DeskChartGlobalBrowser');
        expect(globalBundle).toContain('renderGlobalDrawingBrowser');
        expect(globalUi).toContain('export function renderGlobalDrawingBrowser');
        expect(globalUi).toContain('filterBrowserRows');
        expect(globalUi).toContain('batchPatchBrowserRows');
        expect(globalUi).toContain('drawing-browser-search');
        expect(rollup).toContain('chart-global-browser-bundle.ts');
        expect(rollup).toContain('DeskChartGlobalBrowser');
        expect(postbuild).toContain("'desk-chart-global-browser.js'");
        expect(routeBudget).toContain("'desk-chart-global-browser.js': 80");
    });

    it('规则管理：批量阈值 / 按 scope 勾选 / 导入冲突预览 / 侧栏 chip 打开菜单', () => {
        expect(quote).toContain('批量设置阈值…');
        expect(quote).toContain('desk-rule-batch-threshold');
        expect(quote).toContain('desk-rule-batch-scope');
        expect(quote).toContain('选中${label}');
        expect(quote).toContain('_showDeltaRuleImportPreview');
        expect(quote).toContain('_applyDeltaRulesImport');
        expect(quote).toContain('导入区间规则预览');
        expect(quote).toContain('新增：');
        expect(quote).toContain('覆盖：');
        expect(quote).toContain('openHeatmapRuleMenu');
        expect(sideRail).toContain('onOpenHeatmapRuleMenu');
        expect(sideRail).toContain('this.options.onOpenHeatmapRuleMenu');
        expect(shared).toContain(
            'onOpenHeatmapRuleMenu: this.options.onOpenHeatmapRuleMenu');
        expect(appTs).toContain('openHeatmapRuleMenu(');
    });

    it('日历覆盖：内置 diff 预览 / 半日市批量选择 / 后端 dry_run 预览', () => {
        expect(calendarPreview).toContain('newDays');
        expect(calendarPreview).toContain('keptBuiltin');
        expect(calendarPreview).toContain('defaultSection');
        expect(settingsPage).toContain('desk-calendar-section');
        expect(settingsPage).toContain('内置 diff');
        expect(settingsPage).toContain('preview.newDays.length');
        expect(settingsPage).toContain('preview.keptBuiltin.length');
        expect(marketCalendar).toContain('def preview_holiday_days');
        expect(marketCalendar).toContain("'new_count'");
        expect(marketCalendar).toContain("'kept_count'");
        expect(commandsQuote).toContain("payload.get('dry_run')");
        expect(commandsQuote).toContain('preview_holiday_days(');
        expect(commandsQuote).toContain("dry_run = bool(override_result.get('dry_run'))");
        expect(commandsQuote).toContain("prefix = '预览' if dry_run else '导入'");

        const preview = parseCalendarOverridePreview(JSON.stringify([
            '2026-10-01', '2032-04-01',
        ]), 'CN', 'half_days');
        expect(preview.section).toBe('half_days');
        expect(preview.newDays).toEqual(['2026-10-01', '2032-04-01']);
        expect(preview.keptBuiltin.length).toBe(0);
        const holiday = parseCalendarOverridePreview(JSON.stringify([
            '2026-10-01', '2032-04-01',
        ]), 'CN');
        expect(holiday.section).toBe('holidays');
        expect(holiday.conflicts).toEqual(['2026-10-01']);
        expect(holiday.newDays).toEqual(['2032-04-01']);
        expect(holiday.keptBuiltin.length).toBeGreaterThan(0);
    });

    it('审计导出文件校验 + 仅重命名策略 + chunk 清单 CI 校验', () => {
        expect(commandsExport).toContain("row['exists'] = exists");
        expect(commandsExport).toContain("row['size'] = size");
        expect(sideRail).toContain('exportFiles');
        expect(sideRail).toContain('setExportFiles');
        expect(sideRail).toContain('_formatExportSize');
        expect(sideRail).toContain('文件缺失');
        expect(sideRail).toContain('校验：文件存在');
        expect(sideRail).toContain('校验：尚未收到文件状态');
        expect(sideRail).toContain("'rename_only'");
        expect(sideRail).toContain('仅重命名已存在');
        expect(shared).toContain('this.sideRail?.setExportFiles?.(this.exports)');
        expect(appTs).toContain('.setExports?.(items)');
        expect(pkg).toContain('check:chunks');
        expect(ci).toContain('npm run check:chunks');
        expect(chunkScript).toContain('check-chunk-manifest');
        expect(chunkScript).toContain('postbuild.mjs');
        expect(chunkScript).toContain('missingPostbuild');
    });
});
