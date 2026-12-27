// 热力图后续 5 项（二十一期）：图表侧栏懒加载降 core 体积 / 设置页子页懒加载 /
// 日历覆盖管理界面 / 规则编辑闭环 / 审计导出深化 + CI route-budget
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const chartPage = readFileSync('src/desk/chart-page.ts', 'utf8');
const localChartPage = readFileSync('src/desk/local-chart-page.ts', 'utf8');
const chartPageShared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');
const chartCommon = readFileSync('src/desk/chart-common.ts', 'utf8');
const railBundle = readFileSync('src/desk/chart-rail-bundle.ts', 'utf8');
const railLoader = readFileSync('src/desk/chart-rail-loader.ts', 'utf8');
const watchSymbols = readFileSync(
    'src/desk/chart-watch-symbols.ts', 'utf8');
const settingsPage = readFileSync('src/desk/settings-page.ts', 'utf8');
const settingsPanel = readFileSync(
    'src/desk/settings-chart-panel.ts', 'utf8');
const settingsShared = readFileSync('src/desk/settings-shared.ts', 'utf8');
const panelsLoader = readFileSync(
    'src/desk/settings-panels-loader.ts', 'utf8');
const panelsBundle = readFileSync(
    'src/desk/settings-panels-bundle.ts', 'utf8');
const settingsDict = readFileSync(
    'src/desk/i18n/settings-dict.ts', 'utf8');
