// 热力图后续 5 项（十八期）：拆包 / 节假日共享配置 / 规则可视化 /
// 冲突预设拖拽与来源记忆 / 审计导出方案与历史
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const app = readFileSync('src/desk/app.ts', 'utf8');
const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const menuSource = readFileSync('src/desk/menu.ts', 'utf8');
const notifyDnd = readFileSync('src/desk/notify-dnd.ts', 'utf8');
const holidaysTs = readFileSync('src/desk/market-holidays-data.ts', 'utf8');
const holidaysJson = JSON.parse(
    readFileSync('../minibt/desk/market_holidays.json', 'utf8'));
const marketCalendar = readFileSync(
    '../minibt/desk/market_calendar.py', 'utf8');
const notifyPy = readFileSync('../minibt/desk/notify.py', 'utf8');
const quoteHeatmapPy = readFileSync(
    '../minibt/desk/quote_heatmap.py', 'utf8');
const appPy = [
    readFileSync('../minibt/desk/app.py', 'utf8'),
    readFileSync('../minibt/desk/commands_ops.py', 'utf8'),
].join('\n');
const extrasBundle = readFileSync('src/desk/desk-extras-bundle.ts', 'utf8');
const extrasLoader = readFileSync('src/desk/desk-extras-loader.ts', 'utf8');
const onboardingLoader = readFileSync(
    'src/desk/onboarding-loader.ts', 'utf8');
