// 热力图后续 5 项（二十二期）：设置页子页拆包 + 报价热力图懒加载 /
// chart-core 懒加载器收敛 / 日历覆盖预览与恢复内置 / 规则批量删除与批量操作 /
// 审计列方案导入范围 + 路径展示 + CI 关键 chunk 校验
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import {
    parseCalendarOverridePreview,
} from '../src/desk/calendar-override-preview';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const settingsPage = readFileSync('src/desk/settings-page.ts', 'utf8');
const settingsShared = readFileSync('src/desk/settings-shared.ts', 'utf8');
const pagesPanel = readFileSync('src/desk/settings-pages-panel.ts', 'utf8');
const simPanel = readFileSync('src/desk/settings-sim-panel.ts', 'utf8');
const pagesBundle = readFileSync('src/desk/settings-pages-bundle.ts', 'utf8');
const pagesLoader = readFileSync('src/desk/settings-pages-loader.ts', 'utf8');
const calendarPreview = readFileSync(
    'src/desk/calendar-override-preview.ts', 'utf8');
const settingsDict = readFileSync('src/desk/i18n/settings-dict.ts', 'utf8');
const quoteHeatmapBundle = readFileSync(
    'src/desk/quote-heatmap-bundle.ts', 'utf8');
const quoteHeatmapLoader = readFileSync(
    'src/desk/quote-heatmap-loader.ts', 'utf8');
