// 热力图后续 5 项（七期）：筛选持久化 / 撤销重做栈 / 模板双动作 / 导入预览 / 源状态自动刷新
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const backendApp = readFileSync('../minibt/desk/app.py', 'utf8')
    + '\n' + readFileSync('../minibt/desk/commands_alert.py', 'utf8');
const commandsAlert = readFileSync('../minibt/desk/commands_alert.py', 'utf8');
const commandsQuote = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（七期）', () => {
    it('规则来源筛选随状态 / 视图持久化', () => {
        expect(quote).toContain('ruleFilter: this.heatmapRuleFilter');
        expect(quote).toContain('state.ruleFilter');
        expect(quote).toContain('this._saveHeatmapState();');
        expect(quote).toContain('this.heatmapRuleFilter = (');
    });

    it('预警批量编辑支持 5 步撤销 / 重做栈并持久化', () => {
        expect(backendApp).toContain('_alert_batch_undo_stack');
        expect(backendApp).toContain('_alert_batch_redo_stack');
        expect(backendApp).toContain('_redo_batch_edit_alerts');
        expect(backendApp).toContain('_persist_alert_undo');
        expect(backendApp).toContain('undo_batch_count');
        expect(backendApp).toContain('redo_batch_count');
        expect(backendApp).toContain("'redo': list(getattr(");
        expect(commandsAlert).toContain('batch_redo');
        expect(userPrefs).toContain('ALERT_UNDO_FILE');
        expect(userPrefs).toContain('desk_alert_undo.json');
        expect(userPrefs).toContain('def alert_undo');
        expect(userPrefs).toContain('def save_alert_undo');
        expect(workspace).toContain('onRedoBatch');
        expect(workspace).toContain('data-alert-redo-batch');
        expect(workspace).toContain('重做批量编辑');
        expect(workspace).toContain('undoBatchCount');
        expect(app).toContain("action: 'batch_redo'");
        expect(app).toContain('redo_batch_count');
    });

    it('快照模板拆分为仅策略 / 策略 + 上下文', () => {
        expect(quote).toContain('仅应用快照策略');
        expect(quote).toContain('应用策略 + 上下文');
        expect(quote).toContain('withContext = false');
        expect(quote).toContain('（仅策略）');
        expect(quote).toContain('disabled: !hasContext');
    });

    it('导入视图前展示预检并可只导入模板 / 策略', () => {
        expect(quote).toContain('_buildImportPreview');
        expect(quote).toContain('_showImportPreviewMenu');
        expect(quote).toContain('_confirmImportPreview');
        expect(quote).toContain('导入预览');
        expect(quote).toContain('☑');
        expect(quote).toContain('☐');
        expect(quote).toContain('导入视图（');
        expect(quote).toContain('合并快照模板');
        expect(quote).toContain('恢复导入策略');
        expect(quote).toContain('确认导入');
        expect(quote).toContain('取消勾选可只恢复模板');
    });

    it('源状态菜单打开期间自动刷新 source_health', () => {
        expect(commandsQuote).toContain("'heatmap_sources': '_on_heatmap_sources'");
        expect(commandsQuote).toContain('def _on_heatmap_sources');
        expect(commandsQuote).toContain('probe_eastmoney');
        expect(commandsQuote).toContain('desk-em-probe');
        expect(quote).toContain('onHeatmapSourcesRefresh');
        expect(quote).toContain('_refreshHeatmapSources');
        expect(quote).toContain('_startHeatmapSourceRefresh');
        expect(quote).toContain('_heatmapProbeDueSoon');
        expect(quote).toContain('setHeatmapSources');
        expect(quote).toContain('menuOpen()');
        expect(quote).toContain('dynamicLabel: () => this._heatmapSourceRowLabel');
        expect(app).toContain("this.send('heatmap_sources', {");
        expect(app).toContain('probe: probe === true');
        expect(app).toContain("case 'heatmap_sources'");
    });
});
