/** O5 形态比例读数（谐波比例 / PRZ / 目标止损）✓ */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { installDom } from './dom';
import { patternMetrics, isPatternMetricsType } from '../src/shapes/pattern-metrics';
import { XABCDPattern, CypherPattern, HeadShouldersPattern,
    ElliottImpulse } from '../src/shapes/extra-tools';
import { toolSettingFields, toolSettingPatch } from '../src/drawing/tool-settings';

function pts(prices: number[]) {
    return prices.map((price, i) => ({
        time: (60 + i * 60) as any, logical: i as any, price,
    }));
}

describe('O5 形态比例纯函数 ✓', () => {
    it('XABCD / Cypher / 头肩 / 艾略特比例、PRZ、目标止损 ✓', () => {
        expect(isPatternMetricsType('XABCDPattern')).toBe(true);
        expect(isPatternMetricsType('TrendLine')).toBe(false);

        const xabcd = patternMetrics('XABCDPattern',
            pts([100, 90, 95, 91, 85]));
        expect(xabcd.ratios.map((r) => [r.label, r.text.split(' ')[1]]))
            .toEqual([['AB/XA', '0.500'], ['BC/AB', '0.800'],
                ['CD/BC', '1.500'], ['AD/XA', '0.500']]);
        expect(xabcd.prz!.min).toBeCloseTo(84.528, 3);
        expect(xabcd.prz!.max).toBe(86);
        expect(xabcd.entry).toBe(85);
        expect(xabcd.target).toBeCloseTo(88.708, 3);
        expect(xabcd.stop).toBeCloseTo(82.708, 3);
        expect(xabcd.targetText).toContain('目标');

        const cypher = patternMetrics('CypherPattern',
            pts([100, 90, 95, 91, 97.86]));
        expect(cypher.prz!.min).toBeCloseTo(97.26, 2);
        expect(cypher.prz!.max).toBeCloseTo(98.46, 2);
        expect(cypher.ratios[0].value).toBeCloseTo(0.5, 5);

        const hs = patternMetrics('HeadShoulders',
            pts([10, 20, 15, 30, 15, 20, 10]));
        expect(hs.ratios[0].value).toBeCloseTo(1 / 3, 5);
        expect(hs.ratios[2].value).toBeCloseTo(1, 5);
        expect(hs.prz).toBeNull();
        expect(hs.entry).toBe(15);
        expect(hs.target).toBe(0);
        expect(hs.stop).toBe(20);

        const impulse = patternMetrics('ElliottImpulse',
            pts([10, 20, 15, 35, 30, 45]));
        expect(impulse.ratios.find((r) => r.key === 'w2_w1')!
            .value).toBeCloseTo(0.5, 5);
        expect(impulse.ratios.find((r) => r.key === 'w3_w1')!
            .value).toBeCloseTo(2, 5);

        // 非法点会被忽略 ✓
        expect(patternMetrics('XABCDPattern', []).summary).toBe('');
    });

    it('设置面板包含形态读数开关并解析 ✓', () => {
        const fields = toolSettingFields('XABCDPattern', {});
        const keys = fields.map((f) => f.key);
        expect(keys).toContain('showPatternMetrics');
        expect(keys).toContain('showPrz');
        expect(keys).toContain('showTargets');
        const patch = toolSettingPatch('XABCDPattern', {
            showPatternMetrics: false, showPrz: true, showTargets: false,
        });
        expect(patch.showPatternMetrics).toBe(false);
        expect(patch.showPrz).toBe(true);
        expect(patch.showTargets).toBe(false);
    });
});

function fakeCtx() {
    const texts: string[] = [];
    return {
        texts,
        ctx: {
            save: vi.fn(), restore: vi.fn(), beginPath: vi.fn(),
            arc: vi.fn(), fill: vi.fn(), stroke: vi.fn(), rect: vi.fn(),
            fillRect: vi.fn(), strokeRect: vi.fn(), moveTo: vi.fn(),
            lineTo: vi.fn(), closePath: vi.fn(), setLineDash: vi.fn(),
            measureText: (text: string) => ({ width: String(text).length * 6 }),
            fillText: (text: string) => { texts.push(String(text)); },
        } as any,
    };
}

function drawPattern(pattern: any) {
    const series = {
        subscribeDataChanged: () => undefined,
        priceToCoordinate: (price: number) => 400 - price,
        data: () => [],
        dataByIndex: () => ({ time: 60 }),
    };
    pattern.attached({
        chart: {
            applyOptions: () => undefined,
            timeScale: () => ({
                logicalToCoordinate: (x: number) => x * 10,
                timeToCoordinate: (t: number) => t,
                coordinateToLogical: (x: number) => x / 10,
            }),
        } as any,
        series: series as any,
        requestUpdate: () => undefined,
    });
    const view = pattern._paneViews[0];
    view.views = pattern.points.map((_p: any, index: number) => ({
        x: 20 + index * 30, y: 400 - (10 + index * 10),
    }));
    const renderer = view.renderer();
    const fake = fakeCtx();
    renderer.draw({
        useBitmapCoordinateSpace: (cb: any) => cb({
            context: fake.ctx, horizontalPixelRatio: 1, verticalPixelRatio: 1,
            bitmapSize: { width: 600, height: 600 },
            mediaSize: { width: 600, height: 600 },
        }),
    } as any);
    return fake.texts;
}

