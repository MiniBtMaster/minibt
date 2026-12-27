// 热力图下一步 5 项：预警编辑 / 视图导入导出 / 快照上限 / 按市场冷却 / 分市场阈值
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const workspace = readFileSync('src/desk/workspace-pages.ts', 'utf8');
const css = readFileSync('src/desk/desk.css', 'utf8');
const heatmap = readFileSync('../minibt/desk/quote_heatmap.py', 'utf8');
const commands = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const prefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');
const backendApp = readFileSync('../minibt/desk/app.py', 'utf8');
const alertCommands = readFileSync('../minibt/desk/commands_alert.py', 'utf8');

describe('热力图下一步 5 项', () => {
    it('预警中心：触发时间列 + 价格 / 方向编辑', () => {
        expect(workspace).toContain('desk-alert-time');
        expect(workspace).toContain('data-alert-edit');
        expect(workspace).toContain('_openEditDialog');
        expect(workspace).toContain("'上穿', '下穿', '穿过'");
        expect(css).toContain('.desk-alert-item');
        expect(app).toContain('onUpdate: (id, payload)');
        expect(app).toContain('add_alert');
    });

    it('热力图视图：JSON 导入 / 导出 / 发给 PI', () => {
        expect(quote).toContain('_importHeatmapViews');
        expect(quote).toContain('_importHeatmapViewsText');
        expect(quote).toContain('_exportHeatmapViews');
        expect(quote).toContain('_sendViewsToPi');
        expect(quote).toContain('导入视图 JSON');
        expect(quote).toContain('导出视图 JSON');
        expect(quote).toContain('视图发给 PI');
        expect(quote).toContain('heatmap-views-');
    });

    it('快照总容量上限：设置项 + 超限自动清理最旧市场', () => {
        expect(heatmap).toContain('snapshot_limit_mb');
        expect(heatmap).toContain('snapshot_limit_bytes');
        expect(heatmap).toContain('enforce_snapshot_limit');
        expect(heatmap).toContain('removed_markets');
        expect(heatmap).toContain('quote_heatmap_snapshot_limit_mb');
        expect(prefs).toContain('quote_heatmap_snapshot_limit_mb');
        expect(quote).toContain('_exportHeatmapViews');
        expect(quote).toContain('快照容量上限');
        expect(quote).toContain('onHeatmapSettingChange');
        expect(app).toContain('onHeatmapSettingChange');
        expect(quote).toContain('snap.over_limit');
    });

    it('东财按市场独立冷却 + 可选自动切换推荐源', () => {
        expect(heatmap).toContain('_EM_BLOCKED_UNTIL_BY_MARKET');
        expect(heatmap).toContain('_em_blocked_until');
        expect(heatmap).toContain('cooldown_by_market');
        expect(heatmap).toContain('auto_switch');
        expect(heatmap).toContain('reset_source_cooldown(market');
        expect(commands).toContain('source_auto_switch');
        expect(commands).toContain('reset_market');
        expect(quote).toContain('heatmapSourceAutoSwitch');
        expect(quote).toContain('自动切换推荐源');
        expect(quote).toContain('_resetCooldown');
        expect(app).toContain('quote_heatmap_views');
    });

    it('区间预警分市场阈值（A股 / 港股 / 美股）', () => {
        expect(commands).toContain('delta_alerts');
        expect(commands).toContain('effective_pct');
        expect(quote).toContain('heatmapDeltaAlerts');
        expect(quote).toContain('_showDeltaAlertMenu');
        expect(quote).toContain('_setDeltaThreshold');
        expect(quote).toContain('_currentSourceMarket');
        expect(quote).toContain('市场阈值');
        expect(quote).toContain('A股');
        expect(quote).toContain('港股');
        expect(quote).toContain('美股');
    });

    it('预警编辑后端复用 add_alert（id 更新价格 / 方向）', () => {
        expect(alertCommands).toContain('已修改预警');
        expect(alertCommands).toContain("payload.get('cross')");
    });
});
