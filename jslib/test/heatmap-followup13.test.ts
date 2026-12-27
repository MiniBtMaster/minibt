// 热力图后续 5 项（十三期）：审计时间预设 / 撤销栈随备份 / 通知中心 / 冲突预设 / 规则高亮联动
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（十三期）', () => {
    it('审计导出增加昨天 / 最近 24 小时 / 本周预设并显示命中条数', () => {
        expect(sideRail).toContain("'yesterday'");
        expect(sideRail).toContain("'24h'");
        expect(sideRail).toContain("'week'");
        expect(sideRail).toContain('昨天');
        expect(sideRail).toContain('最近 24 小时');
        expect(sideRail).toContain('本周');
        expect(sideRail).toContain('_auditRowsForScope');
        expect(sideRail).toContain('条）');
        expect(sideRail).toContain('24 * 3600');
        expect(sideRail).toContain('(start.getDay() + 6) % 7');
    });

    it('模板撤销栈与容量随备份导出 / 导入恢复', () => {
        expect(quote).toContain('template_undo_limit: this._templateUndoLimit()');
        expect(quote).toContain('template_undo: this.heatmapTemplateUndoStack.map');
        expect(quote).toContain('record.template_undo_limit');
        expect(quote).toContain('record.template_undo');
        expect(quote).toContain('步模板撤销历史');
        expect(quote).toContain('撤销栈容量 ${rawUndoLimit} 步');
    });

    it('通知中心统一探测通知与预警通知并展示权限和最近记录', () => {
        expect(quote).toContain('_showNotificationCenter');
        expect(quote).toContain('通知中心（探测 + 预警）');
        expect(quote).toContain('_notificationPermission');
        expect(quote).toContain('浏览器通知权限：');
        expect(quote).toContain('_recentNotifications');
        expect(quote).toContain('最近发送记录');
        expect(quote).toContain('预警提示音');
        expect(quote).toContain('预警桌面通知');
        expect(quote).toContain("'alert_sound', this.alertSound");
        expect(quote).toContain("'alert_desktop', this.alertDesktop");
        expect(quote).toContain('probeNotifyHistory');
        expect(quote).toContain('setAlertPrefs(');
        expect(app).toContain('this.quotePage?.setAlertPrefs?.(prefs)');
        expect(userPrefs).toContain("'alert_sound'");
        expect(userPrefs).toContain("'alert_desktop'");
    });

    it('冲突处理支持命名预设保存 / 应用 / 删除', () => {
        expect(quote).toContain('heatmapConflictPresets');
        expect(quote).toContain('_normalizeConflictPresets');
        expect(quote).toContain('_persistConflictPresets');
        expect(quote).toContain('_applyConflictPreset');
        expect(quote).toContain('_saveConflictPreset');
        expect(quote).toContain('_deleteConflictPreset');
        expect(quote).toContain('pendingConflictRules');
        expect(quote).toContain('冲突处理预设');
        expect(quote).toContain('保存当前逐项选择为预设');
        expect(quote).toContain("quote_heatmap_conflict_presets");
        expect(quote).toContain("rule.keyword !== '*'");
        expect(userPrefs).toContain("'quote_heatmap_conflict_presets'");
    });

    it('规则审计点击后高亮同规则标的并可定位侧栏日志', () => {
        expect(sideRail).toContain('focusAuditLog');
        expect(sideRail).toContain('_auditRowKey');
        expect(sideRail).toContain('alertLogHighlight');
        expect(sideRail).toContain('scrollIntoView');
        expect(sideRail).toContain('desk-side-log-row.highlight');
        expect(quote).toContain('_highlightRuleSymbols');
        expect(quote).toContain('_ruleSymbols');
        expect(quote).toContain('已高亮');
        expect(quote).toContain('切到图表侧栏日志查看最新记录');
        expect(quote).toContain('onFocusAuditLog');
        expect(quote).toContain('heatmapRuleMarked');
        expect(app).toContain('focusAuditLogInRail');
        expect(app).toContain('onFocusAuditLog: (record, activate)');
        expect(app).toContain('rail.focusAuditLog(record)');
    });
});
