// 热力图后续 5 项（十九期）：报价页懒加载 / 2027 日历与配置入口 /
// 规则上下文联动 / 冲突预设键盘与逐条动作 / 审计列方案导入导出与历史设置
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const app = readFileSync('src/desk/app.ts', 'utf8');
const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const settingsPage = readFileSync('src/desk/settings-page.ts', 'utf8');
const notifyDnd = readFileSync('src/desk/notify-dnd.ts', 'utf8');
const heatmap = readFileSync('src/panels/heatmap.ts', 'utf8');
const menu = readFileSync('src/desk/menu.ts', 'utf8');
const css = readFileSync('src/desk/desk.css', 'utf8');
const quoteBundle = readFileSync('src/desk/quote-page-bundle.ts', 'utf8');
const quoteLoader = readFileSync('src/desk/quote-page-loader.ts', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const pkg = readFileSync('package.json', 'utf8');
const checkScript = readFileSync(
    'scripts/check-market-holidays.mjs', 'utf8');
const ci = readFileSync('../.github/workflows/ci.yml', 'utf8');
const holidaysJson = JSON.parse(
    readFileSync('../minibt/desk/market_holidays.json', 'utf8'));
const marketCalendar = readFileSync(
    '../minibt/desk/market_calendar.py', 'utf8');
const commandsQuote = readFileSync(
    '../minibt/desk/commands_quote.py', 'utf8');

describe('热力图后续 5 项（十九期）', () => {
    it('QuotePage 整页拆为 desk-quote.js，首次打开报价页才加载', () => {
        expect(quoteBundle).toContain('QuotePage');
        expect(quoteLoader).toContain('desk-quote.js');
        expect(quoteLoader).toContain('DeskQuoteBundle');
        expect(rollup).toContain('quote-page-bundle.ts');
        expect(rollup).toContain('desk-quote.js');
        expect(postbuild).toContain("'desk-quote.js'");
        expect(postbuild).toContain("'desk-quote.js': 320");
        expect(app).toContain('loadQuotePageBundle');
        expect(app).not.toContain("import { QuotePage } from './quote-page'");
        expect(app).toContain('withQuotePage');
        expect(app).toContain('quoteOpenPromise');
        expect(app).toContain('pendingQuoteActions');
        expect(app).toContain('!this.quoteRequested || !this.quotePage');
        expect(app).toContain('this.quotePage?.setView(\'heatmap\')');
    });

    it('2027 年节假日 / 半日市 + 设置页检查刷新 + 下发前端 + CI 漂移检查', () => {
        for (const market of ['CN', 'HK', 'US']) {
            expect(holidaysJson.holidays[market]
                .some((item: string) => item.startsWith('2027-'))).toBe(true);
        }
        expect(holidaysJson.half_days.HK).toContain('2027-12-31');
        expect(holidaysJson.half_days.US).toContain('2027-11-26');
        expect(marketCalendar).toContain('def status() -> dict[str, Any]:');
        expect(marketCalendar).toContain('def reload() -> None:');
        expect(marketCalendar).toContain('def snapshot() -> dict[str, Any]:');
        expect(commandsQuote).toContain('def _push_market_calendar');
        expect(commandsQuote).toContain('calendar_refresh');
        expect(commandsQuote).toContain('calendar_check');
        expect(notifyDnd).toContain('setMarketHolidayData');
        expect(notifyDnd).toContain('runtimeHolidayData');
        expect(notifyDnd).toContain("holidayList(market, 'holidays')");
        expect(app).toContain("case 'market_calendar'");
        expect(app).toContain('setMarketHolidayData');
        expect(app).toContain('setCalendarStatus');
        expect(settingsPage).toContain('交易日历 / 节假日');
        expect(settingsPage).toContain('检查配置');
        expect(settingsPage).toContain('在线刷新');
        expect(settingsPage).toContain("action: 'calendar_check'");
        expect(settingsPage).toContain("action: 'calendar_refresh'");
        expect(settingsPage).toContain('setCalendarStatus');
        expect(checkScript).toContain('check-market-holidays');
        expect(checkScript).toContain('sync:holidays');
        expect(pkg).toContain('"check:holidays"');
        expect(pkg).toContain('"sync:holidays"');
        expect(ci).toContain('npm run check:holidays');
    });

    it('规则上下文联动：热力图 tooltip / 侧栏审计 / 状态栏 / 命令面板引导', () => {
        expect(quote).toContain('_heatmapRuleDisplayName');
        expect(quote).toContain('_heatmapRuleMetaCount');
        expect(quote).toContain('name: ruleName, count: ruleCount');
        expect(quote).toContain('点击打开规则面板');
        expect(quote).toContain('当前规则：${summary.name}');
        expect(heatmap).toContain('命中 ${count} 个');
        expect(heatmap).toContain('rule.name');
        expect(sideRail).toContain('scopeLabels');
        expect(sideRail).toContain('命中 ${ruleCount}');
        expect(sideRail).toContain('Shift+点击 只看');
        expect(app).toContain('_guideHeatmapRuleSelection');
        expect(app).toContain('先选标的');
        expect(app).toContain('热力图：只看规则（先选标的）');
        expect(commandsQuote).toContain("'name': source_key or '市场默认'");
    });

    it('冲突预设：键盘排序 / aria / 逐条动作 / 来源记忆查看清除', () => {
        expect(quote).toContain('row.tabIndex = 0');
        expect(quote).toContain("row.setAttribute('role', 'listitem')");
        expect(quote).toContain('ArrowUp');
        expect(quote).toContain('ArrowDown');
        expect(quote).toContain("event.key === 'Delete'");
        expect(quote).toContain('desk-conflict-preset-move');
        expect(quote).toContain('上移预设 ${preset.name}');
        expect(quote).toContain('_conflictSourceMemoryItems');
        expect(quote).toContain('已记住来源');
        expect(quote).toContain('清除全部来源记忆');
        expect(quote).toContain('逐条动作（点开可单独修改）');
        expect(quote).toContain('overrides: ConflictPresetAction[] = []');
        expect(quote).toContain('actions?: ConflictPresetAction[]');
        expect(quote).toContain('incoming, actions);');
        expect(css).toContain('.desk-conflict-preset-move');
    });

    it('审计导出：列方案导入 / 导出 / 重命名 + 关键词强调 + 历史设置', () => {
        expect(sideRail).toContain('_exportAuditColumnSchemes');
        expect(sideRail).toContain('_pickAuditSchemesFile');
        expect(sideRail).toContain('_importAuditColumnSchemesText');
        expect(sideRail).toContain('导入列方案 JSON…');
        expect(sideRail).toContain('导出列方案 JSON');
        expect(sideRail).toContain('minibt.audit.column_schemes');
        expect(sideRail).toContain('renameFrom');
        expect(sideRail).toContain('重命名列方案');
        expect(sideRail).toContain('trailingAction');
        expect(sideRail).toContain('_auditPreviewTokens(');
        expect(sideRail).toContain('_setAuditHistoryLimit');
        expect(sideRail).toContain('_clearAuditExportHistory');
        expect(sideRail).toContain('保留最近导出条数');
        expect(sideRail).toContain('清空导出历史');
        expect(sideRail).toContain('history_limit');
        expect(menu).toContain('highlightMenuLabel');
        expect(menu).toContain('desk-menu-hit');
        expect(css).toContain('.desk-menu-hit');
    });
});
