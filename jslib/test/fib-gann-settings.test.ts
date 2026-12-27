/** Fib / Gann 完整 level 设置：解析 / 反向 / 对数 / 标签 / 设置面板 ✓ */
import { describe, expect, it } from 'vitest';

describe('Fib / Gann level-utils 纯函数 ✓', () => {
    it('levelStyles 文本解析 + 序列化往返 ✓', async () => {
        const utils = await import('../src/drawing/level-utils');
        const styles = utils.parseLevelStyles(
            '0.618=#ff0000|dashed|2|黄金位|on; 0.5=#00ff00|dotted||隐藏位|off');
        expect(styles).toHaveLength(2);
        expect(styles[0]).toMatchObject({
            value: 0.618, color: '#ff0000', lineWidth: 2,
            text: '黄金位', visible: true,
        });
        expect(styles[0].lineStyle).toBe(2);
        expect(styles[1].visible).toBe(false);
        expect(styles[1].text).toBe('隐藏位');
        const text = utils.serializeLevelStyles(styles);
        const again = utils.parseLevelStyles(text);
        expect(again).toHaveLength(2);
        expect(again[0]).toMatchObject({
            value: 0.618, color: '#ff0000', text: '黄金位',
            lineWidth: 2, visible: true,
        });
        expect(again[1].visible).toBe(false);
        expect(utils.parseLevelStyles('bad; =; 1=red|solid|1')).toHaveLength(1);
        expect(utils.levelStyleFor({ levelStyles: styles }, 0.618))
            .toMatchObject({ color: '#ff0000' });
        expect(utils.levelStyleFor({ levelStyles: styles }, 0.382))
            .toBeUndefined();
    });

    it('反向 / 对数级别价格与标签格式 ✓', async () => {
        const utils = await import('../src/drawing/level-utils');
        expect(utils.levelPrice(100, 200, 0.5)).toBeCloseTo(150);
        expect(utils.levelPrice(100, 200, 0.5, { reverse: true }))
            .toBeCloseTo(150);
        expect(utils.levelPrice(100, 200, 0.25, { reverse: true }))
            .toBeCloseTo(175);
        // 对数空间几何中点 = sqrt(100*200) ≈ 141.42 ✓
        expect(utils.levelPrice(100, 200, 0.5, { logLevels: true }))
            .toBeCloseTo(Math.sqrt(100 * 200));
        expect(utils.levelLabel(0.618, 123.45, {
            labelFormat: 'percent', showLevels: true, showPrices: true,
        })).toContain('61.8%');
        expect(utils.levelLabel(0.618, 123.45, {
            labelFormat: 'ratio', showLevels: true, showPrices: false,
        })).toBe('0.618');
        expect(utils.levelLabel(0.618, 123.45, {
            labelFormat: 'percent', showLevels: false, showPrices: false,
            levelStyles: [{ value: 0.618, text: '黄金位' }],
        })).toBe('黄金位');
        expect(utils.parseLineStyle('dashed')).toBe(2);
        expect(utils.parseLineStyle('large_dashed')).toBe(3);
        expect(utils.parseLineStyle('4')).toBe(4);
        expect(utils.parseLineStyle('bad')).toBeUndefined();
    });
});

