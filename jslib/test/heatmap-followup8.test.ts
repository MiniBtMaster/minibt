// 热力图后续 5 项（八期）：筛选芯片 / 批量审计 / 导入偏好 / 上下文预览 / 源状态快捷动作
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const backendApp = [
    readFileSync('../minibt/desk/app.py', 'utf8'),
    readFileSync('../minibt/desk/commands_ops.py', 'utf8'),
    readFileSync('../minibt/desk/commands_alert.py', 'utf8'),
].join('\n');
const commandsQuote = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（八期）', () => {
    it('规则筛选状态栏芯片可高亮 / 一键清除', () => {
        expect(quote).toContain('heatmapRuleChip');
        expect(quote).toContain('_syncHeatmapRuleChip');
        expect(quote).toContain('仅看：');
        expect(quote).toContain("chip.classList.toggle('on', active)");
        expect(quote).toContain('点击清除规则来源筛选');
        expect(quote).toContain('this._clearHeatmapRuleFilters()');
    });

    it('批量修改 / 撤销 / 重做写入 alert_log 审计摘要', () => {
        expect(backendApp).toContain('_record_batch_audit');
        expect(backendApp).toContain('_alert_batch_diff');
        expect(backendApp).toContain("'audit': True");
        expect(backendApp).toContain("'batch_edit'");
        expect(backendApp).toContain("'batch_undo'");
        expect(backendApp).toContain("'batch_redo'");
        expect(backendApp).toContain("'changes': list(changes)");
        expect(sideRail).toContain('isAudit');
        expect(sideRail).toContain('批量操作');
        expect(sideRail).toContain("batch_undo: '撤销'");
        expect(sideRail).toContain("batch_redo: '重做'");
        expect(sideRail).toContain('item.summary');
        expect(sideRail).toContain("'audit'");
    });

    it('导入预检记住上次勾选组合', () => {
        expect(quote).toContain('heatmapImportPrefs');
        expect(quote).toContain('_rememberImportPrefs');
        expect(quote).toContain('quote_heatmap_import_prefs');
        expect(quote).toContain('this.heatmapImportPrefs.views');
        expect(quote).toContain('this.heatmapImportPrefs.templates');
        expect(quote).toContain('this.heatmapImportPrefs.strategy');
        expect(userPrefs).toContain("'quote_heatmap_import_prefs'");
    });

    it('模板策略 + 上下文应用前弹出差异摘要', () => {
        expect(quote).toContain('_snapshotTemplateContextDiff');
        expect(quote).toContain('_confirmSnapshotTemplateContext');
        expect(quote).toContain('将修改 ${diffs.length} 项上下文');
        expect(quote).toContain('确认应用（策略 + 上下文）');
        expect(quote).toContain('diff.from');
        expect(quote).toContain('diff.to');
        expect(quote).toContain('this._confirmSnapshotTemplateContext(');
    });

    it('源状态菜单支持立即探测 / 全部重置冷却并显示最近探测', () => {
        expect(quote).toContain('_probeEastmoneyNow');
        expect(quote).toContain('立即探测东财');
        expect(quote).toContain('全部重置冷却');
        expect(quote).toContain('东财最近探测');
        expect(quote).toContain('lastProbeLabel');
        expect(quote).toContain('probe = false');
        expect(quote).toContain('this._refreshHeatmapSources');
        expect(app).toContain('probe: probe === true');
        expect(commandsQuote).toContain('probe_force');
        expect(commandsQuote).toContain('force_probe_eastmoney');
        expect(commandsQuote).toContain("raw_market in ('CN', 'HK', 'US')");
        expect(heatmap).toContain('def force_probe_eastmoney');
        expect(heatmap).toContain('忽略冷却');
    });
});
