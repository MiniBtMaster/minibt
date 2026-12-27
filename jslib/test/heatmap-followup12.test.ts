// 热力图后续 5 项（十二期）：导出时间范围 / 撤销栈容量 / 通知细化 / 冲突批量 / 规则 tooltip
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const heatmap = readFileSync('src/panels/heatmap.ts', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（十二期）', () => {
    it('审计导出支持自定义时间范围并记忆上次范围', () => {
        expect(sideRail).toContain('AUDIT_EXPORT_RANGE_KEY');
        expect(sideRail).toContain('_loadAuditExportPrefs');
        expect(sideRail).toContain('_saveAuditExportPrefs');
        expect(sideRail).toContain('auditExportScope');
        expect(sideRail).toContain('最近 1 小时');
        expect(sideRail).toContain('自定义时间范围');
        expect(sideRail).toContain('_promptAuditRange');
        expect(sideRail).toContain("input.type = 'datetime-local'");
        expect(sideRail).toContain('_auditRowsForCurrentScope');
        expect(sideRail).toContain('Date.now() / 1000 - 3600');
        expect(sideRail).toContain('auditExportFrom');
        expect(sideRail).toContain('导出范围（会记住上次选择）');
    });

    it('模板撤销栈容量可配置并在 tooltip 列出名称', () => {
        expect(quote).toContain('heatmapTemplateUndoLimit');
        expect(quote).toContain('_templateUndoLimit');
        expect(quote).toContain('_setTemplateUndoLimit');
        expect(quote).toContain('撤销栈容量');
        expect(quote).toContain('[3, 5, 10]');
        expect(quote).toContain('quote_heatmap_template_undo_limit');
        expect(quote).toContain('names.join');
        expect(userPrefs).toContain("'quote_heatmap_template_undo_limit'");
    });

    it('探测通知支持模式 / 前台限制 / 测试通知', () => {
        expect(quote).toContain('heatmapProbeNotifyMode');
        expect(quote).toContain('heatmapProbeNotifyForegroundOnly');
        expect(quote).toContain("'off' | 'fail' | 'all'");
        expect(quote).toContain('_setProbeNotifyMode');
        expect(quote).toContain('仅失败通知');
        expect(quote).toContain('成功和失败都通知');
        expect(quote).toContain('仅窗口不在前台时通知');
        expect(quote).toContain('_testProbeNotification');
        expect(quote).toContain('发送测试通知');
        expect(quote).toContain('_windowInForeground');
        expect(quote).toContain('quote_heatmap_probe_notify_mode');
        expect(quote).toContain('quote_heatmap_probe_notify_foreground_only');
        expect(userPrefs).toContain("'quote_heatmap_probe_notify_mode'");
        expect(userPrefs).toContain(
            "'quote_heatmap_probe_notify_foreground_only'");
    });

    it('冲突预检支持批量覆盖 / 保留 / 按名称规则', () => {
        expect(quote).toContain('全部覆盖');
        expect(quote).toContain('全部保留');
        expect(quote).toContain('全部跟随全局策略');
        expect(quote).toContain('按名称规则批量指定');
        expect(quote).toContain('_promptConflictRule');
        expect(quote).toContain('匹配名称 → 覆盖同名');
        expect(quote).toContain('匹配名称 → 保留两者');
        expect(quote).toContain("preview.conflictChoices[key] = 'overwrite'");
        expect(quote).toContain('_promptText(`按名称关键词批量指定');
    });

    it('热力图 tooltip 展示规则详情并可点击定位审计', () => {
        expect(heatmap).toContain('rule-line');
        expect(heatmap).toContain('escapeHtml');
        expect(heatmap).toContain('onRuleClick');
        expect(heatmap).toContain('点击查看审计');
        expect(heatmap).toContain('点击定位到审计记录');
        expect(heatmap).toContain('_scheduleHideTip');
        expect(heatmap).toContain('_tipHover');
        expect(heatmap).toContain('rule: item.rule');
        expect(quote).toContain('_decorateHeatmapRules');
        expect(quote).toContain('_locateRuleAudit');
        expect(quote).toContain('规则审计记录');
        expect(quote).toContain('setAlertLog');
        expect(quote).toContain('onRuleClick: (symbol, rule, event) =>');
        expect(app).toContain('alertLogCache');
        expect(app).toContain('this.quotePage?.setAlertLog');
    });
});
