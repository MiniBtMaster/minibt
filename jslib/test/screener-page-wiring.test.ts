// S1 筛选器接线护栏：独立页面 + 懒加载 bundle + 行情报价高级筛选入口 ✓
import { readFileSync } from 'node:fs';
import { describe, expect, it } from 'vitest';

const page = readFileSync('src/desk/screener-page.ts', 'utf8');
const app = readFileSync('src/desk/app.ts', 'utf8');
const quote = readFileSync('src/desk/quote-page.ts', 'utf8');
const rollup = readFileSync('rollup.config.mjs', 'utf8');
const postbuild = readFileSync('scripts/postbuild.mjs', 'utf8');
const lazy = readFileSync('src/desk/lazy-page.ts', 'utf8');
const backend = readFileSync('../minibt/desk/app.py', 'utf8')
    + readFileSync('../minibt/desk/commands_export.py', 'utf8');

describe('筛选器页（S1）', () => {
    it('独立页面只发 screener 命令 + 结果表 / 预设 / 导出', () => {
        expect(page).toContain("onCommand('screener'");
        expect(page).toContain('data-scr="run"');
        expect(page).toContain('data-scr="export"');
        expect(page).toContain('data-scr="save-preset"');
        expect(page).toContain('data-scr="delete-preset"');
        expect(page).toContain('scr-universe');
        expect(page).toContain('scr-exchange');
        expect(page).toContain('scr-conditions');
        expect(page).toContain('scr-result');
        expect(page).toContain('data-scr-open');
        expect(page).toContain('applyQuoteFilter');
    });

    it('独立懒加载 bundle + rollup / postbuild / 静态导出', () => {
        const bundle = readFileSync('src/desk/screener-bundle.ts', 'utf8');
        expect(bundle).toContain('DeskScreenerBundle');
        expect(bundle).toContain('ScreenerPage');
        expect(rollup).toContain('screener-bundle.ts');
        expect(rollup).toContain('desk-screener.js');
        expect(rollup).toContain('DeskScreenerBundle');
        expect(postbuild).toContain("'desk-screener.js'");
        expect(backend).toContain("'desk-screener.js'");
        expect(lazy).toContain("'desk-screener.js'");
    });

    it('app.ts 注册页面 / 补丁 / 命令面板 / 菜单', () => {
        expect(app).toContain("const SCREENER_TAB_ID = 'screener:app'");
        expect(app).toContain('openScreener(');
        expect(app).toContain("'desk-screener.js', 'DeskScreenerBundle'");
        expect(app).toContain("case 'screener':");
        expect(app).toContain('筛选器（报价字段条件筛选）');
        expect(app).toContain("label: '筛选器'");
        expect(app).toContain("else if (target === 'screener')");
        expect(app).toContain('onOpenScreener');
    });

    it('行情报价页有高级筛选入口并带入当前范围', () => {
        expect(quote).toContain('高级筛选');
        expect(quote).toContain('onOpenScreener');
        expect(quote).toContain('this.options.onOpenScreener?.({ ...this.filter })');
    });

    it('S2：公式模式 / 历史周期 / 后台进度 / 取消', () => {
        expect(page).toContain('scr-mode');
        expect(page).toContain('scr-formula');
        expect(page).toContain('scr-cycle');
        expect(page).toContain('scr-progress');
        expect(page).toContain('screener_progress');
        expect(page).toContain("action: 'cancel'");
        expect(page).toContain('data-scr-panel="conditions"');
        expect(page).toContain('data-scr-panel="formula"');
        expect(app).toContain("case 'screener_progress'");
    });

    it('S3：脚本模式 / 超时 / 字段目录 / 结果列配置', () => {
        expect(page).toContain('value="script"');
        expect(page).toContain('data-scr-panel="script"');
        expect(page).toContain('scr-script');
        expect(page).toContain('scr-script-timeout');
        expect(page).toContain('scr-columns');
        expect(page).toContain('scr-fields');
        expect(page).toContain('data-scr-column');
        expect(page).toContain('columns: [...this.columns]');
        expect(page).toContain('script_timeout');
        expect(page).toContain('field_groups');
    });
});