describe('O5 形态读数渲染 ✓', () => {
    beforeEach(() => installDom());

    it('渲染比例读数 / PRZ / 目标止损，关闭后不显示 ✓', () => {
        const pattern = new XABCDPattern(pts([100, 90, 95, 91, 85]) as any);
        const texts = drawPattern(pattern);
        expect(texts.some((t) => t.includes('AB/XA'))).toBe(true);
        expect(texts.some((t) => t.includes('PRZ'))).toBe(true);
        expect(texts.some((t) => t.includes('目标'))).toBe(true);

        const off = new XABCDPattern(pts([100, 90, 95, 91, 85]) as any,
            { showPatternMetrics: false });
        const offTexts = drawPattern(off);
        expect(offTexts.some((t) => t.includes('AB/XA'))).toBe(false);
        expect(offTexts.some((t) => t.includes('PRZ'))).toBe(false);

        const noTargets = new CypherPattern(
            pts([100, 90, 95, 91, 97.86]) as any,
            { showTargets: false, showPrz: false });
        const ntTexts = drawPattern(noTargets);
        expect(ntTexts.some((t) => t.includes('B/XA'))).toBe(true);
        expect(ntTexts.some((t) => t.includes('目标'))).toBe(false);
        expect(ntTexts.some((t) => t.includes('PRZ'))).toBe(false);
    });
});

describe('B6 谐波形态与 PRZ / 目标止损线 ✓', () => {
    beforeEach(() => installDom());

    it('新增 Gartley/Bat/Butterfly/Crab/Shark 比例、PRZ 状态与盈亏比 ✓', async () => {
        const gartley = patternMetrics('GartleyPattern',
            pts([90, 100, 95, 99, 92.14]));
        expect(gartley.ratios.map((r) => r.label))
            .toEqual(['AB/XA', 'BC/AB', 'CD/BC', 'AD/XA']);
        expect(gartley.ratios[0].ok).toBe(false);
        expect(gartley.summary).toContain('⚠');
        expect(gartley.prz!.min).toBeCloseTo(91.54, 2);
        expect(gartley.przStatus).toBe('in');
        expect(gartley.riskReward).not.toBeNull();

        const bat = patternMetrics('BatPattern',
            pts([90, 100, 95, 99, 91.14]));
        expect(bat.ratios[3].value).toBeCloseTo(0.886, 3);
        expect(bat.przStatus).toBe('in');

        const butterfly = patternMetrics('ButterflyPattern',
            pts([90, 100, 95, 99, 87.3]));
        expect(butterfly.ratios[3].value).toBeCloseTo(1.27, 2);
        expect(butterfly.przStatus).toBe('in');

        const crab = patternMetrics('CrabPattern',
            pts([90, 100, 95, 99, 83.82]));
        expect(crab.ratios[3].value).toBeCloseTo(1.618, 3);
        expect(crab.przStatus).toBe('in');

        const shark = patternMetrics('SharkPattern',
            pts([100, 90, 95, 91, 88.86]));
        expect(shark.ratios).toHaveLength(4);
        expect(shark.riskReward).not.toBeNull();
        const registry = await import('../src/drawing/tool-registry');
        for (const type of ['GartleyPattern', 'BatPattern',
            'ButterflyPattern', 'CrabPattern', 'SharkPattern']) {
            expect(registry.DRAWING_TYPE_LABELS[type]).toBeTruthy();
            expect(registry.DRAWING_BUILDERS[type]).toBeTruthy();
        }
        const settings = await import('../src/drawing/tool-settings');
        const keys = settings.toolSettingFields('GartleyPattern', {})
            .map((f) => f.key);
        expect(keys).toContain('showPatternMetrics');
        expect(keys).toContain('showPrz');
    });

    it('渲染目标 / 止损水平线（showTargets 关闭时不画）✓', () => {
        const pattern = new XABCDPattern(pts([100, 90, 95, 91, 85]) as any);
        const texts = drawPattern(pattern);
        expect(texts.filter((t) => t.includes('目标')).length)
            .toBeGreaterThanOrEqual(2);
        expect(texts.some((t) => t.includes('止损'))).toBe(true);
        const off = new XABCDPattern(pts([100, 90, 95, 91, 85]) as any,
            { showTargets: false });
        const offTexts = drawPattern(off);
        expect(offTexts.some((t) => t.includes('目标'))).toBe(false);
    });
});
