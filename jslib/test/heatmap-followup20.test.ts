// 热力图后续 5 项（二十期）：新 chunk 预算与启动耗时 / 日历覆盖持久化 /
// 规则面板可编辑与命中列表 / 冲突预设预览撤销与摘要 / 审计导入策略与路径操作
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const app = readFileSync('src/desk/app.ts', 'utf8');
const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const shared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');
const settingsPage = readFileSync('src/desk/settings-page.ts', 'utf8');
const clientPerf = readFileSync('src/desk/client-perf.ts', 'utf8');
const menu = readFileSync('src/desk/menu.ts', 'utf8');
const heatmap = readFileSync('src/panels/heatmap.ts', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const routeBudget = readFileSync('scripts/check-route-budget.mjs', 'utf8');
const marketCalendar = readFileSync(
    '../minibt/desk/market_calendar.py', 'utf8');
const commandsQuote = readFileSync(
    '../minibt/desk/commands_quote.py', 'utf8');
const commandsExport = readFileSync(
    '../minibt/desk/commands_export.py', 'utf8');

describe('热力图后续 5 项（二十期）', () => {
    it('新增 chunk 体积预算 + 启动耗时阶段指标', () => {
        expect(postbuild).toContain("'desk-settings.js': 320");
        expect(postbuild).toContain("'desk-quote.js': 320");
        for (const name of [
            "'desk-quote.js': 85", "'desk-settings.js': 105",
            "'desk-extras.js': 12", "'desk-onboarding.js': 8",
            "'desk-symbol-preview.js': 8", "'desk-module-panel.js': 10",
        ]) {
            expect(routeBudget).toContain(name);
        }
        expect(clientPerf).toContain('recordClientPhase');
        expect(clientPerf).toContain('phases:');
        expect(clientPerf).toContain('state.phases = {}');
        expect(app).toContain('recordClientPhase');
        expect(app).toContain("'quote_first_open'");
        expect(app).toContain("'boot_to_quote_ready'");
    });

    it('在线刷新日历持久化 + 设置页年度覆盖 / 缺失年份高亮', () => {
        expect(marketCalendar).toContain('def _override_path');
        expect(marketCalendar).toContain('MINIBT_MARKET_CALENDAR_OVERRIDE');
        expect(marketCalendar).toContain('def import_trade_calendar');
        expect(marketCalendar).toContain('def override_info');
        expect(marketCalendar).toContain('def clear_override');
        expect(marketCalendar).toContain("_dates('holidays', market) | _override_dates");
        expect(commandsQuote).toContain('import_trade_calendar(dates)');
        expect(commandsQuote).toContain("'persisted': persisted");
        expect(commandsQuote).toContain("'override': snapshot.get('override')");
        expect(settingsPage).toContain('desk-calendar-cover');
        expect(settingsPage).toContain('缺 2027+');
        expect(settingsPage).toContain('override.updated');
        expect(settingsPage).toContain('本地覆盖：');
        expect(settingsPage).toContain("['CN', 'A股']");
    });

    it('规则面板可调整阈值 / 新建规则，tooltip 命中数可点开同规则列表', () => {
        expect(quote).toContain('调整规则阈值 / 新建规则');
        expect(quote).toContain('同规则标的列表（命中');
        expect(quote).toContain('_showRuleSymbolsMenu');
        expect(quote).toContain('onRuleListClick');
        expect(quote).toContain('打开该标的图表');
        expect(heatmap).toContain('onRuleListClick');
        expect(heatmap).toContain('rule-hit-link');
        expect(heatmap).toContain('this._onRuleListClick');
        expect(commandsQuote).toContain('def _heatmap_rule_hit_counts');
        expect(commandsQuote).toContain("item['count'] = int(hit_counts.get(");
    });

    it('冲突预设：预览撤销 / 变更摘要 / Home-End / 清除当前来源记忆', () => {
        expect(quote).toContain("event.key === 'Home'");
        expect(quote).toContain("event.key === 'End'");
        expect(quote).toContain('撤销逐条动作修改');
        expect(quote).toContain('变更摘要：新增 ${buckets.add.length}');
        expect(quote).toContain('确认导入（变更 ${changeCount} 项');
        expect(quote).toContain('清除当前来源记忆（${sourceKey}）');
    });

    it('审计导出：列方案导入策略 / 历史文件夹与复制路径 / 多关键词排除', () => {
        expect(sideRail).toContain('auditSchemeImportMode');
        expect(sideRail).toContain('_setAuditSchemeImportMode');
        expect(sideRail).toContain('列方案导入策略');
        expect(sideRail).toContain('_reopenAuditExportFolder');
        expect(sideRail).toContain('_copyAuditExportPath');
        expect(sideRail).toContain('重新打开导出文件夹');
        expect(sideRail).toContain('复制路径');
        expect(sideRail).toContain('filename: fileName');
        expect(sideRail).toContain('_auditPreviewTokens');
        expect(sideRail).toContain('exclude.some');
        expect(sideRail).toContain('-词 表示排除');
        expect(menu).toContain('string | string[]');
        expect(menu).toContain('const ranges: Array<{ start: number; end: number; cls: string }> = []');
        expect(shared).toContain('onOpenExportFile');
        expect(shared).toContain('copy: opts?.copy === true');
        expect(commandsExport).toContain("copy = bool(payload.get('copy'))");
        expect(commandsExport).toContain('_on_clipboard_set');
        expect(commandsExport).toContain('os.path.basename(candidate)');
    });
});
