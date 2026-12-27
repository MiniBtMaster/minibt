// 热力图后续 5 项（十七期）：体积懒加载 / 规则闭环 / 通知日历 / 冲突预设预览 / 审计联动
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const shared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');
const notifyDnd = readFileSync('src/desk/notify-dnd.ts', 'utf8');
const holidaysData = readFileSync('src/desk/market-holidays-data.ts', 'utf8');
const notifyPy = readFileSync('../minibt/desk/notify.py', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const loader = readFileSync('src/desk/module-panel-loader.ts', 'utf8');

describe('热力图后续 5 项（十七期）', () => {
    it('模块面板拆为懒加载 chunk 并给预算脚本加 95% 预警', () => {
        expect(app).toContain('loadModulePanelBundle');
        expect(app).toContain('cachedPageBundle<ModulePanelBundle>');
        expect(app).toContain("prefetchPageBundle('desk-module-panel.js')");
        expect(app).toContain('_openModulePanelOverlay');
        expect(app).toContain('_openModulePanelTabWith');
        expect(loader).toContain('desk-module-panel.js');
        expect(loader).toContain('DeskModulePanelBundle');
        expect(rollup).toContain('desk-module-panel.js');
        expect(rollup).toContain('DeskModulePanelBundle');
        expect(postbuild).toContain("'desk-module-panel.js'");
        expect(postbuild).toContain("'desk-module-panel.js': 40");
        expect(postbuild).toContain('limit * 0.95');
        expect(postbuild).toContain('NEAR');
    });

    it('规则交互闭环：命令面板入口与规则面板批量清理', () => {
        expect(quote).toContain('toggleOnlyHeatmapRule');
        expect(quote).toContain('toggleHighlightHeatmapRule');
        expect(quote).toContain('clearHeatmapRuleHighlightAll');
        expect(quote).toContain('_currentHeatmapRuleContext');
        expect(quote).toContain('清除规则高亮（');
        expect(quote).toContain('清除筛选与高亮');
        expect(app).toContain('热力图：只看规则');
        expect(app).toContain('热力图：高亮同规则标的');
        expect(app).toContain('热力图：清除规则高亮');
        expect(app).toContain('toggleOnlyHeatmapRule');
        expect(app).toContain('toggleHighlightHeatmapRule');
        expect(app).toContain('clearHeatmapRuleHighlightAll');
    });

    it('通知日历含节假日 / 美股夏令时，状态图标同步且趋势有占比条与明细', () => {
        expect(notifyDnd).toContain('MARKET_HOLIDAYS');
        expect(notifyDnd).toContain('usDstActive');
        expect(notifyDnd).toContain('nthSunday');
        expect(notifyDnd).toContain('marketTradingActive');
        expect(notifyDnd).toContain('notifyDndActive');
        expect(holidaysData).toContain('"2026-10-01"');
        expect(quote).toContain("from './notify-dnd'");
        expect(quote).toContain('setNotifyDndBadge');
        expect(quote).toContain('通知●');
        expect(quote).toContain('近 7 天摘要');
        expect(quote).toContain("'▰'.repeat(filled)");
        expect(quote).toContain('点击查看当日发送明细');
        expect(app).toContain('_syncChartNotifyDnd');
        expect(app).toContain('notifyDndActive');
        expect(sideRail).toContain('setNotifyDnd');
        expect(notifyPy).toContain('_MARKET_HOLIDAYS');
        expect(notifyPy).toContain('_us_dst_active');
        expect(notifyPy).toContain('nth_sunday');
    });

    it('冲突预设导入预览、恢复内置示例、排序与合并策略随备份导出', () => {
        expect(quote).toContain('_showConflictPresetImportPreview');
        expect(quote).toContain('导入冲突预设（');
        expect(quote).toContain('合并策略：');
        expect(quote).toContain('新增：');
        expect(quote).toContain('覆盖：');
        expect(quote).toContain('重命名：');
        expect(quote).toContain('跳过：');
        expect(quote).toContain('恢复全部内置示例');
        expect(quote).toContain('_restoreBuiltinConflictPresets');
        expect(quote).toContain('_moveConflictPreset');
        expect(quote).toContain('上移预设');
        expect(quote).toContain('下移预设');
        expect(quote).toContain('置底预设');
        expect(quote).toContain('conflict_preset_merge');
        expect(quote).toContain('record.conflict_preset_merge');
    });

    it('审计导出列方案 / 预览搜索与侧栏复制摘要', () => {
        expect(sideRail).toContain('_auditColumnPresetLabel');
        expect(sideRail).toContain('简洁列（时间/类型/摘要）');
        expect(sideRail).toContain('完整列（全部 6 列）');
        expect(sideRail).toContain('_setAuditColumns');
        expect(sideRail).toContain('_promptAuditPreviewQuery');
        expect(sideRail).toContain('预览搜索…');
        expect(sideRail).toContain('_auditRowMatchesQuery');
        expect(sideRail).toContain('匹配 ${previewSource.length}');
        expect(sideRail).toContain('复制摘要');
        expect(sideRail).toContain('onCopyText');
        expect(sideRail).toContain('已复制审计摘要');
        expect(shared).toContain("'clipboard_set', { text }");
    });
});
