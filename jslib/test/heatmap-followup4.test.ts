// 热力图后续 5 项（四期）：规则来源可视化 / 探测退避 / 快照预设 / 预警批量编辑 / 导入冲突
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const commands = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const backendApp = readFileSync('../minibt/desk/app.py', 'utf8')
    + '\n' + readFileSync('../minibt/desk/commands_alert.py', 'utf8');

describe('热力图后续 5 项（四期）', () => {
    it('规则优先级与命中来源可视化', () => {
        expect(commands).toContain('delta_rule_meta');
        expect(commands).toContain('delta_rule_map');
        expect(commands).toContain('rule_counts');
        expect(commands).toContain('hit_counts');
        expect(quote).toContain('heatmapRuleMeta');
        expect(quote).toContain('heatmapRuleMap');
        expect(quote).toContain('_deltaRuleMetaMenuItems');
        expect(quote).toContain('生效规则来源');
        expect(quote).toContain('_ruleHitCount');
        expect(quote).toContain('区间规则：');
    });

    it('东财探测失败 5 / 10 / 20 分钟退避', () => {
        expect(heatmap).toContain('_EM_PROBE_DELAYS');
        expect(heatmap).toContain('_EM_PROBE_LEVEL');
        expect(heatmap).toContain('300.0, 600.0, 1200.0');
        expect(heatmap).toContain("entry['probe_levels']");
        expect(quote).toContain('probe_levels');
        expect(quote).toContain('退避 ${level} 次');
    });

    it('快照策略预设：保守 / 均衡 / 长时间', () => {
        expect(quote).toContain('_snapshotPresets');
        expect(quote).toContain('保守');
        expect(quote).toContain('均衡');
        expect(quote).toContain('长时间');
        expect(quote).toContain('_applySnapshotPreset');
        expect(quote).toContain('快照策略预设');
    });

    it('预警弹窗批量编辑动作 / 手数 / 通知通道', () => {
        expect(workspace).toContain('data-alert-edit-selected');
        expect(workspace).toContain('_showBatchEditMenu');
        expect(workspace).toContain('_batchEditSelected');
        expect(workspace).toContain('onBatchUpdate');
        expect(workspace).toContain('设置动作');
        expect(workspace).toContain('设置手数');
        expect(workspace).toContain('设置通知通道');
        expect(app).toContain("action: 'batch_edit'");
        expect(backendApp).toContain('_batch_edit_alerts');
        expect(backendApp).toContain('已批量修改');
    });

    it('视图导入冲突：覆盖 / 保留两者 / 只导入规则', () => {
        expect(quote).toContain('覆盖同名');
        expect(quote).toContain('保留两者');
        expect(quote).toContain('只导入规则');
        expect(quote).toContain('_applyImportedViews');
        expect(quote).toContain('_applyImportedRulesOnly');
        expect(quote).toContain('conflicts');
    });
});
