// 热力图后续 5 项（九期）：审计筛选详情 / 统一审计流 / 导入快捷勾选 / 模板撤销 / 探测结果提示
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const backendApp = readFileSync('../minibt/desk/app.py', 'utf8');
const commandsOps = readFileSync('../minibt/desk/commands_ops.py', 'utf8');
const commandsQuote = readFileSync('../minibt/desk/commands_quote.py', 'utf8');

describe('热力图后续 5 项（九期）', () => {
    it('侧栏日志支持只看批量操作与展开审计详情', () => {
        expect(sideRail).toContain('alertLogFilter');
        expect(sideRail).toContain('只看批量操作');
        expect(sideRail).toContain('isAuditItem');
        expect(sideRail).toContain("'只看批量操作'");
        expect(sideRail).toContain('desk-side-log-audit');
        expect(sideRail).toContain('changes.join');
        expect(sideRail).toContain('关联预警');
        expect(sideRail).toContain('rule_edit');
        expect(sideRail).toContain('snapshot_clear');
        expect(sideRail).toContain('template_apply');
        expect(sideRail).toContain('template_undo');
    });

    it('统一审计流覆盖规则编辑 / 快照清理 / 模板应用', () => {
        expect(backendApp + commandsOps).toContain('_record_audit_event');
        expect(commandsQuote).toContain('_heatmap_audit');
        expect(commandsQuote).toContain('_on_heatmap_audit');
        expect(commandsQuote).toContain("'heatmap_audit': '_on_heatmap_audit'");
        expect(commandsQuote).toContain("'rule_edit'");
        expect(commandsQuote).toContain('区间规则更新');
        expect(commandsQuote).toContain("'snapshot_clear'");
        expect(commandsQuote).toContain("'snapshot_prune'");
        expect(commandsQuote).toContain('清理旧快照');
        expect(quote).toContain('onHeatmapAudit');
        expect(quote).toContain("kind: 'template_apply'");
        expect(quote).toContain("kind: 'template_undo'");
        expect(app).toContain("this.send('heatmap_audit', payload)");
    });

    it('导入预检提供快捷勾选与内容建议', () => {
        expect(quote).toContain('恢复全部勾选');
        expect(quote).toContain('只看视图');
        expect(quote).toContain('按备份内容建议');
        expect(quote).toContain('preview.importViews = preview.incoming.length > 0');
        expect(quote).toContain('preview.importTemplates = preview.templateCount > 0');
        expect(quote).toContain('preview.restoreStrategy = preview.strategy !== \'\'');
    });

    it('模板应用后提供一次性撤销', () => {
        expect(quote).toContain('heatmapTemplateUndo');
        expect(quote).toContain('heatmapTemplateUndoButton');
        expect(quote).toContain('_undoSnapshotTemplateApply');
        expect(quote).toContain('_syncHeatmapTemplateUndoButton');
        expect(quote).toContain('撤销模板：');
        expect(quote).toContain('撤销模板应用');
        expect(quote).toContain('templateUndoButton');
    });

    it('立即探测完成后提示并更新源状态徽标', () => {
        expect(quote).toContain('heatmapSourceBadge');
        expect(quote).toContain('desk-source-badge');
        expect(quote).toContain('_sourceLastProbe');
        expect(quote).toContain('_syncSourceHealthBadge');
        expect(quote).toContain('_maybeToastProbeResult');
        expect(quote).toContain('东财探测成功');
        expect(quote).toContain('东财探测失败');
        expect(quote).toContain('heatmapProbePending');
        expect(quote).toContain('最近探测：');
        expect(quote).toContain('this.heatmapProbePending = Date.now()');
    });
});
