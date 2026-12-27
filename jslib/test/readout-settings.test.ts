/** P5 Measure / Range 可配置读数 ✓ */
import { describe, expect, it } from 'vitest';

describe('readout 纯函数 ✓', () => {
    it('按开关生成读数片段 ✓', async () => {
        const r = await import('../src/drawing/readout');
        expect(r.durationText(45)).toBe('45s');
        expect(r.durationText(3600)).toBe('1.0h');
        expect(r.durationText(86400)).toBe('1.0d');
        expect(r.compactReadoutValue(1234.5)).toBe('1234.5');
        expect(r.compactReadoutValue(12.345)).toBe('12.345');
        const stats = {
            delta: 10, percent: 2.5, bars: 6, duration: 300,
            angle: 30,
        };
        expect(r.readoutParts({}, stats)).toEqual([]);
        expect(r.readoutParts({
            showPriceRange: true, showPercentChange: true,
        }, stats)).toEqual(['+10', '+2.50%']);
        expect(r.readoutParts({
            showBarsRange: true, showDateTimeRange: true,
            showAngle: true, showDistance: true,
        }, stats)).toEqual(['6 根', '5m', '30.0°', '5 周期']);
        expect(r.readoutParts({
            showDateTimeRange: true,
        }, { ...stats, duration: 0 })).toEqual([]);
        expect(r.readoutParts({
            showAngle: true,
        }, { ...stats, angle: undefined })).toEqual([]);
        expect(r.readoutAngleDeg(0, 100, 100, 0)).toBeCloseTo(45);
        expect(r.readoutAnchor({ statsPosition: 'left' }, 10, 50, 90))
            .toEqual({ x: 10, align: 'left' });
        expect(r.readoutAnchor({ statsPosition: 'center' }, 10, 50, 90))
            .toEqual({ x: 50, align: 'center' });
        expect(r.readoutAnchor({}, 10, 50, 90))
            .toEqual({ x: 90, align: 'right' });
        // 箭头函数不抛异常（最小 stub ctx）
        const calls: string[] = [];
        const fake: any = {
            save: () => calls.push('save'),
            restore: () => calls.push('restore'),
            beginPath: () => calls.push('beginPath'),
            moveTo: () => calls.push('moveTo'),
            lineTo: () => calls.push('lineTo'),
            closePath: () => calls.push('closePath'),
            fill: () => calls.push('fill'),
            fillStyle: '',
        };
        r.drawArrowHead(fake, 0, 0, 10, 0, 8, '#fff');
        expect(calls).toContain('fill');
    });
});

describe('Measure / Range 默认读数选项与设置面板 ✓', () => {
    it('各工具默认读数选项符合原有行为 ✓', async () => {
        const tools = await import('../src/shapes/extra-tools');
        const measure = await import('../src/measure/measure');
        const shapes = await import('../src/shapes/two-point-shapes');
        const trend = await import('../src/trend-line/trend-line');
        const p1 = { time: 60 as any, logical: 0 as any, price: 100 };
        const p2 = { time: 120 as any, logical: 2 as any, price: 120 };
        const p3 = { time: 180 as any, logical: 4 as any, price: 110 };
        const info = new tools.InfoLine(p1, p2);
        expect((info as any)._options).toMatchObject({
            showPriceRange: true, showPercentChange: true,
            showBarsRange: true, showDateTimeRange: true,
            showAlwaysStats: true, statsPosition: 'center',
        });
        const fc = new tools.Forecast(p1, p2, p3);
        expect((fc as any)._options).toMatchObject({
            showPriceRange: true, showPercentChange: true,
            showBarsRange: false, showDateTimeRange: false,
            showAlwaysStats: true, statsPosition: 'right',
        });
        const m = new measure.Measure(p1, p2);
        expect((m as any)._options).toMatchObject({
            showPriceRange: true, showPercentChange: true,
            showBarsRange: true, showDateTimeRange: true,
            showAlwaysStats: true, statsPosition: 'right',
        });
        const dr = new shapes.DateRange(p1, p2);
        expect((dr as any)._options).toMatchObject({
            showBarsRange: true, showDateTimeRange: true,
            showPriceRange: true, showPercentChange: true,
            showAlwaysStats: true,
        });
        const tl = new trend.TrendLine(p1, p2);
        // TrendLine 默认不显示额外读数（保持干净），由设置开启 ✓
        expect((tl as any)._options.showPriceRange).toBeUndefined();
        const pos = new tools.LongPosition(p1, p2, p3);
        expect((pos as any)._options.showAlwaysStats).toBe(true);
    });

    it('设置面板字段与解析：读数开关 / 箭头 / 位置 / 始终显示 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        for (const type of ['TrendLine', 'InfoLine', 'Measure',
            'DateRange', 'DatePriceRange', 'Forecast']) {
            const keys = settings.toolSettingFields(type, {})
                .map((field) => field.key);
            expect(keys, type).toEqual(expect.arrayContaining([
                'showPriceRange', 'showPercentChange', 'showBarsRange',
                'showDateTimeRange', 'showAngle', 'showDistance',
                'startEnd', 'endEnd', 'showMiddlePoint',
                'showPriceLabels', 'statsPosition', 'showAlwaysStats',
                'textColor', 'backgroundColor', 'fontSize',
            ]));
        }
        expect(settings.toolSettingFields('LongPosition', {})
            .map((field) => field.key)).toContain('showAlwaysStats');
        const patch = settings.toolSettingPatch('TrendLine', {
            showPriceRange: true, showPercentChange: true,
            showBarsRange: true, showDateTimeRange: true,
            showAngle: true, showDistance: true,
            startEnd: 'arrow', endEnd: 'arrow',
            showMiddlePoint: true, showPriceLabels: true,
            statsPosition: 'left', showAlwaysStats: false,
        });
        expect(patch).toMatchObject({
            showPriceRange: true, showPercentChange: true,
            showBarsRange: true, showDateTimeRange: true,
            showAngle: true, showDistance: true,
            startEnd: 'arrow', endEnd: 'arrow',
            showMiddlePoint: true, showPriceLabels: true,
            statsPosition: 'left', showAlwaysStats: false,
        });
    });
});
