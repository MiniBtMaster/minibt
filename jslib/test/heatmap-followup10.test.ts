// 热力图后续 5 项（十期）：审计导出跳转 / 模板撤销栈 / 探测通知退避 / 冲突展开 / 规则业务名
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const chapter = readFileSync('src/desk/chart-page.ts', 'utf8');
const shared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const backendApp = [
    readFileSync('../minibt/desk/app.py', 'utf8'),
    readFileSync('../minibt/desk/commands_ops.py', 'utf8'),
].join('\n');
const commandsQuote = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（十期）', () => {
    it('侧栏审计支持导出 CSV / JSON 与跳转', () => {
        expect(sideRail).toContain('_exportAuditLog');
        expect(sideRail).toContain('onExportAudit');
        expect(sideRail).toContain('导出审计…');
        expect(sideRail).toContain('_showAuditExportMenu');
        expect(sideRail).toContain('desk-audit-');
        expect(sideRail).toContain('打开预警中心');
        expect(sideRail).toContain('打开热力图');
        expect(sideRail).toContain('onOpenHeatmapRule');
        expect(sideRail).toContain('rule_items');
        expect(chapter).toContain('onOpenAlerts?:');
        expect(chapter).toContain('onOpenHeatmap?:');
        expect(chapter).toContain('onOpenHeatmapRule?:');
        expect(shared).toContain('onOpenAlerts: this.options.onOpenAlerts');
        expect(shared).toContain('onExportAudit:');
        expect(app).toContain('onOpenAlerts: () => this.openAlertCenter()');
        expect(app).toContain('this.quotePage?.setView(\'heatmap\')');
    });

    it('模板应用撤销扩展为多步栈并持久化', () => {
        expect(quote).toContain('heatmapTemplateUndoStack');
        expect(quote).toContain('_normalizeTemplateUndoStack');
        expect(quote).toContain('_persistTemplateUndo');
        expect(quote).toContain('quote_heatmap_template_undo');
        expect(quote).toContain('stack.pop()');
        expect(quote).toContain('slice(-this._templateUndoLimit())');
        expect(quote).toContain('剩余 ${stack.length} 步');
        expect(userPrefs).toContain("'quote_heatmap_template_undo'");
    });

    it('探测失败发送桌面通知并展示下次退避与剩余次数', () => {
        expect(quote).toContain('_notifyProbeFailure');
        expect(quote).toContain('_sendProbeNotification');
        expect(quote).toContain('东财探测失败');
        expect(quote).toContain('probe_retry_left');
        expect(quote).toContain('retryLefts');
        expect(quote).toContain('retryLeft');
        expect(quote).toContain('nextAt');
        expect(quote).toContain('剩 ${retryLeft} 次');
        expect(heatmap).toContain("entry['probe_retry_left']");
        expect(heatmap).toContain("entry['probe_next_delay']");
    });

    it('预检菜单展开显示冲突视图列表', () => {
        expect(quote).toContain('查看冲突视图');
        expect(quote).toContain('conflictItems');
        expect(quote).toContain('preview.conflicts.slice(0, 20)');
        expect(quote).toContain('逐项选择该冲突视图的处理方式');
        expect(quote).toContain('...conflictItems,');
    });

    it('规则审计带业务名 / 阈值对比并可点击回填筛选', () => {
        expect(commandsQuote).toContain('_rule_business_name');
        expect(commandsQuote).toContain('_rule_threshold_text');
        expect(commandsQuote).toContain('放量');
        expect(commandsQuote).toContain('rule_items');
        expect(commandsQuote).toContain('extra={\'rule_items\'');
        expect(backendApp).toContain('extra: Any = None');
        expect(backendApp).toContain('event[key] = value');
        expect(quote).toContain('applyRuleFilterFromAudit');
        expect(quote).toContain('已按规则筛选');
        expect(quote).toContain("industry: 'industry'");
        expect(sideRail).toContain('点击在热力图按该规则来源筛选');
        expect(app).toContain('onOpenHeatmapRule: (rule) =>');
        expect(app).toContain('applyRuleFilterFromAudit');
    });
});
