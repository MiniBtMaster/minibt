// 热力图后续 5 项（十五期）：状态持久化 / 通知细分 / 冲突预设管理 / 审计导出增强 / 侧栏导航
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const heatmap = readFileSync('src/panels/heatmap.ts', 'utf8');
const notifyDnd = readFileSync('src/desk/notify-dnd.ts', 'utf8');
const notify = readFileSync('../minibt/desk/notify.py', 'utf8');
const commandsAlert = readFileSync('../minibt/desk/commands_alert.py', 'utf8');
const commandsExport = readFileSync('../minibt/desk/commands_export.py', 'utf8');

describe('热力图后续 5 项（十五期）', () => {
    it('规则高亮与筛选状态随视图持久化并在 tooltip 显示', () => {
        expect(quote).toContain('ruleMarked: [...this.heatmapRuleMarked]');
        expect(quote).toContain('state.ruleMarked');
        expect(quote).toContain('highlighted: this.heatmapRuleMarked.has(symbol)');
        expect(quote).toContain('filtered,');
        expect(heatmap).toContain('highlighted?: boolean');
        expect(heatmap).toContain('filtered?: boolean');
        expect(heatmap).toContain('rule.highlighted ?');
        expect(heatmap).toContain('rule.filtered ?');
        expect(heatmap).toContain('已高亮');
        expect(heatmap).toContain('已筛选');
    });

    it('通知中心支持探测/预警分别免打扰、自定义时段与每日摘要', () => {
        expect(quote).toContain('NOTIFY_DAILY_KEY');
        expect(quote).toContain('notifyDateStamp');
        expect(quote).toContain('loadNotifyDaily');
        expect(quote).toContain('_bumpNotifyDaily');
        expect(quote).toContain('今日摘要');
        expect(quote).toContain('notifyDndAlertEnabled');
        expect(quote).toContain('notifyDndMode');
        expect(quote).toContain('_inNotifyDndFor');
        expect(quote).toContain('_inTradingHours');
        expect(notifyDnd).toContain('仅交易时段');
        expect(notifyDnd).toContain('全天');
        expect(quote).toContain('_promptNotifyDndRange');
        expect(quote).toContain('自定义起止时间');
        expect(quote).toContain('探测通知免打扰');
        expect(quote).toContain('预警通知免打扰');
        expect(app).toContain('_alertDndActive');
        expect(app).toContain('if (!this._alertDndActive()) playAlertBeep();');
        expect(notify).toContain('price_alert_dnd_active');
        expect(notify).toContain('alertEnabled');
        expect(notify).toContain("mode == 'trading'");
        expect(commandsAlert).toContain('price_alert_dnd_active()');
        expect(commandsAlert).toContain('notify_sound = False');
    });

    it('冲突预设支持独立导入导出 / 置顶复制 / 上次应用与撤销', () => {
        expect(quote).toContain('_pinConflictPreset');
        expect(quote).toContain('置顶预设');
        expect(quote).toContain('_duplicateConflictPreset');
        expect(quote).toContain('复制预设');
        expect(quote).toContain('_conflictPresetsExportText');
        expect(quote).toContain('minibt.heatmap.conflict_presets');
        expect(quote).toContain('_exportConflictPresets');
        expect(quote).toContain('_importConflictPresets');
        expect(quote).toContain('_importConflictPresetsText');
        expect(quote).toContain('上次应用冲突预设');
        expect(quote).toContain('lastConflictPresetName');
        expect(quote).toContain('conflictPresetUndo');
        expect(quote).toContain('撤销上一次预设应用');
        expect(quote).toContain('const snapshot = { ...choices };');
    });

    it('审计导出支持操作类型筛选、可点击预览与复制路径动作', () => {
        expect(sideRail).toContain('auditExportKind');
        expect(sideRail).toContain('_auditKindGroup');
        expect(sideRail).toContain('_auditKindFilterMatch');
        expect(sideRail).toContain('_auditKindFilterLabel');
        expect(sideRail).toContain('操作类型：');
        expect(sideRail).toContain('仅规则');
        expect(sideRail).toContain('仅模板');
        expect(sideRail).toContain('仅快照');
        expect(sideRail).toContain('仅批量');
        expect(sideRail).toContain('仅审计');
        expect(sideRail).toContain('_auditExportLabel');
        expect(sideRail).toContain('点击在侧栏日志中定位该记录');
        expect(commandsExport).toContain("'复制路径'");
        expect(commandsExport).toContain("'cmd': 'clipboard_set'");
    });

    it('侧栏日志支持左右/翻页/Esc 导航与回到热力图 tooltip', () => {
        expect(sideRail).toContain("event.key === 'ArrowLeft'");
        expect(sideRail).toContain("event.key === 'ArrowRight'");
        expect(sideRail).toContain("event.key === 'PageUp'");
        expect(sideRail).toContain("event.key === 'PageDown'");
        expect(sideRail).toContain("event.key === 'Escape'");
        expect(sideRail).toContain('_setAlertLogFilter');
        expect(sideRail).toContain('distance = 1');
        expect(sideRail).toContain('回到热力图并只看规则');
        expect(sideRail).toContain('阈值关闭');
    });
});
