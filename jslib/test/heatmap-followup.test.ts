// 热力图后续 5 项护栏：开收盘静默 / 预警批量 / 热力图视图 / 源历史 / 快照清理
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const css = readFileSync('src/desk/desk.css', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const commands = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const prefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');
const alertCommands = readFileSync('../minibt/desk/commands_alert.py', 'utf8');

describe('热力图后续 5 项', () => {
    it('区间预警：开盘 / 收盘静默设置', () => {
        expect(heatmap).toContain('def market_quiet_reason');
        expect(heatmap).toContain('_MARKET_SESSIONS');
        expect(commands).toContain('alert_quiet');
        expect(commands).toContain('quiet_minutes');
        expect(commands).toContain("meta['quiet']");
        expect(quote).toContain('alert_quiet');
        expect(quote).toContain("'静默'");
        expect(quote).toContain('heatmapAlertQuiet');
    });

    it('预警中心：勾选批量删除 / 清空筛选结果 / 导出 CSV', () => {
        expect(workspace).toContain('data-alert-check');
        expect(workspace).toContain('data-alert-check-all');
        expect(workspace).toContain('data-alert-drop-selected');
        expect(workspace).toContain('data-alert-clear-filtered');
        expect(workspace).toContain('data-alert-export');
        expect(workspace).toContain('_dropSelected');
        expect(workspace).toContain('_clearFiltered');
        expect(workspace).toContain('_exportFiltered');
        expect(css).toContain('.desk-alert-batch');
        expect(css).toContain('.desk-alert-check');
        expect(app).toContain('onDropMany');
        expect(heatmap).toBeTruthy();
    });

    it('预警批量删除后端支持 ids', () => {
        expect(alertCommands).toContain("payload.get('ids')");
        expect(alertCommands).toContain('已批量删除');
    });

    it('热力图视图模板：筛选条件 + 分组 / 配色 / 区间设置', () => {
        expect(prefs).toContain('quote_heatmap_views');
        expect(quote).toContain('onHeatmapViewsChange');
        expect(quote).toContain('_showHeatmapViews');
        expect(quote).toContain('_saveHeatmapView');
        expect(quote).toContain('_applyHeatmapView');
        expect(quote).toContain('保存当前视图');
        expect(quote).toContain('quote_heatmap_views');
        expect(app).toContain("key: 'quote_heatmap_views'");
    });

    it('数据源健康历史与延迟趋势', () => {
        expect(heatmap).toContain("'history'");
        expect(heatmap).toContain('_HISTORY_LIMIT');
        expect(heatmap).toContain('滞后');
        expect(quote).toContain('_latencySparkline');
        expect(quote).toContain('延迟 ${spark}');
    });

    it('快照大小监控与手动清理', () => {
        expect(heatmap).toContain('def snapshot_stats');
        expect(heatmap).toContain('def prune_snapshots');
        expect(heatmap).toContain('def clear_snapshots');
        expect(commands).toContain('snapshot_clear');
        expect(commands).toContain('snapshot_prune');
        expect(quote).toContain('heatmapSnapshots');
        expect(quote).toContain('清理 10 分钟前旧快照');
        expect(quote).toContain('清空全部热力图快照');
    });
});
