// 热力图后续 5 项（六期）：模板上下文 / 探测倒计时刷新 / 预警批量撤销 / 备份合并 / 规则来源筛选
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const menu = readFileSync('src/desk/menu.ts', 'utf8');
const backendApp = readFileSync('../minibt/desk/app.py', 'utf8')
    + '\n' + readFileSync('../minibt/desk/commands_alert.py', 'utf8');
const commandsAlert = readFileSync('../minibt/desk/commands_alert.py', 'utf8');

describe('热力图后续 5 项（六期）', () => {
    it('快照模板记录来源 / 配色 / 分组上下文并在状态栏提示', () => {
        expect(quote).toContain('_heatmapTemplateContext');
        expect(quote).toContain('_applySnapshotTemplateContext');
        expect(quote).toContain('_snapshotTemplateContextTag');
        expect(quote).toContain('heatmapAppliedTemplate');
        expect(quote).toContain('已应用模板：');
        expect(quote).toContain('红涨绿跌');
        expect(quote).toContain('绿涨红跌');
        expect(quote).toContain('context: this._heatmapTemplateContext()');
    });

    it('源状态冷却条每秒刷新倒计时', () => {
        expect(menu).toContain('dynamicLabel');
        expect(menu).toContain('liveEntries');
        expect(menu).toContain('stopLiveTimer');
        expect(quote).toContain('dynamicLabel: cooldownLabel');
        expect(quote).toContain('openedAt = Date.now()');
        expect(quote).toContain('即将探测');
        expect(quote).toContain('下次探测');
    });

    it('预警批量编辑可撤销', () => {
        expect(backendApp).toContain('_undo_batch_edit_alerts');
        expect(backendApp).toContain('_alert_batch_undo');
        expect(backendApp).toContain('_alert_undo_fields');
        expect(backendApp).toContain('can_undo_batch');
        expect(commandsAlert).toContain('batch_undo');
        expect(workspace).toContain('onUndoBatch');
        expect(workspace).toContain('data-alert-undo-batch');
        expect(workspace).toContain('撤销上次批量编辑');
        expect(workspace).toContain('canUndoBatch');
        expect(app).toContain("action: 'batch_undo'");
        expect(app).toContain('patch.can_undo_batch === true');
    });

    it('视图备份 JSON 携带导入策略与快照模板', () => {
        expect(quote).toContain('_applyImportedExtras');
        expect(quote).toContain('import_strategy: this.heatmapImportStrategy');
        expect(quote).toContain('snapshot_templates: this.heatmapSnapshotTemplates');
        expect(quote).toContain('已随备份恢复：');
        expect(quote).toContain('restoreStrategy');
    });

    it('状态栏规则来源可点击筛选', () => {
        expect(quote).toContain('heatmapRuleFilter');
        expect(quote).toContain('_visibleHeatmapGroups');
        expect(quote).toContain('_showHeatmapRuleFilterMenu');
        expect(quote).toContain('_setHeatmapRuleFilter');
        expect(quote).toContain('_heatmapRuleSourceOf');
        expect(quote).toContain('按规则来源筛选热力图');
        expect(quote).toContain('仅看');
        expect(quote).toContain('清除筛选（显示全部）');
        expect(quote).toContain('点击按区间规则来源筛选');
    });
});