const menu = readFileSync('src/desk/menu.ts', 'utf8');
const css = readFileSync('src/desk/desk.css', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const routeBudget = readFileSync('scripts/check-route-budget.mjs', 'utf8');
const ci = readFileSync('../.github/workflows/ci.yml', 'utf8');
const marketCalendar = readFileSync(
    '../minibt/desk/market_calendar.py', 'utf8');
const commandsQuote = readFileSync(
    '../minibt/desk/commands_quote.py', 'utf8');

describe('热力图后续 5 项（二十一期）', () => {
    it('图表侧栏懒加载：desk-chart-rail chunk + 代理 + 公共导出', () => {
        expect(watchSymbols).toContain('export function collectWatchSymbols');
        expect(sideRail).toContain(
            "import { collectWatchSymbols } from './chart-watch-symbols'");
        expect(sideRail).toContain('export { collectWatchSymbols };');
        expect(railBundle).toContain('export { ChartRightRail };');
        expect(railLoader).toContain('desk-chart-rail.js');
        expect(railLoader).toContain('DeskChartRailBundle');
        expect(railLoader).toContain('createLazyChartRightRail');
        expect(railLoader).toContain('new Proxy');
        expect(railLoader).toContain('pendingSets');
        expect(railLoader).toContain('placeholder');
        expect(chartPageShared).toContain(
            "from './chart-rail-loader'");
        expect(chartPageShared).toContain(
            "from './chart-watch-symbols'");
        expect(chartPageShared).toContain('createLazyChartRightRail({');
        // chart-common 必须导出侧栏运行时需要的 watch-store / menu 名字
        for (const name of [
            'addManyToGroup', 'allGroups', 'removeManyFromGroup',
            'renameGroup', 'reorderGroup', 'reorderLocalFavorites',
            'watchSourceOf', 'WATCH_EVENT', 'menuOpen', 'showMenuBelow',
        ]) {
            expect(chartCommon).toContain(name);
        }
        expect(rollup).toContain("'src/desk/watch-store.ts', 'src/desk/menu.ts'");
        expect(rollup).toContain('chart-rail-bundle.ts');
        expect(rollup).toContain('DeskChartRailBundle');
        expect(rollup).toContain("'desk-chart-common': 'DeskChartCommon'");
        expect(postbuild).toContain("'desk-chart-rail.js'");
        expect(routeBudget).toContain("'desk-chart-rail.js': 80");
    });

    it('设置页图表配置子页懒加载 + 共享常量 + 英文词典', () => {
        expect(panelsBundle).toContain(
            "import { renderChartConfig, renderChartColors } from './settings-chart-panel'");
        expect(panelsLoader).toContain('DeskSettingsPanelsBundle');
        expect(panelsLoader).toContain('desk-settings-panels.js');
        expect(settingsPanel).toContain('export function renderChartConfig');
        expect(settingsPanel).toContain('export function renderChartColors');
        expect(settingsPanel).not.toContain('this.');
        expect(settingsShared).toContain('export function drawingDefaultsOf');
        expect(settingsShared).toContain('export const TOOL_DEFAULT_LABELS');
        expect(settingsShared).toContain('export function toolDefaultLabel');
        expect(settingsShared).toContain('export const LENGTHS');
        expect(settingsShared).toContain('export const HISTORIES');
        expect(settingsPage).toContain('loadSettingsPanelsBundle');
        expect(settingsPage).toContain('_chartRenderers');
        expect(settingsPage).toContain('_renderChartPanelLoading');
        expect(settingsPage).toContain("settingsT('正在加载图表配置…')");
        expect(settingsPage).toContain(
            "settingsT('图表配置模块加载失败，请重试')");
        expect(settingsPage).toContain("from './settings-shared'");
        expect(settingsDict).toContain("'正在加载图表配置…'");
        expect(settingsDict).toContain('Failed to load the chart settings module');
        expect(rollup).toContain('settings-panels-bundle.ts');
        expect(rollup).toContain('DeskSettingsPanelsBundle');
        expect(postbuild).toContain("'desk-settings-panels.js'");
        expect(routeBudget).toContain("'desk-settings-panels.js'");
    });

    it('日历覆盖管理：后端 action 路由 + 前端导入 / 清除 / 优先级', () => {
        expect(marketCalendar).toContain('def import_holiday_days');
        expect(marketCalendar).toContain("reason': 'bad-date'");
        expect(commandsQuote).toContain('calendar_override_clear');
        expect(commandsQuote).toContain('calendar_override_import');
        expect(commandsQuote).toContain('calendar_override_view');
        expect(commandsQuote).toContain("'override_result': override_result");
        expect(commandsQuote).toContain('skip_persist');
        expect(settingsPage).toContain('calendar_override_clear');
        expect(settingsPage).toContain('calendar_override_import');
        expect(settingsPage).toContain('calendar_override_view');
        expect(settingsPage).toContain('_importCalendarOverrideText');
        expect(settingsPage).toContain('desk-calendar-market');
        expect(settingsPage).toContain('desk-calendar-import');
        expect(settingsPage).toContain('清除所选市场覆盖');
        expect(settingsPage).toContain('导入覆盖 JSON…');
        expect(settingsPage).toContain('优先级：内置 market_holidays.json → 本地覆盖');
        expect(settingsPage).toContain('desk-calendar-override');
        expect(settingsDict).toContain("'清除所选市场覆盖'");
    });

    it('规则编辑闭环：自定义阈值 / 清空规则 / 同规则批量加入 / 命中数回写审计', () => {
        expect(quote).toContain('_promptCustomThreshold');
        expect(quote).toContain('_parseRuleThresholdInput');
        expect(quote).toContain('自定义阈值…');
        expect(quote).toContain('_clearAllDeltaRules');
        expect(quote).toContain('清空分组 / 行业规则（');
        expect(quote).toContain('全部加入自选（');
        expect(quote).toContain('加入自选分组…');
        expect(quote).toContain('this.options.onBatchFavorite?.(symbols)');
        expect(quote).toContain('this.options.onBatchAddGroup?.(');
        expect(quote).toContain('_syncRuleAuditCounts');
        expect(quote).toContain("String(item.kind || '') !== 'rule_edit'");
        expect(quote).toContain('onAlertLogUpdate');
        expect(app).toContain('onAlertLogUpdate');
        expect(app).toContain('this.alertLogCache = log');
        expect(chartPage).toContain('setAlertLog(log:');
        expect(localChartPage).toContain('setAlertLog(log:');
        expect(sideRail).toContain('setAlertLogOnly(log:');
        expect(sideRail).toContain('if (this.activePanel === \'alerts\') this._renderPanel();');
    });

    it('审计导出深化：列方案预览 / 文件名模板 / 排除词样式 / CI 预算', () => {
        expect(sideRail).toContain('_showAuditSchemeImportPreview');
        expect(sideRail).toContain('_planAuditSchemeImport');
        expect(sideRail).toContain('_commitAuditSchemeImport');
        expect(sideRail).toContain('列方案导入预览');
        expect(sideRail).toContain('确认导入');
        expect(sideRail).toContain('auditPendingSchemeImport');
        expect(sideRail).toContain('_auditFileName');
        expect(sideRail).toContain('_promptAuditExportTemplate');
        expect(sideRail).toContain('auditExportTemplate');
        expect(sideRail).toContain('file_template');
        expect(sideRail).toContain('desk-audit-{date}-{kind}.{ext}');
        expect(sideRail).toContain('导出目录：~/.minibt/exports/');
        expect(sideRail).toContain('excludeHighlight: tokens.exclude');
        expect(menu).toContain('excludeHighlight?: string | string[]');
        expect(menu).toContain('desk-menu-hit-exclude');
        expect(css).toContain('.desk-menu-hit-exclude');
        expect(ci).toContain('npm run route-budget');
        expect(ci).toContain('working-directory: jslib');
    });
});
