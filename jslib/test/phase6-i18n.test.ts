/**
 * Phase 6：指标/策略库 + 代码编辑器中英双语
 * 词典完整性、选择器/列表页翻译、片段英文化、源码护栏 ✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { translateUiText } from '../src/desk/ui-i18n';
import { I18N_DICTS, t } from '../src/desk/i18n';
import { PICKER_EN, pickerT } from '../src/desk/i18n/picker-dict';
import { TV_EN, tvCount, tvT } from '../src/desk/i18n/tv-dict';
import { SNIPPETS } from '../src/desk/editor-snippets';

const CJK = /[\u4e00-\u9fff]/;
const SRC = resolve(__dirname, '..', 'src');

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(rel: string): string {
    return readFileSync(resolve(SRC, rel), 'utf8');
}

const PANEL = readSource('desk/editor-panel.ts');
const BUNDLE = readSource('desk/editor-bundle.ts');
const TV_PAGE = readSource('desk/tv-page.ts');
const PICKER = readSource('panels/indicator-picker.ts');
const APP = readSource('desk/app.ts');

afterEach(() => {
    setAppLanguage('zh');
});

describe('Phase 6：PICKER_EN / TV_EN 词典完整性 ✓', () => {
    it('词典值非空、无中文残留、占位符与 key 一致', () => {
        expect(Object.keys(PICKER_EN).length).toBeGreaterThan(100);
        expect(Object.keys(TV_EN).length).toBeGreaterThan(30);
        const issues: string[] = [];
        for (const [name, dict] of [['PICKER_EN', PICKER_EN], ['TV_EN', TV_EN]] as const) {
            for (const [key, value] of Object.entries(dict)) {
                if (!value.trim()) issues.push(`empty ${name}: ${key}`);
                if (CJK.test(value)) {
                    issues.push(`CJK leak ${name}: ${JSON.stringify(key)} → ${JSON.stringify(value)}`);
                }
                const a = placeholders(key).join(',');
                const b = placeholders(value).join(',');
                if (a !== b) issues.push(`placeholders ${name}: ${JSON.stringify(key)} [${a}] → [${b}]`);
            }
        }
        expect(issues).toEqual([]);
    });

    it('指标 / 策略目录中文名称与说明全覆盖', () => {
        const samples = [
            'ADX 趋势过滤（ADX>20 且 +DI>-DI 做多）',
            '双均线交叉（金叉做多 / 死叉做空）',
            'RSI 超买超卖（30 下做多 / 70 上做空）',
            '✈ Flash策略 - 动量RSI与EMA交叉结合ATR',
            '✈ 海龟交易策略 - 历经20年验证的有效策略',
            '## OTT — 优化趋势跟踪器',
            '## 吊灯出场指标',
            '动态 Swing 锚定 VWAP',
            '滚动成交量分布（Volume Profile）→ MiniBT BtIndicator',
        ];
        for (const s of samples) {
            expect(PICKER_EN[s], s).toBeTruthy();
        }
        for (const category of [
            '重叠指标', '动量指标', '趋势指标', '波动率', '成交量',
            '统计指标', '周期指标', '表现指标', '蜡烛图', '支撑阻力',
        ]) {
            expect(PICKER_EN[category], category).toBeTruthy();
        }
    });
});

describe('Phase 6：pickerT / tvT 中英切换与模板 ✓', () => {
    it('pickerT：en 翻译静态词条、标签模板与策略标题；zh 保持中文', () => {
        setAppLanguage('en');
        expect(pickerT('主图叠加')).toBe('Main chart overlay');
        expect(pickerT('副图')).toBe('Sub chart');
        expect(pickerT('天勤TA')).toBe('TianQin TA');
        expect(pickerT('ADST · 天勤TA')).toBe('ADST · TianQin TA');
        expect(pickerT('ma · 天勤函数')).toBe('ma · TianQin Func');
        expect(pickerT('ADX 趋势过滤（ADX>20 且 +DI>-DI 做多）'))
            .toBe('ADX Trend Filter (ADX>20 and +DI>-DI long)');
        expect(pickerT('RSI 超买超卖（30 下做多 / 70 上做空）'))
            .toBe('RSI Overbought/Oversold (long below 30 / short above 70)');
        expect(pickerT('个人')).toBe('Personal');
        expect(pickerT('共 {v1} 个指标', { v1: 42 })).toBe('42 indicators');
        expect(pickerT('{v1}：本分区 {v2} 个指标', { v1: 'All', v2: 3 }))
            .toBe('All: 3 indicators in this section');
        expect(pickerT('（已按「{v1}」筛选，隐藏 {v2} 个 — 看不到想要的指标就点「全部 {v3}」）', {
            v1: 'Main chart overlay', v2: 2, v3: 10,
        })).toBe('(Filtered by "Main chart overlay", 2 hidden — click "All 10" if you cannot find an indicator)');

        setAppLanguage('zh');
        expect(pickerT('主图叠加')).toBe('主图叠加');
        expect(pickerT('ADX 趋势过滤（ADX>20 且 +DI>-DI 做多）'))
            .toBe('ADX 趋势过滤（ADX>20 且 +DI>-DI 做多）');
        expect(pickerT('共 {v1} 个指标', { v1: 42 })).toBe('共 42 个指标');
    });

    it('tvT：en 翻译列表面板、分组下拉、分页；zh 保持中文', () => {
        setAppLanguage('en');
        expect(tvT('指标和策略')).toBe('Indicators & Strategies');
        expect(tvT('全部分组（{v1}）', { v1: 12 })).toBe('All groups (12)');
        expect(tvT('刷新')).toBe('Refresh');
        expect(tvT('把「{v1}」加到当前图表', { v1: 'MACD' }))
            .toBe('Add "MACD" to the current chart');
        expect(tvT('我的{v1}', { v1: tvT('策略') })).toBe('My Strategy');
        expect(tvT('第 {v1} / {v2} 页', { v1: 2, v2: 5 })).toBe('Page 2 of 5');
        expect(tvCount(128)).toBe('128 indicators');
        expect(tvT('没有匹配的指标（换个关键词试试）'))
            .toBe('No matching indicators (try another keyword)');

        setAppLanguage('zh');
        expect(tvT('指标和策略')).toBe('指标和策略');
        expect(tvCount(128)).toBe('128 个指标');
        expect(tvT('第 {v1} / {v2} 页', { v1: 2, v2: 5 })).toBe('第 2 / 5 页');
    });

    it('页面词典注册后，DOM 翻译层可翻译模板与捕获词', () => {
        registerUiEnBundle(PICKER_EN);
        registerUiEnBundle(TV_EN);
        setAppLanguage('en');
        expect(translateUiText('主图叠加')).toBe('Main chart overlay');
        expect(translateUiText('主图叠加：本分区 3 个指标'))
            .toBe('Main chart overlay: 3 indicators in this section');
        expect(translateUiText('第 2 / 5 页')).toBe('Page 2 of 5');
        expect(translateUiText('把「MACD」加到当前图表')).toBe('Add "MACD" to the current chart');
        setAppLanguage('zh');
        expect(translateUiText('主图叠加')).toBe('主图叠加');
    });
});

describe('Phase 6：编辑器片段 / 面板 / bundle / 页面接线护栏 ✓', () => {
    it('12 个代码片段 label / hint 都有英文且随语言切换', () => {
        expect(SNIPPETS.length).toBe(12);
        setAppLanguage('en');
        for (const snippet of SNIPPETS) {
            const label = t(snippet.label);
            const hint = t(snippet.hint);
            expect(CJK.test(label), snippet.label).toBe(false);
            expect(CJK.test(hint), snippet.hint).toBe(false);
            expect(label.trim(), snippet.label).toBeTruthy();
            expect(hint.trim(), snippet.hint).toBeTruthy();
        }
        setAppLanguage('zh');
        expect(t(SNIPPETS[0].label)).toBe(SNIPPETS[0].label);
        expect(t(SNIPPETS[0].hint)).toBe(SNIPPETS[0].hint);
    });

    it('editor-panel：片段菜单 / 状态栏 / 关闭确认 / 问题列表 / 终端等走 t()', () => {
        expect(PANEL).toContain('label: t(item.label)');
        expect(PANEL).toContain("t('已插入片段：{v1}'");
        expect(PANEL).toContain("t('{v1} 还没保存，确定关闭？'");
        expect(PANEL).toContain("t('删除 {v1}？'");
        expect(PANEL).toContain("t('断点 {v1} 个（第 {v2} 行）'");
        expect(PANEL).toContain("t('发现 {v1} 个问题（{v2}）：点击查看并跳转'");
        expect(PANEL).toContain("t('$ （切换 shell：{v1}）'");
        expect(PANEL).toContain("t('第 {v1} 行:{v2} · '");
        expect(PANEL).toContain("t('状态：{v1}'");
        expect(PANEL).toContain("t('● 实盘 运行中{v1}'");
        expect(PANEL).toContain("t('策略正在后台运行（{v1} 个{v2}）：天勤模拟/实盘会真的下单'");
        // 光标行解析兼容英文 "Line N"
        expect(PANEL).toMatch(/\(\?:行\|Line\)\\s\*\(\\d\+\)/);
        // 英文键注入（新增/既有 t() key 都在 en 字典里）
        for (const key of [
            '已插入片段：{v1}', '断点 {v1} 个（第 {v2} 行）',
            '运行中 {v1}', '策略正在后台运行（{v1} 个{v2}）：天勤模拟/实盘会真的下单',
            '停止**全部** {v1} 个策略实盘（结束子进程，不平仓 ✓）',
            '删除 {v1}？', '{v1} 还没保存，确定关闭？',
        ]) {
            expect(I18N_DICTS.en[key], key).toBeTruthy();
        }
    });

    it('editor-bundle：chunk 加载错误与名字为空走 t()', () => {
        expect(BUNDLE).toContain("new Error(t('desk-editor-lsp.js 加载失败'))");
        expect(BUNDLE).toContain("t('desk-editor-vim.js 加载了但没有挂上 DeskEditorVim')");
        expect(BUNDLE).toContain("error: t('名字为空')");
        for (const key of [
            'desk-editor-lsp.js 加载失败', 'desk-editor-merge.js 加载失败',
            'desk-editor-langs.js 加载失败', 'desk-editor-vim.js 加载失败',
            '名字为空',
        ]) {
            expect(I18N_DICTS.en[key], key).toBeTruthy();
        }
    });

    it('tv-page / indicator-picker / app 接线与语言切换刷新', () => {
        expect(TV_PAGE).toContain("import { TV_EN, tvCount, tvT } from './i18n/tv-dict'");
        expect(TV_PAGE).toContain('registerUiEnBundle(TV_EN)');
        expect(TV_PAGE).toContain('refreshForLanguage(): void');
        expect(TV_PAGE).toContain("tvT('指标和策略')");
        expect(PICKER).toContain("import { PICKER_EN, pickerT } from '../desk/i18n/picker-dict'");
        expect(PICKER).toContain('registerUiEnBundle(PICKER_EN)');
        expect(PICKER).toContain("pickerT('主图叠加')");
        expect(PICKER).toContain('const displayLabel = pickerT(String(item.label');
        expect(APP).toContain('this.tvPage?.refreshForLanguage?.()');
        expect(APP).toContain("' (Local Chart)'");
    });
});