const previewLoader = readFileSync(
    'src/desk/symbol-preview-loader.ts', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const syncScript = readFileSync(
    'scripts/sync-market-holidays.mjs', 'utf8');

describe('热力图后续 5 项（十八期）', () => {
    it('低频辅助拆为 desk-extras.js 懒加载 chunk，缩小 desk.js', () => {
        expect(extrasBundle).toContain('openIndicatorMenu');
        expect(extrasBundle).toContain('showPersonalManager');
        expect(extrasBundle).toContain('StrategyManager');
        expect(extrasBundle).toContain('buildChartAiPrompt');
        expect(extrasBundle).toContain('piTaskNotice');
        expect(extrasLoader).toContain('desk-extras.js');
        expect(extrasLoader).toContain('DeskExtrasBundle');
        expect(extrasLoader).toContain('loadDeskExtrasBundle');
        expect(rollup).toContain('desk-extras-bundle.ts');
        expect(rollup).toContain('desk-extras.js');
        expect(rollup).toContain('DeskExtrasBundle');
        expect(postbuild).toContain("'desk-extras.js'");
        expect(postbuild).toContain("'desk-extras.js': 60");
        expect(app).toContain('loadDeskExtrasBundle');
        expect(app).not.toContain("import { openIndicatorMenu,");
        expect(app).not.toContain("import { buildChartAiPrompt,");
        expect(app).toContain('openIndicatorMenu(anchor, items as never,');
        expect(app).toContain('new StrategyManager()');
        expect(app).toContain('installPopupDismiss();');
        // onboarding / 合约概览气泡也从首屏拆出 ✓
        expect(onboardingLoader).toContain('desk-onboarding.js');
        expect(onboardingLoader).toContain('DeskOnboardingBundle');
        expect(previewLoader).toContain('desk-symbol-preview.js');
        expect(previewLoader).toContain('DeskSymbolPreviewBundle');
        expect(rollup).toContain('desk-onboarding.js');
        expect(rollup).toContain('desk-symbol-preview.js');
        expect(postbuild).toContain("'desk-onboarding.js'");
        expect(postbuild).toContain("'desk-symbol-preview.js'");
        expect(app).toContain('loadOnboardingBundle');
        expect(app).toContain('loadSymbolPreviewBundle');
        expect(app).not.toContain("import { OnboardingCard }");
        expect(app).not.toContain("import { SymbolPreview }");
        expect(app).toContain('pendingPreviewShow');
    });

    it('节假日 / 半日市单一来源 JSON，前后端共享并带同步校验', () => {
        expect(holidaysJson.holidays.CN).toContain('2026-10-01');
        expect(holidaysJson.holidays.HK).toContain('2026-12-25');
        expect(holidaysJson.holidays.US).toContain('2026-11-26');
        expect(holidaysJson.half_days.US).toContain('2026-11-27');
        expect(holidaysJson.half_days.HK).toContain('2026-12-24');
        expect(marketCalendar).toContain('market_holidays.json');
        expect(marketCalendar).toContain('def is_holiday');
        expect(marketCalendar).toContain('def is_half_day');
        expect(marketCalendar).toContain('def builtin_holidays');
        expect(marketCalendar).toContain('def _fallback_year');
        expect(notifyPy).toContain('market_calendar');
        expect(notifyPy).toContain('_market_calendar.is_half_day');
        expect(quoteHeatmapPy).toContain('market_calendar');
        expect(quoteHeatmapPy).toContain('_market_calendar.builtin_holidays');
        expect(quoteHeatmapPy).toContain('_market_calendar.is_half_day');
        expect(notifyDnd).toContain("from './market-holidays-data'");
        expect(notifyDnd).toContain('MARKET_HOLIDAY_DATA');
        expect(notifyDnd).toContain('MARKET_HALF_DAYS');
        expect(notifyDnd).toContain('isHalfDay');
        expect(notifyDnd).toContain('dayListed');
        expect(syncScript).toContain('market_holidays.json');
        expect(syncScript).toContain('market-holidays-data.ts');
        const embedded = JSON.parse(
            holidaysTs.slice(holidaysTs.indexOf('= ') + 2).replace(/;\s*$/, ''));
        expect(embedded).toEqual(holidaysJson);
    });

    it('规则交互可视化：快捷键提示 / 命令面板上下文 / 高亮批量清除确认', () => {
        expect(quote).toContain('_heatmapRuleShortcutHint');
        expect(quote).toContain('Shift+点击规则 只看 · Alt+点击规则 高亮');
        expect(quote).toContain('desk-quote-heatmap-rule-hint');
        expect(quote).toContain('heatmapRuleContextSummary');
        expect(quote).toContain('确认清除 ${count} 个高亮？');
        expect(quote).toContain('再次点击确认清除 ${count} 个高亮标的');
        expect(quote).toContain('heatmapRuleClearArm');
        expect(quote).toContain('_clearHeatmapRuleHighlight(true)');
        expect(app).toContain('heatmapRuleContextSummary');
        expect(app).toContain('当前已只看');
        expect(app).toContain('热力图：只看规则（${heatRuleCtx.name}');
        expect(app).toContain('已高亮 ${heatRuleCtx.highlighted}');
    });

    it('冲突预设：拖拽排序管理器 / 导入预览按动作分组 / 合并策略按来源记忆', () => {
        expect(quote).toContain('_showConflictPresetManager');
        expect(quote).toContain('拖拽排序');
        expect(quote).toContain('row.draggable = true');
        expect(quote).toContain('desk-conflict-preset-row');
        expect(quote).toContain('_reorderConflictPreset');
        expect(quote).toContain('dataTransfer');
        expect(quote).toContain('CONFLICT_PRESET_MERGE_BY_SOURCE_KEY');
        expect(quote).toContain('loadConflictPresetMergeBySource');
        expect(quote).toContain('conflictSourceKey');
        expect(quote).toContain('_rememberConflictPresetMergeForSource');
        expect(quote).toContain('来源记忆：${sourceKey}');
        expect(quote).toContain('const buckets: Record<');
        expect(quote).toContain("['add', '新增'], ['overwrite', '覆盖']");
        expect(quote).toContain('新增：${preset.name}');
        expect(quote).toContain('管理预设顺序（拖拽排序）…');
    });

    it('审计导出：命名列方案 / 搜索命中高亮 / 历史一键重导 / 护栏同步', () => {
        expect(sideRail).toContain('auditColumnSchemes');
        expect(sideRail).toContain('_promptAuditColumnSchemeName');
        expect(sideRail).toContain('_applyAuditColumnScheme');
        expect(sideRail).toContain('_deleteAuditColumnScheme');
        expect(sideRail).toContain('保存当前列为命名方案…');
        expect(sideRail).toContain('应用列方案：${scheme.name}');
        expect(sideRail).toContain('方案·${scheme.name}');
        expect(sideRail).toContain('_auditPreviewTokens(');
        expect(menuSource).toContain('highlightMenuLabel');
        expect(menuSource).toContain('desk-menu-hit');
        expect(sideRail).toContain('_reExportAuditHistory');
        expect(sideRail).toContain('auditExportHistory');
        expect(sideRail).toContain('最近导出（${this.auditExportHistory.length}）');
        expect(sideRail).toContain('一键重新导出');
        expect(appPy).toContain('def _record_batch_audit(self, kind: str');
    });
});
