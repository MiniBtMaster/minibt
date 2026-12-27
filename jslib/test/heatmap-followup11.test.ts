// 热力图后续 5 项（十一期）：审计导出范围 / 撤销栈清理 / 通知开关 / 冲突逐项 / 规则精确筛选
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const sideRail = readFileSync('src/desk/chart-side-rail.ts', 'utf8');
const shared = readFileSync('src/desk/chart-page-shared.ts', 'utf8');
const commandsExport = readFileSync('../minibt/desk/commands_export.py', 'utf8');
const commandsQuote = readFileSync('../minibt/desk/commands_quote.py', 'utf8');
const userPrefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');

describe('热力图后续 5 项（十一期）', () => {
    it('审计导出按范围选择并可自动打开文件夹', () => {
        expect(sideRail).toContain('_showAuditExportMenu');
        expect(sideRail).toContain('导出范围（会记住上次选择）');
        expect(sideRail).toContain('最近 1 小时');
        expect(sideRail).toContain('自定义时间范围');
        expect(sideRail).toContain('导出 CSV（');
        expect(sideRail).toContain('导出后打开文件夹');
        expect(sideRail).toContain('auditExportOpenFolder');
        expect(sideRail).toContain('AUDIT_OPEN_FOLDER_KEY');
        expect(sideRail).toContain('this.auditExportOpenFolder);');
        expect(shared).toContain('open_folder: openFolder === true');
        expect(commandsExport).toContain("payload.get('open_folder')");
        expect(commandsExport).toContain('_open_path(folder)');
    });

    it('模板撤销栈支持清空并在删除模板时剔除', () => {
        expect(quote).toContain('_clearTemplateUndoStack');
        expect(quote).toContain('清空模板撤销栈');
        expect(quote).toContain('templateId');
        expect(quote).toContain('item.templateId !== id');
        expect(quote).toContain('_persistTemplateUndo');
        expect(quote).toContain('已清空模板撤销栈');
    });

    it('探测失败桌面通知开关持久化', () => {
        expect(quote).toContain('heatmapProbeNotify');
        expect(quote).toContain('探测失败桌面通知');
        expect(quote).toContain('quote_heatmap_probe_notify');
        expect(quote).toContain('heatmapProbeNotifyMode === \'off\'');
        expect(userPrefs).toContain("'quote_heatmap_probe_notify'");
    });

    it('冲突预检支持逐项覆盖 / 保留', () => {
        expect(quote).toContain('conflictChoices');
        expect(quote).toContain('_previewViewKey');
        expect(quote).toContain('跟随全局策略');
        expect(quote).toContain('逐项选择该冲突视图的处理方式');
        expect(quote).toContain('覆盖同名');
        expect(quote).toContain('保留两者（自动重命名）');
        expect(quote).toContain('effectiveStrategy');
        expect(quote).toContain('conflictChoices: Record<string,');
        expect(quote).toContain('preview.conflictChoices');
    });

    it('规则审计精确到规则 key 并只显示命中标的', () => {
        expect(quote).toContain('heatmapRuleKeyFilter');
        expect(quote).toContain('仅看规则：');
        expect(quote).toContain('ruleKeyFilter: this.heatmapRuleKeyFilter');
        expect(quote).toContain('state.ruleKeyFilter');
        expect(quote).toContain("String(info.key || '') === keyFilter.key");
        expect(quote).toContain('已只看规则：');
        expect(commandsQuote).toContain('delta_rule_map');
        expect(commandsQuote).toContain("'source': source, 'key': source_key");
        expect(app).toContain('onOpenHeatmapRule: (rule) =>');
    });
});
