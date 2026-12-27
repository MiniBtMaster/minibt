// 热力图后续 5 项（十六期）：规则快捷切换 / 通知市场日历与趋势 / 冲突模板库 / 审计导出增强 / 导航与体积
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const heatmap = readFileSync('src/panels/heatmap.ts', 'utf8');
const notify = readFileSync('../minibt/desk/notify.py', 'utf8');
const notifyDnd = readFileSync('src/desk/notify-dnd.ts', 'utf8');
const commandsExport = readFileSync('../minibt/desk/commands_export.py', 'utf8');

describe('热力图后续 5 项（十六期）', () => {
    it('规则 tooltip 支持 Shift 只看 / Alt 高亮并校验旧视图 ruleMarked', () => {
        expect(heatmap).toContain('onRuleClick?: (symbol: string,\n        rule: NonNullable<HeatItem[\'rule\']>, event?: MouseEvent) => void;');
        expect(heatmap).toContain('Shift 只看 / Alt 高亮');
        expect(heatmap).toContain('this._onRuleClick?.(node.symbol, rule, clickEvent);');
        expect(quote).toContain('_ruleTooltipClick');
        expect(quote).toContain('event?.shiftKey');
        expect(quote).toContain('event?.altKey');
        expect(quote).toContain('_pruneRuleMarked');
        expect(quote).toContain('if (this._pruneRuleMarked()) this._saveHeatmapState();');
        expect(quote).toContain('已高亮同规则');
    });

    it('通知中心增加市场交易日历、近 7 天摘要与状态栏免打扰显示', () => {
        expect(quote).toContain('NOTIFY_TREND_KEY');
        expect(quote).toContain('loadNotifyTrend');
        expect(quote).toContain('notifyTrend');
        expect(quote).toContain('近 7 天摘要');
        expect(quote).toContain('notifyDndMarket');
        expect(quote).toContain('_marketTrading');
        expect(quote).toContain('dndMarketLabels');
        expect(notifyDnd).toContain('美股(北京时间)');
        expect(quote).toContain('免打扰中(');
        expect(quote).toContain('market: this.notifyDndMarket');
        expect(notifyDnd).toContain("String(src.market || 'all')");
        expect(notifyDnd).toContain("item === 'HK'");
        expect(app).toContain('notifyDndActive');
        expect(notify).toContain('_market_trading_active');
        expect(notify).toContain("market in ('', 'all')");
        expect(notify).toContain("elif item == 'HK'");
    });

    it('冲突预设增加模板库 / 自动生成 / 合并策略', () => {
        expect(quote).toContain('CONFLICT_PRESET_TEMPLATES');
        expect(quote).toContain('银行保留、其余覆盖');
        expect(quote).toContain('内置示例预设');
        expect(quote).toContain('_addConflictPresetTemplate');
        expect(quote).toContain('从当前冲突自动生成预设');
        expect(quote).toContain('_autoConflictPreset');
        expect(quote).toContain('CONFLICT_PRESET_MERGE_KEY');
        expect(quote).toContain('conflictPresetMergeMode');
        expect(quote).toContain('_mergeConflictPresets');
        expect(quote).toContain('同名跳过');
        expect(quote).toContain('同名重命名');
        expect(quote).toContain('_setConflictPresetMergeMode');
        expect(quote).toContain('_storeConflictPreset');
    });

    it('审计导出支持来源 / 列选择 / 预览分页 / 文件名类型与失败重试', () => {
        expect(sideRail).toContain('auditExportSource');
        expect(sideRail).toContain('_auditSourceOf');
        expect(sideRail).toContain('操作来源：');
        expect(sideRail).toContain('auditExportColumns');
        expect(sideRail).toContain('导出列：');
        expect(sideRail).toContain('auditPreviewPage');
        expect(sideRail).toContain('totalPages');
        expect(sideRail).toContain('上一页');
        expect(sideRail).toContain('下一页');
        expect(sideRail).toContain('kindTag');
        expect(sideRail).toContain('desk-audit-${stamp}${kindTag}');
        expect(sideRail).toContain('valueOf');
        expect(commandsExport).toContain('_last_export_payload');
        expect(commandsExport).toContain("'retry': True");
        expect(commandsExport).toContain("'label': '重试'");
    });

    it('侧栏日志支持 Home / End 与连按加速', () => {
        expect(sideRail).toContain('jumpAuditLog');
        expect(sideRail).toContain("event.key === 'Home'");
        expect(sideRail).toContain("event.key === 'End'");
        expect(sideRail).toContain('event.repeat ? 3 : 1');
        expect(sideRail).toContain('_focusAuditKey');
    });
});
