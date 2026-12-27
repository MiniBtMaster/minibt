// 热力图后续 5 项（五期）：规则来源提示 / 探测倒计时 / 策略模板 / 批量编辑扩展 / 导入策略记忆
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const backendApp = readFileSync('../minibt/desk/app.py', 'utf8')
    + '\n' + readFileSync('../minibt/desk/commands_alert.py', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（五期）', () => {
    it('状态栏展示规则来源计数', () => {
        expect(quote).toContain('delta_rule_meta');
        expect(quote).toContain('ruleSummary');
        expect(quote).toContain('规则 市场');
        expect(quote).toContain('自选${Number(ruleCounts.group');
        expect(quote).toContain('(ruleSummary ? ` · ${ruleSummary}` : \'\')');
    });

    it('东财探测退避可视化与下次探测倒计时', () => {
        expect(heatmap).toContain('probe_states');
        expect(heatmap).toContain('next_probe_in');
        expect(heatmap).toContain("probe_states[mk] = 'cooldown'");
        expect(heatmap).toContain("probe_states[mk] = 'due'");
        expect(heatmap).toContain("probe_states[mk] = 'idle'");
        expect(quote).toContain('probeStates');
        expect(quote).toContain('nextProbeIn');
        expect(quote).toContain('下次探测');
        expect(quote).toContain('即将探测');
    });

    it('快照策略自定义模板：保存 / 应用 / 导出 / 导入', () => {
        expect(quote).toContain('heatmapSnapshotTemplates');
        expect(quote).toContain('_normalizeSnapshotTemplates');
        expect(quote).toContain('_persistSnapshotTemplates');
        expect(quote).toContain('_saveSnapshotTemplate');
        expect(quote).toContain('_applySnapshotTemplate');
        expect(quote).toContain('_deleteSnapshotTemplate');
        expect(quote).toContain('_snapshotTemplatesExportText');
        expect(quote).toContain('_exportSnapshotTemplates');
        expect(quote).toContain('_importSnapshotTemplates');
        expect(quote).toContain('_promptText');
        expect(quote).toContain('自定义策略模板');
        expect(quote).toContain('保存当前策略为模板');
        expect(quote).toContain('quote_heatmap_snapshot_templates');
        expect(userPrefs).toContain('quote_heatmap_snapshot_templates');
    });

    it('预警批量编辑支持到期时间与重复触发', () => {
        expect(backendApp).toContain('expire_seconds');
        expect(backendApp).toContain('repeat_interval');
        expect(backendApp).toContain('repeat_raw');
        expect(backendApp).toContain('if not repeat:');
        expect(workspace).toContain('设置到期时间');
        expect(workspace).toContain('设置重复触发');
        expect(workspace).toContain('设置通知通道模板');
        expect(workspace).toContain('无到期');
        expect(workspace).toContain('仅触发一次');
        expect(workspace).toContain('声音 + 桌面');
    });

    it('视图导入冲突记忆策略', () => {
        expect(quote).toContain('heatmapImportStrategy');
        expect(quote).toContain('_showImportConflictMenu');
        expect(quote).toContain('_rememberImportStrategy');
        expect(quote).toContain('_setImportStrategy');
        expect(quote).toContain('记住导入策略');
        expect(quote).toContain('每次询问');
        expect(quote).toContain('quote_heatmap_import_strategy');
        expect(userPrefs).toContain('quote_heatmap_import_strategy');
    });
});
