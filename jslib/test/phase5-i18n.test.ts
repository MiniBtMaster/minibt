/**
 * Phase 5：实时图表 / 本地图表 / 画线工具箱 / VP / 形态与自动结构
 * 中英双语（词典完整性、模板、原生弹窗、Canvas 自绘文字、源码护栏）✓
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
import { readoutParts, measureExtraParts } from '../src/drawing/readout';
import { drawingMenuText, setDrawingMenuLanguage } from '../src/context-menu/language';
import { patternMetrics, patternValidationReport } from '../src/shapes/pattern-metrics';

const CJK = /[\u4e00-\u9fff]/;
const SRC = resolve(__dirname, '..', 'src');

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(rel: string): string {
    return readFileSync(resolve(SRC, rel), 'utf8');
}

const realTranslate = (globalThis as unknown as {
    __deskUiI18nTranslate?: (text: string) => string;
}).__deskUiI18nTranslate;

afterEach(() => {
    (globalThis as unknown as { __deskUiI18nTranslate?: unknown })
        .__deskUiI18nTranslate = realTranslate;
    setLazyEnDict('chart', {});
    setAppLanguage('zh');
    setDrawingMenuLanguage('zh');
});

describe('Phase 5：图表页 / 画线工具箱词典完整性与辅助函数 ✓', () => {
    it('CHART_EN 规模合理、en 值非空、无中文残留、占位符与 key 一致', () => {
        expect(Object.keys(CHART_EN).length).toBeGreaterThan(2400);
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

    it('en：Phase 5 新增的静态词条经 translateUiText 输出英文；zh 保持中文', () => {
        registerUiEnBundle(CHART_EN);
        setAppLanguage('en');
        const samples = [
            '多头', '空头', '多', '空', '买', '卖', '总量', '价值区', '颈线倾斜',
            '左肩/头', '右肩/头', '右肩/左肩', 'D 在 PRZ', 'D 高于 PRZ', 'D 低于 PRZ',
            '自动结构', '已触发', '已失效', '跟踪中', '等待 K 线', '假突破', '回踩', '突破',
            '杯柄', '旗形', '三角形', '上升旗形', '下降旗形', '回归趋势',
            '成交量分布（区间内无成交量）', '更多指标…', '无维度', '免打扰中', '已提交',
            '实时图表（行情源）', '本地图表（CSV / 静态数据）',
        ];
        const missed = samples.filter((s) => {
            const out = translateUiText(s);
            return out === s || CJK.test(out);
        });
        expect(missed).toEqual([]);
        expect(translateUiText('自动结构')).toBe('Automatic structure');
        setAppLanguage('zh');
        expect(translateUiText('自动结构')).toBe('自动结构');
    });

    it('en：模板词条与运行期拼接字符串正确翻译（画布 / 测量 / VP / 形态）', () => {
        registerUiEnBundle(CHART_EN);
        setLazyEnDict('chart', CHART_EN);
        (globalThis as unknown as { __deskUiI18nTranslate?: unknown })
            .__deskUiI18nTranslate = translateUiText;
        setAppLanguage('en');

        expect(translateUiText('多头 盈亏比 2.50')).toBe('Long Reward/Risk 2.50');
        expect(translateUiText('· 实际 2 手 +15.00')).toBe('· Actual 2 lots +15.00');
        expect(translateUiText('· 入场 3200 · 止损 3150'))
            .toBe('· Entry 3200 · Stop-loss 3150');
        expect(translateUiText('12 根(近似)')).toBe('12 bars (approx.)');
        expect(translateUiText('7 笔')).toBe('7 ticks');
        expect(translateUiText('区间 2')).toBe('Range 2');
        expect(translateUiText('## Gartley 校验报告')).toBe('## Gartley Validation Report');
        expect(translateUiText('- 盈亏比：2.50')).toBe('- Reward/Risk: 2.50');
        expect(translateUiText('- 有效比例：3/4')).toBe('- Valid ratios: 3/4');
        expect(translateUiText('（理想 0.618–0.786）')).toBe('(Ideal 0.618–0.786)');
        expect(translateUiText('（D 点状态：in）')).toBe('(Point D status: in)');
        expect(translateUiText('- PRZ 区间：90.00–110.00')).toBe('- PRZ: 90.00–110.00');
        expect(translateUiText('模板 12-25 10:30')).toBe('Template 12-25 10:30');
        expect(translateUiText('2 周期')).toBe('2 Interval');

        // 画布测量 / 范围读数（readout.ts 直接走 ct）
        expect(readoutParts({
            showPriceRange: true, showPercentChange: true, showBarsRange: true,
            showDateTimeRange: true, showAngle: true, showDistance: true,
        }, { delta: 10, percent: 5, bars: 3, duration: 3600, angle: 45 }))
            .toEqual(['+10', '+5.00%', '3 bars', '1.0h', '45.0°', '2 Interval']);
        expect(measureExtraParts({
            showTicks: true, showPoints: true, showFees: true, showLeverage: true,
            tickSize: 0.5, pointValue: 1, lots: 2, feeRate: 0.001, leverage: 2,
        }, 100, 110)).toEqual([
            '20 ticks', 'Points 20.00', 'Commission 0.04', 'Leverage +20.00%',
        ]);

        // 形态比例读数与校验报告（Canvas 浮层 / 报告文本）
        const pts = [{ price: 95 }, { price: 104 }, { price: 100 }, { price: 112 },
            { price: 101 }, { price: 105 }, { price: 100 }];
        const metrics = patternMetrics('HeadShoulders', pts);
        expect(metrics.ratios.map((r) => r.label)).toEqual([
            'Left Shoulder/Head', 'Right Shoulder/Head',
            'Right Shoulder/Left Shoulder', 'Neckline Slope',
        ]);
        expect(metrics.targetText).toContain('Reward/Risk');
        expect(CJK.test(metrics.targetText)).toBe(false);
        const report = patternValidationReport('HeadShoulders', pts);
        expect(report[0]).toBe('## HeadShoulders Validation Report');
        expect(report.some((line) => line.startsWith('- Reward/Risk: '))).toBe(true);
        expect(report[report.length - 1]).toBe('- Valid ratios: 1/4');
        expect(report.every((line) => !CJK.test(line))).toBe(true);

        // zh：原样中文
        setAppLanguage('zh');
        expect(readoutParts({ showBarsRange: true, showDistance: true },
            { delta: 0, percent: 0, bars: 3, duration: 0 })).toEqual(['3 根', '2 周期']);
        expect(measureExtraParts({ showPoints: true, tickSize: 0.5 }, 100, 110))
            .toEqual(['点数 20.00']);
        const zhMetrics = patternMetrics('HeadShoulders', pts);
        expect(zhMetrics.ratios[0].label).toBe('左肩/头');
        expect(zhMetrics.targetText).toContain('入场');
        expect(patternValidationReport('HeadShoulders', pts)[0]).toBe('## HeadShoulders 校验报告');
    });

    it('chartT / ct / ctf：原生确认框与提示模板（含多行实盘确认）✓', () => {
        registerUiEnBundle(CHART_EN);
        setLazyEnDict('chart', CHART_EN);
        (globalThis as unknown as { __deskUiI18nTranslate?: unknown })
            .__deskUiI18nTranslate = translateUiText;
        setAppLanguage('en');

        expect(ct('模板名称')).toBe('Template Name');
        expect(ct('清空本地模拟账户的持仓 / 委托 / 成交？'))
            .toBe("Clear the local paper account's positions / orders / trades?");
        expect(ctf('模板 {v1}-{v2} {v3}:{v4}', {
            v1: '12', v2: '25', v3: '10', v4: '30',
        })).toBe('Template 12-25 10:30');
        expect(chartT(ct('回放周期（数字=秒；天勤日线以内支持任意秒，如 17 / 120 / 3400；也可写 5分 / 2时 / 3天 / 1周）')))
            .not.toContain('回放');

        // 实盘价格线下单：label 未预翻（捕获词翻译）与已预翻（多词 label）两种路径
        expect(ctf('【实盘】{v1} {v2} {v3} 手 @ {v4}\n\n确认下单？', {
            v1: '买开', v2: 'rb2601', v3: 3, v4: '3200',
        })).toBe('[Live Trading] Buy to open rb2601 3 lots @ 3200\n\nConfirm order?');
        expect(ctf('【实盘】{v1} {v2} {v3} 手 {v4}\n\n确认下单？', {
            v1: ct('买开'), v2: 'rb2601', v3: 2, v4: '@ 3200',
        })).toBe('[Live Trading] Buy to open rb2601 2 lots @ 3200\n\nConfirm order?');
        expect(ctf('【实盘】{v1} {v2} {v3} 手 {v4}\n\n确认下单？', {
            v1: ct('卖平'), v2: 'rb2601', v3: 1, v4: '@ 对手价',
        })).toBe('[Live Trading] Sell to close rb2601 1 lots @ Counterparty Price\n\nConfirm order?');

        // 交易面板 / 账户动作 / 市价平仓
        expect(ctf('【实盘】{v1}：{v2} 确认执行？', {
            v1: 'rb2601', v2: ct('反手（多空反转）'),
        })).toBe('[Live Trading] rb2601: Reverse (Long/Short Flip) Confirm execution?');
        expect(ctf('【实盘】市价平仓 {v1} {v2} 确认执行？', {
            v1: 'rb2601', v2: ctf('{v1} {v2} 手', { v1: ct('多'), v2: 2 }),
        })).toBe('[Live Trading] Market Close rb2601 Long 2 lots Confirm execution?');

        // 中文模式保持中文并填参
        setAppLanguage('zh');
        expect(ct('模板名称')).toBe('模板名称');
        expect(ctf('模板 {v1}-{v2} {v3}:{v4}', {
            v1: '12', v2: '25', v3: '10', v4: '30',
        })).toBe('模板 12-25 10:30');
        expect(ctf('【实盘】市价平仓 {v1} {v2} 确认执行？', {
            v1: 'rb2601', v2: ctf('{v1} {v2} 手', { v1: ct('多'), v2: 2 }),
        })).toBe('【实盘】市价平仓 rb2601 多 2 手 确认执行？');
    });

    it('画线对象右键菜单：应用语言为英文时即使独立开关未开也输出英文', () => {
        expect(drawingMenuText('lineColor', 'Line Color')).toBe('线条颜色');
        setAppLanguage('en');
        expect(drawingMenuText('lineColor', 'Line Color')).toBe('Line Color');
        expect(drawingMenuText('DeleteDrawing')).toBe('DeleteDrawing');
        setDrawingMenuLanguage('en');
        setAppLanguage('zh');
        expect(drawingMenuText('lineColor', 'Line Color')).toBe('Line Color');
        setDrawingMenuLanguage('zh');
        expect(drawingMenuText('lineColor', 'Line Color')).toBe('线条颜色');
    });
});

describe('Phase 5：页面与画线模块接线护栏 ✓', () => {
    it('chart-page / local-chart-page 原生 prompt / confirm 全部接入 ct / ctf', () => {
        const chart = readSource('desk/chart-page.ts');
        expect(chart).toContain("import { ct, ctf } from './chart-text-i18n'");
        expect(chart).toContain("window.prompt(ct('模板名称')");
        expect(chart).toContain("ct('回放周期（数字=秒");
        expect(chart).toContain("ct('自定义周期（数字=秒");
        expect(chart).toContain("'【实盘】{v1} {v2} {v3} 手 @ {v4}\\n\\n确认下单？'");
        expect(chart).toContain("'【实盘】市价平仓 {v1} {v2} 确认执行？'");
        // 原生 prompt / confirm 中不允许再写中文裸字面量
        const rawDialog = /\b(?:window\.)?(?:prompt|confirm)\(\s*(['"`])(?:(?!\1).)*[\u4e00-\u9fff]/g;
        expect(chart.match(rawDialog) || []).toEqual([]);
        const local = readSource('desk/local-chart-page.ts');
        expect(local).toContain("import { ct } from './chart-text-i18n'");
        expect(local).toContain("window.prompt(ct('模板名称')");
        expect(local).toContain("ct('自定义周期（数字=秒");
        expect(local.match(rawDialog) || []).toEqual([]);
    });

    it('画线工具箱 / 浮层 / VP / 形态模块已接入 ct 或 ctf', () => {
        const targets: Array<[string, RegExp, number]> = [
            ['drawing/readout.ts', /\bct\(/g, 5],
            ['context-menu/context-menu.ts', /\bct\(/g, 1],
            ['panels/template-picker.ts', /\bctf?\(/g, 2],
            ['volume-profile/volume-profile.ts', /\bctf?\(/g, 5],
            ['shapes/pattern-metrics.ts', /\bctf?\(/g, 10],
            ['shapes/structure-scan.ts', /\bct\(/g, 6],
            ['shapes/extra-tools.ts', /\bct\(/g, 6],
            ['shapes/trade-plan.ts', /\bct\(/g, 4],
            ['shapes/two-point-shapes.ts', /\bct\(/g, 2],
        ];
        for (const [rel, re, min] of targets) {
            const source = readSource(rel);
            expect(source, `${rel} 缺少 chart-text-i18n 导入`)
                .toMatch(/from ['"][^'"]*chart-text-i18n['"]/);
            expect((source.match(re) || []).length, `${rel} ct/ctf 调用不足`).toBeGreaterThanOrEqual(min);
        }
        expect(readSource('context-menu/language.ts'))
            .toContain("getAppLanguage() === 'en'");
    });
});