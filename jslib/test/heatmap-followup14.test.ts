// 热力图后续 5 项（十四期）：高亮清理 / 通知增强 / 冲突预设补全 / 审计导出体验 / 双向深链
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（十四期）', () => {
    it('规则高亮提供独立清除 chip 并与筛选切换联动', () => {
        expect(quote).toContain('heatmapRuleHighlightChip');
        expect(quote).toContain('已高亮 ${count} 个标的 ✕');
        expect(quote).toContain('_clearHeatmapRuleHighlight');
        expect(quote).toContain('已清除规则高亮');
        expect(quote).toContain('this.heatmapRuleMarked.clear()');
        expect(quote).toContain('this._applyHeatmapMarks()');
    });

    it('通知中心支持免打扰时段 / 节流合并 / 发送记录持久化', () => {
        expect(quote).toContain('NOTIFY_HISTORY_KEY');
        expect(quote).toContain('minibt.desk.notifyHistory');
        expect(quote).toContain('loadNotifyHistory');
        expect(quote).toContain('_persistNotifyHistory');
        expect(quote).toContain('NOTIFY_THROTTLE_MS = 60_000');
        expect(quote).toContain('_inNotifyDnd');
        expect(quote).toContain('_persistNotifyDnd');
        expect(quote).toContain('免打扰时段');
        expect(quote).toContain('NOTIFY_DND_START_OPTIONS');
        expect(quote).toContain('节流统计');
        expect(quote).toContain('已合并');
        expect(quote).toContain('清空本地发送记录');
        expect(quote).toContain('quote_heatmap_notify_dnd');
        expect(userPrefs).toContain("'quote_heatmap_notify_dnd'");
    });

    it('冲突预设随备份导出导入并支持重命名与规则排序', () => {
        expect(quote).toContain('conflict_presets: this.heatmapConflictPresets.map');
        expect(quote).toContain('record.conflict_presets');
        expect(quote).toContain('个冲突预设');
        expect(quote).toContain('_conflictPresetMenuItems');
        expect(quote).toContain('_renameConflictPreset');
        expect(quote).toContain('重命名预设');
        expect(quote).toContain('_moveConflictRule');
        expect(quote).toContain('上移');
        expect(quote).toContain('下移');
        expect(quote).toContain('_deleteConflictRule');
        expect(quote).toContain('删除规则');
        expect(quote).toContain('_applyConflictPresetChoices');
        // 全局策略为空分支的冲突菜单也接入了预设入口
        expect(quote.split('_conflictPresetMenuItems(').length - 1)
            .toBeGreaterThanOrEqual(3);
        expect(quote).toContain(
            '() => this._showImportConflictMenu(incoming, skipped,');
    });

    it('审计导出提供近 7 个交易日、类型统计与预览', () => {
        expect(sideRail).toContain("'week7'");
        expect(sideRail).toContain('近 7 个交易日');
        expect(sideRail).toContain('_auditKindLabel');
        expect(sideRail).toContain('按操作类型统计');
        expect(sideRail).toContain('导出预览');
        expect(sideRail).toContain('范围统计');
        expect(sideRail).toContain('day !== 0 && day !== 6');
        expect(sideRail).toContain('_isAuditLogItem');
    });

    it('规则审计支持只看该规则及侧栏上下条导航与回到热力图', () => {
        expect(quote).toContain('只看该规则');
        expect(quote).toContain('applyRuleFilterFromAudit');
        expect(quote).toContain("market: 'market'");
        expect(sideRail).toContain('alertLogKeyListener');
        expect(sideRail).toContain('stepAuditLog');
        expect(sideRail).toContain("event.key !== 'ArrowUp'");
        expect(sideRail).toContain('回到热力图');
        expect(sideRail).toContain('_scrollToAuditHighlight');
    });
});