const widgetsApi = readFileSync('src/desk/chart-widgets-api.ts', 'utf8');
const vpApi = readFileSync('src/desk/chart-vp-api.ts', 'utf8');
const extrasApi = readFileSync('src/desk/chart-extras-api.ts', 'utf8');
const dialogsLazy = readFileSync('src/desk/chart-dialogs-lazy.ts', 'utf8');
const toolboxLazy = readFileSync('src/desk/chart-toolbox-lazy.ts', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const routeBudget = readFileSync('scripts/check-route-budget.mjs', 'utf8');
const marketCalendar = readFileSync(
    '../minibt/desk/market_calendar.py', 'utf8');
const commandsQuote = readFileSync(
    '../minibt/desk/commands_quote.py', 'utf8');

describe('热力图后续 5 项（二十二期）', () => {
    it('设置页中低频子页懒加载 + 报价页热力图 chunk', () => {
        expect(simPanel).toContain('export function renderSim');
        expect(simPanel).toContain('function applyCash');
        expect(simPanel).toContain('renderMiniChart');
        expect(pagesPanel).toContain('export function renderAlerts');
        expect(pagesPanel).toContain('export function renderInfoSources');
        expect(pagesPanel).toContain('function renderAlertRules');
        expect(pagesPanel).toContain('function renderEquityCurve');
        expect(pagesPanel).not.toContain('renderSim');
        expect(pagesPanel).not.toContain('private _render');
        expect(pagesBundle).toContain('renderAlerts, renderInfoSources }');
        expect(pagesLoader).toContain('DeskSettingsPagesBundle');
        expect(pagesLoader).toContain('desk-settings-pages.js');
        expect(pagesLoader).toContain('loadSettingsSimBundle');
        expect(pagesLoader).toContain('desk-settings-sim.js');
        expect(settingsPage).toContain('loadSettingsPagesBundle');
        expect(settingsPage).toContain('_pageRenderers');
        expect(settingsPage).toContain('_renderLazyPage');
        expect(settingsPage).toContain("settingsT('正在加载设置子页…')");
        expect(settingsPage).toContain("settingsT('设置子页模块加载失败，请重试')");
        expect(settingsPage).not.toContain('账户初始现金');
        expect(settingsShared).toContain('export const CASH_PRESETS');
        expect(settingsShared).toContain('export const FEE_MODES');
        expect(settingsShared).toContain('export const ICONS');
        expect(settingsDict).toContain("'正在加载设置子页…'");
        expect(settingsDict).toContain('Loading settings page…');
        expect(postbuild).toContain("'desk-settings-pages.js'");
        expect(routeBudget).toContain("'desk-settings-pages.js': 50");

        expect(quoteHeatmapBundle).toContain("export { Heatmap };");
        expect(quoteHeatmapLoader).toContain('desk-quote-heatmap.js');
        expect(quoteHeatmapLoader).toContain('DeskQuoteHeatmapBundle');
        expect(quoteHeatmapLoader).toContain('createLazyQuoteHeatmap');
        expect(quoteHeatmapLoader).toContain('new Proxy');
        expect(quoteHeatmapLoader).toContain('toPngDataUrl');
        expect(quote).toContain('createLazyQuoteHeatmap');
        expect(quote).toContain(
            "import type { Heatmap, HeatGroup } from '../panels/heatmap'");
        expect(quote).not.toContain('new Heatmap(');
        expect(rollup).toContain('quote-heatmap-bundle.ts');
        expect(rollup).toContain('DeskQuoteHeatmapBundle');
        expect(rollup).toContain('settings-pages-bundle.ts');
        expect(rollup).toContain('DeskSettingsPagesBundle');
        expect(postbuild).toContain("'desk-quote-heatmap.js'");
        expect(routeBudget).toContain("'desk-quote-heatmap.js': 20");
    });

    it('chart-core 懒加载器收敛到 lazy-page（不再各自复制脚本加载）', () => {
        for (const source of [widgetsApi, vpApi, extrasApi, dialogsLazy,
            toolboxLazy]) {
            expect(source).toContain('loadPageBundle');
            expect(source).toContain('prefetchPageBundle');
            expect(source).not.toContain('function assetVersion');
            expect(source).not.toContain('document.head.appendChild(script)');
        }
        expect(widgetsApi).toContain('pendingSets');
        expect(widgetsApi).toContain("prop === 'leftWidth'");
        expect(widgetsApi).toContain('queue.length = 0');
        expect(vpApi).toContain('lazyVp');
        expect(dialogsLazy).toContain('lazyDialogClass');
        expect(toolboxLazy).toContain('createHandlerToolBox');
        expect(routeBudget).toContain('const REQUIRED = new Set([');
        expect(routeBudget).toContain("'desk-quote-heatmap.js'");
        expect(routeBudget).toContain('MISS');
    });

    it('日历覆盖导入预览（冲突高亮）与恢复内置', () => {
        expect(marketCalendar).toContain('def import_holiday_days');
        expect(commandsQuote).toContain('calendar_override_clear');
        expect(commandsQuote).toContain("'ALL'");
        expect(settingsPage).toContain('parseCalendarOverridePreview');
        expect(settingsPage).toContain('_showCalendarOverridePreview');
        expect(settingsPage).toContain('desk-calendar-conflict');
        expect(settingsPage).toContain('desk-calendar-preview-chips');
        expect(settingsPage).toContain('恢复全部内置');
        expect(settingsPage).toContain("market: 'ALL'");
        expect(settingsPage).toContain("preview.reason === 'parse'");
        expect(settingsPage).toContain("preview.reason === 'empty'");
        expect(calendarPreview).toContain('MARKET_HOLIDAY_DATA');
        expect(calendarPreview).toContain('builtinDays');
        expect(calendarPreview).toContain('conflicts');
        expect(settingsDict).toContain("'恢复全部内置'");
        expect(settingsDict).toContain("'导入交易日历覆盖'");

        const preview = parseCalendarOverridePreview(JSON.stringify({
            holidays: { CN: ['2026-10-01', '2032-04-01', 'bad'] },
        }), 'CN');
        expect(preview.ok).toBe(false);
        expect(preview.reason).toBe('bad-date');
        expect(preview.section).toBe('holidays');
        expect(preview.days).toEqual(['2026-10-01', '2032-04-01']);
        expect(preview.bad).toEqual(['bad']);
        expect(preview.conflicts).toEqual(['2026-10-01']);
        expect(preview.years).toEqual([2026, 2032]);
        expect(preview.from).toBe('2026-10-01');
        expect(preview.to).toBe('2032-04-01');

        const clean = parseCalendarOverridePreview(JSON.stringify([
            '2032-04-02', '2032-04-01', '2032-04-01',
        ]), 'HK');
        expect(clean.ok).toBe(true);
        expect(clean.market).toBe('HK');
        expect(clean.days).toEqual(['2032-04-01', '2032-04-02']);
        expect(clean.conflicts).toEqual([]);
        expect(parseCalendarOverridePreview('{bad', 'CN').reason)
            .toBe('parse');
        expect(parseCalendarOverridePreview('[]', 'CN').reason)
            .toBe('empty');
        const half = parseCalendarOverridePreview(JSON.stringify({
            half_days: { US: ['2027-11-26'] },
        }), 'US');
        expect(half.section).toBe('half_days');
        expect(half.conflicts).toEqual(['2027-11-26']);
    });

    it('规则批量删除勾选 + 同规则批量预警 / 发给 PI + 命中数回写', () => {
        expect(quote).toContain('_showRuleBatchDeleteDialog');
        expect(quote).toContain('desk-rule-batch-check');
        expect(quote).toContain('批量删除规则（勾选');
        expect(quote).toContain('全选 / 取消全选');
        expect(quote).toContain('删除选中（');
        expect(quote).toContain('批量 ${symbols.length} 个：+5% 上破预警');
        expect(quote).toContain('批量 ${symbols.length} 个：-5% 下破预警');
        expect(quote).toContain('发给 PI 分析（');
        expect(quote).toContain('this._batchAddAlerts(symbols, 1.05');
        expect(quote).toContain('this._sendBatchToPi(symbols)');
        expect(quote).toContain('_syncRuleAuditCounts');
        expect(sideRail).toContain('setAlertLogOnly');
        expect(sideRail).toContain("this.activePanel === 'alerts'");
    });

    it('审计导出：列方案导入范围 / 历史路径展示 / 关键 chunk 校验', () => {
        expect(sideRail).toContain('auditSchemeImportScope');
        expect(sideRail).toContain('_auditSchemeImportScopeLabel');
        expect(sideRail).toContain('_setAuditSchemeImportScope');
        expect(sideRail).toContain('仅新增（跳过同名）');
        expect(sideRail).toContain('仅更新已存在');
        expect(sideRail).toContain('导入范围：');
        expect(sideRail).toContain('scheme_import_scope');
        expect(sideRail).toContain('auditSchemeImportScope === \'new\'');
        expect(sideRail).toContain(
            '路径：~/.minibt/exports/${');
        expect(sideRail).toContain('导出目录：~/.minibt/exports/');
        for (const chunk of [
            "'desk-settings.js'", "'desk-settings-panels.js'",
            "'desk-settings-pages.js'", "'desk-quote.js'",
            "'desk-quote-heatmap.js'", "'desk-chart-rail.js'",
        ]) {
            expect(routeBudget).toContain(chunk);
        }
    });
});