describe('Fib / Gann 画线默认选项与设置面板 ✓', () => {
    it('四类画线带完整 level 设置默认值 ✓', async () => {
        const fib = await import('../src/fibonacci/fibonacci');
        const ext = await import('../src/fib-extension/fibonacci-extension');
        const gann = await import('../src/gann-fan/gann-fan');
        const channel = await import('../src/shapes/fib-channel');
        const p1 = { time: 60 as any, logical: 0 as any, price: 100 };
        const p2 = { time: 120 as any, logical: 2 as any, price: 120 };
        const p3 = { time: 180 as any, logical: 4 as any, price: 110 };
        const retrace = new fib.FibonacciRetracement(p1, p2);
        expect((retrace as any)._options).toMatchObject({
            reverse: false, extendLeft: false, extendRight: false,
            logLevels: false, showBackground: true, showLevels: true,
            showLabels: true, showPrices: true, showTrendLine: true,
            labelFormat: 'percent', labelPosition: 'left',
            labelAlignment: 'top',
        });
        const extension = new ext.FibonacciExtension(p1, p2, p3);
        expect((extension as any)._options).toMatchObject({
            reverse: false, extendLeft: false, extendRight: false,
            showLevels: true, showLabels: true, showPrices: true,
            showTrendLine: true, labelFormat: 'percent',
        });
        const fan = new gann.GannFan(p1, p2);
        expect((fan as any)._options).toMatchObject({
            reverse: false, extendLeft: false, showLabels: false,
            showLevels: true, labelPosition: 'right',
        });
        const ch = new channel.FibChannel(p1, p2, p3);
        expect((ch as any)._options).toMatchObject({
            levels: [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1],
            showLabels: true, reverse: false, labelFormat: 'percent',
        });
    });

    it('设置面板字段和解析：reverse / extend / log / 每级样式 / 趋势线样式 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const fibFields = settings.toolSettingFields('FibonacciRetracement', {});
        const fibKeys = fibFields.map((field) => field.key);
        for (const key of [
            'levels', 'levelStyles', 'reverse', 'extendLeft',
            'extendRight', 'logLevels', 'showBackground',
            'fillBackground', 'showLevels', 'showLabels', 'showPrices',
            'showTrendLine', 'labelFormat', 'labelPosition',
            'labelAlignment', 'trendLineColor', 'trendLineWidth',
            'trendLineStyle',
        ]) {
            expect(fibKeys).toContain(key);
        }
        const patch = settings.toolSettingPatch('FibonacciRetracement', {
            levelStyles: '0.618=#ff0000|dashed|2|黄金位|on',
            reverse: true, extendLeft: true, extendRight: true,
            logLevels: true, showPrices: false, labelFormat: 'ratio',
            labelPosition: 'right', labelAlignment: 'bottom',
            trendLineColor: '#00ff00', trendLineWidth: 3,
            trendLineStyle: 'dotted',
        });
        expect(patch.reverse).toBe(true);
        expect(patch.extendLeft).toBe(true);
        expect(patch.extendRight).toBe(true);
        expect(patch.logLevels).toBe(true);
        expect(patch.showPrices).toBe(false);
        expect(patch.labelFormat).toBe('ratio');
        expect(patch.labelPosition).toBe('right');
        expect(patch.labelAlignment).toBe('bottom');
        expect(patch.trendLineColor).toBe('#00ff00');
        expect(patch.trendLineWidth).toBe(3);
        expect(patch.trendLineStyle).toBe(1);
        expect(patch.levelStyles).toHaveLength(1);
        expect(patch.levelStyles[0]).toMatchObject({
            value: 0.618, color: '#ff0000', text: '黄金位',
            lineWidth: 2, visible: true,
        });
        const gannKeys = settings.toolSettingFields('GannFan', {})
            .map((field) => field.key);
        expect(gannKeys).toEqual(expect.arrayContaining([
            'ratios', 'levelStyles', 'extension', 'reverse',
            'extendLeft', 'showLevels', 'labelPosition',
        ]));
        const channelKeys = settings.toolSettingFields('FibChannel', {})
            .map((field) => field.key);
        expect(channelKeys).toEqual(expect.arrayContaining([
            'levels', 'levelStyles', 'reverse', 'extendLeft',
            'extendRight', 'labelFormat', 'trendLineStyle',
        ]));
    });

    it('applyOptions 后渲染选项可直接读取 ✓', async () => {
        const { FibonacciRetracement } =
            await import('../src/fibonacci/fibonacci');
        const drawing = new FibonacciRetracement(
            { time: 60 as any, logical: 0 as any, price: 100 },
            { time: 120 as any, logical: 2 as any, price: 120 },
        );
        drawing.applyOptions({
            reverse: true, extendRight: true, logLevels: true,
            labelFormat: 'ratio', labelPosition: 'center',
            trendLineStyle: 2 as any,
            levelStyles: [{ value: 0.5, color: '#abcdef', visible: false }],
        } as any);
        const opts = (drawing as any)._options;
        expect(opts.reverse).toBe(true);
        expect(opts.extendRight).toBe(true);
        expect(opts.logLevels).toBe(true);
        expect(opts.labelFormat).toBe('ratio');
        expect(opts.labelPosition).toBe('center');
        expect(opts.trendLineStyle).toBe(2);
        expect(opts.levelStyles[0].color).toBe('#abcdef');
    });
});
