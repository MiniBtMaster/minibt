// 热力图后续 5 项（二十六期）：Python 重构护栏 / aux-symbol 拆包 /
// 规则导入前后缀+撤销历史+CSV / 预取命中率闭环 / 导出失效记录清理
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';
import { buildExportHistoryItems } from '../src/desk/export-history';

const read = (p: string): string => readFileSync(p, 'utf8');
const quote = read('src/desk/quote-page.ts');
const sideRail = read('src/desk/chart-side-rail.ts');
const shared = read('src/desk/chart-page-shared.ts');
const appTs = read('src/desk/app.ts');
const exportHistory = read('src/desk/export-history.ts');
const settingsPage = read('src/desk/settings-page.ts');
const settingsDict = read('src/desk/i18n/settings-dict.ts');
const clientPerf = read('src/desk/client-perf.ts');
const auxBundle = read('src/desk/aux-pages-bundle.ts');
const auxSymbolBundle = read('src/desk/aux-symbol-bundle.ts');
const rollup = read('rollup.config.mjs');
const postbuild = read('scripts/postbuild.mjs');
const routeBudget = read('scripts/check-route-budget.mjs');
const ci = readFileSync('../.github/workflows/ci.yml', 'utf8');
const commandsExport = readFileSync(
    '../minibt/desk/commands_export.py', 'utf8');
const commandsUi = readFileSync(
    '../minibt/desk/commands_ui.py', 'utf8');
const guard = readFileSync(
    '../tests/test_minibt_desk_refactor_guard.py', 'utf8');

describe('热力图后续 5 项（二十六期）', () => {
    it('Python 重构护栏：self._xxx 扫描 + TYPE_CHECKING 运行时检查 + F811', () => {
        expect(guard).toContain('self\\.(_[A-Za-z0-9_]+)\\s*\\(');
        expect(guard).toContain('test_type_checking_imports_not_used_at_runtime');
        expect(guard).toContain('_runtime_name_uses');
        expect(ci).toContain('ruff check --select F811,F821,F841 minibt/desk');
    });

    it('aux 拆包：SymbolInfoPage 独立懒加载 + route-budget CI 警告注解', () => {
        expect(auxBundle).not.toContain("export { SymbolInfoPage }");
        expect(auxSymbolBundle).toContain('SymbolInfoPage');
        expect(rollup).toContain('aux-symbol-bundle.ts');
        expect(rollup).toContain('DeskAuxSymbolBundle');
        expect(postbuild).toContain("'desk-aux-symbol.js'");
        expect(routeBudget).toContain("'desk-aux-symbol.js': 45");
        expect(appTs).toContain('_withAuxSymbol');
        expect(appTs).toContain('desk-aux-symbol.js');
        expect(routeBudget).toContain('::warning::');
        expect(routeBudget).toContain('GITHUB_ACTIONS');
    });

    it('规则管理：导入重命名前后缀 / 3 步撤销历史 / 命中 CSV 导出', () => {
        expect(quote).toContain('desk-rule-import-rename');
        expect(quote).toContain('renamePrefix');
        expect(quote).toContain('renameSuffix');
        expect(quote).toContain("prefix: renamePrefix, suffix: renameSuffix");
        expect(quote).toContain('desk-rule-batch-undo-history');
        expect(quote).toContain('desk-rule-batch-undo-entry');
        expect(quote).toContain('_undoRemovedDeltaRules');
        expect(quote).toContain('导出规则命中 CSV');
        expect(quote).toContain('_exportDeltaRuleMetaCsv');
        expect(quote).toContain('heatmap-rule-hits-');
    });

    it('预取命中率闭环：跨 chunk 共享 / 设置页展示 / 后端存储', () => {
        expect(clientPerf).toContain('prefetchState');
        expect(clientPerf).toContain('__deskPrefetchState');
        expect(clientPerf).toContain('__deskPrefetchStats');
        expect(settingsPage).toContain('懒加载预取命中率');
        expect(settingsPage).toContain('__deskPrefetchStats');
        expect(settingsDict).toContain("'懒加载预取命中率'");
        expect(commandsUi).toContain("'prefetch': dict(payload.get('prefetch')");
        expect(appTs).toContain("prefetchPageBundle('desk-aux-symbol.js')");
    });

    it('导出失效记录闭环：后端 stale / missing_only + 菜单清理与重导 + 单测', () => {
        expect(commandsExport).toContain('_exports_payload');
        expect(commandsExport).toContain("payload.get('missing_only')");
        expect(commandsExport).toContain("'stale'");
        expect(commandsExport).toContain('已清理 ');
        expect(sideRail).toContain('重新导出全部缺失文件');
        expect(sideRail).toContain('清理失效导出记录');
        expect(sideRail).toContain('onRemoveMissingExports');
        expect(shared).toContain("'export_remove', { missing_only: true }");
        expect(exportHistory).toContain('buildExportHistoryItems');
        expect(exportHistory).toContain('onRemoveMissing');
        expect(appTs).toContain('onExportRemoveMissing');

        let removed = 0;
        const menu = buildExportHistoryItems([
            {
                path: '/exports/old.csv', name: 'old.csv',
                format: 'csv', rows: 2, exists: false,
            },
            {
                path: '/exports/new.csv', name: 'new.csv',
                format: 'csv', rows: 5, exists: true, size: 2048,
            },
        ], {
            onOpen: () => {},
            onDelete: () => {},
            onClear: () => {},
            onRemoveMissing: () => { removed += 1; },
        });
        expect(menu[0].label).toContain('文件缺失');
        expect(menu[1].label).toContain('2.0KB');
        const clean = menu.find((item) =>
            item.label.includes('清理失效记录（1）'));
        expect(clean).toBeTruthy();
        clean?.run?.();
        expect(removed).toBe(1);
    });
});
