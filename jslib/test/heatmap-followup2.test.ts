// 热力图后续 5 项（二期）：预警动作手数 / 视图校验分享 / 超限提示 / 冷却可视化 / 分组行业规则
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const css = readFileSync('src/desk/desk.css', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const commands = readFileSync('../minibt/desk/commands_quote.py', 'utf8');

describe('热力图后续 5 项（二期）', () => {
    it('预警编辑复用 AlertDialog（动作 / 手数完整编辑）', () => {
        expect(workspace).toContain("from '../panels/alert-dialog'");
        expect(workspace).toContain('_ensureAlertDialog');
        expect(workspace).toContain('_openEditDialog');
        expect(workspace).toContain('new AlertDialog(');
        expect(workspace).toContain('dialog.setAlert(');
        expect(workspace).toContain('dialog.setEditing(true)');
        expect(workspace).toContain('onCreateCallback');
        expect(workspace).toContain('onDeleteCallback');
        expect(workspace).toContain('data-alert-edit');
    });

    it('视图导入校验版本 / 字段容错 + 复制 JSON', () => {
        expect(quote).toContain('_sanitizeImportedView');
        expect(quote).toContain('_viewsExportText');
        expect(quote).toContain("'minibt.heatmap.views'");
        expect(quote).toContain('_copyViewsJson');
        expect(quote).toContain('复制视图 JSON');
        expect(quote).toContain('较新，尝试兼容导入');
        expect(quote).toContain('忽略 ${skipped} 个无效项');
        expect(quote).toContain('JSON.stringify(value).length > maxBytes');
    });

    it('快照超限 / 自动清理提示', () => {
        expect(heatmap).toContain('_SNAPSHOT_LAST_CLEANUP');
        expect(heatmap).toContain("'trimmed'");
        expect(heatmap).toContain("out['last_cleanup'] = cleanup");
        expect(quote).toContain('last_cleanup');
        expect(quote).toContain('快照超限');
        expect(quote).toContain('已自动清理旧快照');
        expect(quote).toContain('已自动清理 ${markets.join');
    });

    it('东财分市场冷却可视化', () => {
        expect(heatmap).toContain("entry['cooldown_total']");
        expect(quote).toContain('_cooldownBar');
        expect(quote).toContain('▰');
        expect(quote).toContain('东财冷却：');
        expect(quote).toContain('分市场冷却');
    });

    it('区间预警按自选分组 / 行业规则', () => {
        expect(heatmap).toContain("item['industry'] = industry");
        expect(commands).toContain('delta_rules');
        expect(commands).toContain('rule_thresholds');
        expect(commands).toContain('has_rules');
        expect(commands).toContain("'favorites'");
        expect(commands).toContain('group_symbol_pair');
        expect(quote).toContain('heatmapDeltaRules');
        expect(quote).toContain('deltaRules');
        expect(quote).toContain('_deltaRuleMenuItems');
        expect(quote).toContain('_setDeltaRule');
        expect(quote).toContain('_removeDeltaRule');
        expect(quote).toContain('_heatmapIndustryOptions');
        expect(quote).toContain('新建分组规则');
        expect(quote).toContain('新建行业规则');
    });
});
