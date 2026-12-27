// 热力图下一步 6 项护栏：批量 / 双向记忆 / 预警筛选 / 区间预警 / 快照 / 推荐源
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const screener = readFileSync('src/desk/screener-page.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const css = readFileSync('src/desk/desk.css', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const commands = readFileSync('../minibt/desk/commands_quote.py', 'utf8');

describe('热力图下一步 6 项', () => {
    it('批量操作：取消自选 / 从分组移除 / 下破预警', () => {
        expect(quote).toContain('onBatchUnfavorite');
        expect(quote).toContain('onBatchRemoveGroup');
        expect(quote).toContain('批量 -5% 下破预警');
        expect(app).toContain('removeFromGroup');
    });

    it('筛选器与热力图双向记忆：已有页面也能重跑', () => {
        expect(screener).toContain('autorun?: boolean');
        expect(screener).toContain('if (filter?.autorun) this._run()');
        expect(screener).toContain('autoBackfillSpec');
        expect(app).toContain('rerunScreener(spec');
        expect(app).toContain('openScreener({spec, autorun: true})');
        expect(quote).toContain('onRerunScreener');
        expect(quote).toContain('heatmapScreenerSpec');
    });

    it('预警中心高级筛选：标的 / 状态 / 时间范围', () => {
        expect(workspace).toContain('data-alert-query');
        expect(workspace).toContain('data-alert-status');
        expect(workspace).toContain('data-alert-time');
        expect(workspace).toContain('_matchesAdvanced');
        expect(workspace).toContain("['today', '今天']");
        expect(css).toContain('.desk-alert-adv');
    });

    it('区间变化预警：后端阈值 + 前端控件 + 推送顺序', () => {
        expect(commands).toContain('delta_alert_pct');
        expect(commands).toContain('delta_amount_ratio');
        expect(commands).toContain('区间放量');
        expect(commands).toContain('分异动');
        // 先算区间变化行，再通知预警
        const rowsAt = commands.indexOf('rows_for_groups = _heatmap.apply_intraday_delta');
        const notifyAt = commands.indexOf('self._heatmap_notify_rows(');
        expect(rowsAt).toBeGreaterThan(0);
        expect(notifyAt).toBeGreaterThan(rowsAt);
        expect(quote).toContain('delta_alert_pct');
        expect(quote).toContain('delta_amount_ratio');
        expect(quote).toContain('区间预警');
        expect(quote).toContain("'放量'");
    });

    it('快照按市场分文件 + 旧快照压缩', () => {
        expect(heatmap).toContain('heatmap_snapshots.');
        expect(heatmap).toContain('_compress_history');
        expect(heatmap).toContain('_SNAP_RECENT');
        expect(heatmap).toContain('def _save_snapshots(force: bool = False');
        expect(heatmap).toContain('enforce: bool = True');
        expect(heatmap).toContain('MINIBT_HEATMAP_SNAPSHOTS');
    });

    it('数据源自动探测：健康统计 + 推荐源', () => {
        expect(heatmap).toContain('def recommended_source');
        expect(heatmap).toContain('ok_count');
        expect(heatmap).toContain('avg_latency_ms');
        expect(commands).toContain("meta['recommended']");
        expect(quote).toContain('heatmapRecommended');
        expect(quote).toContain('当前推荐源');
    });
});
