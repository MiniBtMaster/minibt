// 热力图后续 5 项（三期）：规则导入导出 / 预警弹窗 / 冷却探测 / 分市场快照 / 分组右键阈值
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const commands = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const prefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（三期）', () => {
    it('分组 / 行业规则批量导入导出并纳入视图 JSON', () => {
        expect(quote).toContain('_normalizeDeltaRules');
        expect(quote).toContain('_deltaRulesExportText');
        expect(quote).toContain("'minibt.heatmap.delta_rules'");
        expect(quote).toContain('_importDeltaRules');
        expect(quote).toContain('_exportDeltaRules');
        expect(quote).toContain('_copyDeltaRulesJson');
        expect(quote).toContain('导入规则 JSON');
        expect(quote).toContain('导出规则 JSON');
        expect(quote).toContain('复制规则 JSON');
        expect(quote).toContain('delta_rules: this.heatmapDeltaRules');
        expect(quote).toContain('_mergeDeltaRules');
        expect(quote).toContain('_pickJsonFile');
    });

    it('预警编辑弹窗化复用 AlertDialog', () => {
        expect(workspace).toContain("from '../panels/alert-dialog'");
        expect(workspace).toContain('_ensureAlertDialog');
        expect(workspace).toContain('_openEditDialog');
        expect(workspace).toContain('dialog.setAlert(');
        expect(workspace).toContain('dialog.setEditing(true)');
        expect(workspace).not.toContain('_startEdit');
    });

    it('冷却到期自动轻量探测东财', () => {
        expect(heatmap).toContain('_EM_PROBE_MARK');
        expect(heatmap).toContain('_em_probe_due');
        expect(heatmap).toContain('def probe_eastmoney');
        expect(heatmap).toContain('_fetch_em_rows(key, pz=1)');
        expect(heatmap).toContain('probe_eastmoney(source_market)');
        expect(heatmap).toContain("'probe_failed': True");
    });

    it('快照按市场独立保留时长 / 上限', () => {
        expect(heatmap).toContain('_SNAP_POLICY_DEFAULTS');
        expect(heatmap).toContain('def snapshot_policy');
        expect(heatmap).toContain('_fit_history_to_limit');
        expect(heatmap).toContain('_snap_keep_seconds');
        expect(prefs).toContain('quote_heatmap_snapshot_policy');
        expect(quote).toContain('heatmapSnapshotPolicy');
        expect(quote).toContain('分市场保留策略');
        expect(quote).toContain('_setSnapshotPolicy');
        expect(quote).toContain('quote_heatmap_snapshot_policy');
    });

    it('热力图分组右键直接设置阈值', () => {
        expect(quote).toContain('为当前分组设置阈值');
        expect(quote).toContain('删除分组阈值');
        expect(quote).toContain('_ruleScopeOf');
        expect(quote).toContain("'bucket'");
        expect(commands).toContain("'bucket'");
        expect(commands).toContain('bucket_rules');
    });
});
