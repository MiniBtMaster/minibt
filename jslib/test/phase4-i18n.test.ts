/**
 * Phase 4：图表共用层（chart core / 右侧栏 / 右键菜单 / 设置与布局弹窗 /
 * 指标 / 回放 / 交易共用控件）中英双语覆盖 ✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { translateUiText } from '../src/desk/ui-i18n';
import { CHART_EN, chartT } from '../src/desk/i18n/chart-dict';
import { setLazyEnDict } from '../src/desk/i18n/en-dict-global';
import { ct, ctf } from '../src/desk/chart-text-i18n';

const CJK = /[\u4e00-\u9fff]/;
const DESK = resolve(__dirname, '..', 'src', 'desk');

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(name: string): string {
    return readFileSync(resolve(DESK, name), 'utf8');
}

const realTranslate = (globalThis as unknown as {
    __deskUiI18nTranslate?: (text: string) => string;
}).__deskUiI18nTranslate;

afterEach(() => {
    (globalThis as unknown as { __deskUiI18nTranslate?: unknown })
        .__deskUiI18nTranslate = realTranslate;
    setLazyEnDict('chart', {});
    setAppLanguage('zh');
});

describe('Phase 4：图表共用层词典完整性与辅助函数 ✓', () => {
    it('CHART_EN 规模合理，en 值非空、无中文残留、占位符与 key 一致', () => {
        expect(Object.keys(CHART_EN).length).toBeGreaterThan(1200);
        const issues: string[] = [];
        for (const [key, value] of Object.entries(CHART_EN)) {
            if (!value.trim()) issues.push(`empty: ${key}`);
            if (CJK.test(value)) {
                issues.push(`CJK leak: ${JSON.stringify(key)} → ${JSON.stringify(value)}`);
            }
            const a = placeholders(key).join(',');
            const b = placeholders(value).join(',');
            if (a !== b) {
                issues.push(`placeholders: ${JSON.stringify(key)} [${a}] → [${b}]`);
            }
        }
        expect(issues).toEqual([]);
    });

    it('en：所有 CHART_EN 静态词条经 translateUiText 输出英文；zh 保持中文', () => {
        registerUiEnBundle(CHART_EN);
        setAppLanguage('en');
        const untranslated: string[] = [];
        for (const key of Object.keys(CHART_EN)) {
            if (key.includes('{')) continue;
            const out = translateUiText(key);
            if (out === key || CJK.test(out)) {
                untranslated.push(`${JSON.stringify(key)} → ${JSON.stringify(out)}`);
            }
        }
        expect(untranslated).toEqual([]);
        setAppLanguage('zh');
        expect(translateUiText('图表设置')).toBe('图表设置');
        expect(translateUiText('已同步 12')).toBe('已同步 12');
    });

    it('en：模板词条与运行期拼接字符串正确翻译（含捕获词翻译）', () => {
        registerUiEnBundle(CHART_EN);
        setAppLanguage('en');
        expect(translateUiText('已同步 12')).toBe('Synced 12');
        expect(translateUiText('确认 rb2601 买开 1 手 @ 3200，并创建 OCO 止损 3150 / 目标 3300, 3400？'))
            .toBe('Confirm rb2601 Buy to open 1 lots @ 3200, create OCO stop-loss 3150 / target 3300, 3400?');
        expect(translateUiText('✓ 新价格坐标蜡烛图'))
            .toBe('✓ New price-scale candlestick chart');
        expect(translateUiText('新价格坐标蜡烛图'))
            .toBe('New price-scale candlestick chart');
        expect(translateUiText('删除分组「我的自选」？'))
            .toBe('Delete group "我的自选"?');
        expect(translateUiText('· 入场 3200 · 止损 3150'))
            .toBe('· Entry 3200 · Stop-loss 3150');
        expect(translateUiText('已保存本地收藏设置：周期 60 秒 ·'))
            .toBe('Local favorites settings saved: Interval 60 seconds ·');
        expect(translateUiText('平 多头 3 手')).toBe('Close Long 3 lots');
        expect(translateUiText('平 空头 3 手')).toBe('Close Short 3 lots');
    });

    it('chartT / ct / ctf：中英填参与原生对话框模板 ✓', () => {
        registerUiEnBundle(CHART_EN);
        // 英文词典改为懒加载 chunk 注入共享全局 → 测试里手工注入 ✓
        setLazyEnDict('chart', CHART_EN);
        (globalThis as unknown as { __deskUiI18nTranslate?: unknown })
            .__deskUiI18nTranslate = translateUiText;
        setAppLanguage('en');
        expect(chartT('已同步 {v1}', { v1: 3 })).toBe('Synced 3');
        expect(chartT('确认 {v1} {v2} {v3} 手 @ {v4}，并创建 OCO 止损 {v5} / 目标 {v6}？', {
            v1: 'rb2601', v2: chartT('买开'), v3: 1, v4: 3200, v5: 3150, v6: '3300',
        })).toBe('Confirm rb2601 Buy to open 1 lots @ 3200, create OCO stop-loss 3150 / target 3300?');
        expect(ct('卖开')).toBe('Sell to open');
        expect(ctf('平 {v1} {v2} 手', { v1: 'long', v2: 2 }))
            .toBe('Close long 2 lots');
        expect(ctf('【实盘】{v1} 确认执行？', { v1: 'Close long 2 lots' }))
            .toBe('[Live Trading] Close long 2 lots Confirm execution?');
        expect(ctf('删除分组「{v1}」？', { v1: '我的自选' }))
            .toBe('Delete group "我的自选"?');

        setAppLanguage('zh');
        expect(chartT('已同步 {v1}', { v1: 3 })).toBe('已同步 3');
        expect(ct('卖开')).toBe('卖开');
        expect(ctf('删除分组「{v1}」？', { v1: '我的自选' }))
            .toBe('删除分组「我的自选」？');
    });
});

describe('Phase 4：图表共用层接线与源码护栏 ✓', () => {
    it('chart core 注册 CHART_EN 并导出 chartT；chart-text-i18n 提供 ctf', () => {
        // ★ 词典注册已拆到懒加载包 `desk-chart-en.js`（仅英文界面加载）✓
        const enBundle = readSource('chart-en-bundle.ts');
        expect(enBundle).toContain("from './i18n/chart-dict'");
        expect(enBundle).toContain('registerUiEnBundle(CHART_EN)');
        expect(enBundle).toContain("setLazyEnDict('chart', CHART_EN)");
        const core = readSource('chart-common-bundle.ts');
        expect(core).not.toContain('registerUiEnBundle(CHART_EN)');
        expect(readSource('chart-loader.ts')).toContain('ensureChartEnDict()');
        expect(readSource('local-chart-loader.ts')).toContain('ensureChartEnDict()');
        expect(readSource('chart-common.ts')).toContain("export { chartT } from './i18n/chart-dict'");
        expect(readSource('chart-text-i18n.ts')).toContain('export function ctf');
    });

    it('原生 confirm / prompt 文案已接入 ct / ctf 翻译', () => {
        const shared = readSource('chart-page-shared.ts');
        expect(shared).toContain("ct('跳转到日期 / 时间");
        expect(shared).toContain("ct('跳转到区间");
        expect(shared).toContain("window.confirm(ct(\n                runMode === 'optimize' ? '保存策略并打开优化？' : '保存策略并打开回测？'))");
        expect(shared).toContain("ctf(\n                '确认 {v1} {v2} {v3} 手 @ {v4}，并创建 OCO 止损 {v5} / 目标 {v6}？'");
        const rail = readSource('chart-side-rail.ts');
        expect(rail).toContain("ct('分组名称')");
        expect(rail).toContain("ctf('删除分组「{v1}」？', { v1: section.label })");
        expect(rail).toContain("ct('新建自选分组名称')");
        const dock = readSource('account-dock.ts');
        expect(dock).toContain("ctf('【实盘】{v1} 确认执行？', { v1: ct(text) })");
        expect(dock).toContain("ctf('平 {v1} {v2} 手'");
        expect(dock).toContain("ctf('反手 {v1} {v2} 手'");
        const groups = readSource('watch-groups.ts');
        expect(groups).toContain("ctf('删除分组「{v1}」？ （分组里的标的会一起从该分组移除，'");
    });

    it('3D 视图坐标轴紧凑数字按语言输出（en K/M/B，zh 万/亿）', () => {
        const src = readSource('chart3d.ts');
        expect(src).toContain("getAppLanguage() === 'en'");
        expect(src).toContain('toFixed(1)}B');
        expect(src).toContain('toFixed(1)}M');
        expect(src).toContain('toFixed(1)}K');
    });

    it('Phase 4 共用层主要文件未残留未接入的 window.alert / confirm / prompt 中文直出', () => {
        const files = ['chart-page-shared.ts', 'chart-side-rail.ts', 'account-dock.ts', 'watch-groups.ts'];
        const bad: string[] = [];
        for (const file of files) {
            const src = readSource(file);
            const lines = src.split('\n');
            lines.forEach((line, index) => {
                if (!/window\.(confirm|prompt|alert)\s*\(/.test(line)) return;
                // 同一行或后续 2 行必须出现 ct / ctf / chartT 或变量（已翻译变量）
                const block = lines.slice(index, index + 4).join('\n');
                if (/window\.(confirm|prompt|alert)\s*\(\s*[`'"]/.test(block)
                    && !/\b(ct|ctf|chartT)\s*\(/.test(block)) {
                    bad.push(`${file}:${index + 1}: ${line.trim()}`);
                }
            });
        }
        expect(bad).toEqual([]);
    });
});