import { describe, expect, it } from 'vitest';
import {
    autoKagiReversal, autoPnfBoxSize, autoRangeSize, autoRenkoBrickSize,
    CHART_KINDS, heikinAshiBars, isMainCandleKind, kagiLines,
    lineBreakLines, pnfColumns, rangeBars, renkoBricks, volumeCandleData,
} from '../src/desk/chart-types';

describe('TradingView chart types', () => {
    it('lists native and extended chart kinds', () => {
        const keys = CHART_KINDS.map((item) => item.key);
        expect(keys).toEqual([
            'bar', 'candle', 'hollow', 'black-gold', 'volume-candle',
            'line', 'line-markers', 'step-line', 'area', 'hlc-area',
            'baseline', 'columns', 'high-low', 'heikin-ashi', 'renko',
            'kagi', 'pnf', 'line-break', 'range', 'footprint',
        ]);
        const labels = CHART_KINDS.map((item) => item.label);
        for (const label of ['美国线', 'K线图', '空心K线图', '黑金K线图',
            '成交量蜡烛', '带标记线', '阶梯线', 'HLC区域', '高-低',
            '平均K线图', 'Renko 砖形图', 'Kagi 卡吉图', 'P&F 点数图',
            'Line Break 折线图', 'Range 范围图', 'Footprint 足迹图']) {
            expect(labels).toContain(label);
        }
        expect(isMainCandleKind('candle')).toBe(true);
        expect(isMainCandleKind('hollow')).toBe(true);
        expect(isMainCandleKind('heikin-ashi')).toBe(false);
        expect(isMainCandleKind('black-gold')).toBe(false);
        // 黑金 K 线 = pta.ha（Heikin Ashi）OHLC 变换 ✓
        expect(keys).toContain('black-gold');
        expect(keys).toContain('footprint');
        expect(isMainCandleKind('footprint')).toBe(false);
        expect(isMainCandleKind('renko')).toBe(false);
        expect(keys).toContain('renko');
        expect(keys).toContain('kagi');
        expect(keys).toContain('pnf');
        expect(keys).toContain('line-break');
        expect(keys).toContain('range');
        expect(isMainCandleKind('kagi')).toBe(false);
        expect(isMainCandleKind('pnf')).toBe(false);
    });

    it('projects closure-driven Renko bricks on source timestamps', () => {
        const bars = [
            {time: 1, open: 100, high: 101, low: 99, close: 100},
            {time: 2, open: 100, high: 104, low: 100, close: 103},
            {time: 3, open: 103, high: 104, low: 100, close: 101},
        ];
        const size = autoRenkoBrickSize(bars);
        expect(size).toBeGreaterThan(0);
        const bricks = renkoBricks(bars, 2);
        // 100 -> 103：两块上涨砖（100→102、102→104 尚未到，只 1 块？
        // close=103 ≥ 100+2 → 102；103 < 104 → 仅 1 块）；
        // 随后 101 < 102-2? 否（<=100 才触发下翻）→ 总计 1 块。
        expect(bricks.length).toBe(1);
        expect(bricks[0]).toMatchObject({
            index: 1, time: 2, open: 100, close: 102, direction: 'up',
        });
        // 大跨度单柱可产出多块砖（同 index、纵向堆叠）
        const surge = [
            {time: 1, open: 100, high: 100, low: 100, close: 100},
            {time: 2, open: 100, high: 116, low: 100, close: 115},
        ];
        const many = renkoBricks(surge, 5);
        expect(many.length).toBe(3);
        expect(many.every((brick) => brick.index === 1)).toBe(true);
        expect(many.map((brick) => brick.close)).toEqual([105, 110, 115]);
    });

    it('computes Heikin Ashi OHLC on the same timestamps', () => {
        const bars = [
            {time: 1, open: 10, high: 12, low: 8, close: 11, volume: 100},
            {time: 2, open: 11, high: 13, low: 10, close: 12, volume: 200},
        ];
        const out = heikinAshiBars(bars);
        expect(out[0].time).toBe(1);
        expect(out[0].close).toBe(10.25);
        expect(out[0].open).toBe(10.5);
        expect(out[0].high).toBe(12);
        expect(out[0].low).toBe(8);
        expect(out[1].open).toBeCloseTo((10.5 + 10.25) / 2);
        expect(out[1].close).toBe(11.5);
    });

    it('projects Kagi lines with reversal connectors', () => {
        const bars = [100, 102, 106, 103, 98, 101, 108].map((close, i) => ({
            time: i + 1, open: close, high: close + 2,
            low: close - 2, close,
        }));
        expect(autoKagiReversal(bars)).toBeGreaterThan(0);
        const lines = kagiLines(bars, 4);
        expect(lines).toHaveLength(3);
        expect(lines[0]).toMatchObject({
            index: 0, start: 100, end: 106, direction: 'up', connector: null,
        });
        expect(lines[1]).toMatchObject({
            index: 4, start: 106, end: 98, direction: 'down', connector: 106,
        });
        expect(lines[2]).toMatchObject({
            index: 6, start: 98, end: 108, direction: 'up', connector: 98,
        });
    });

    it('builds P&F columns with fixed boxes and N-box reversal', () => {
        const closes = [100, 104, 106, 101, 95, 90, 96, 105, 112];
        const bars = closes.map((close, i) => ({
            time: i + 1, open: close, high: close + 2,
            low: close - 2, close,
        }));
        expect(autoPnfBoxSize(bars)).toBeGreaterThan(0);
        const cols = pnfColumns(bars, 5, 3);
        expect(cols).toHaveLength(3);
        expect(cols[0]).toMatchObject({
            index: 0, direction: 'up', lowBox: 20, highBox: 21,
        });
        expect(cols[1]).toMatchObject({
            index: 5, direction: 'down', lowBox: 18, highBox: 20,
        });
        expect(cols[2]).toMatchObject({
            index: 7, direction: 'up', lowBox: 19, highBox: 22,
        });
    });

    it('draws line-break lines only on N-line breakouts', () => {
        const closes = [102, 106, 108, 105, 99, 104, 110];
        const bars = closes.map((close, i) => ({
            time: i + 1, open: i === 0 ? 100 : closes[i - 1],
            high: close, low: close, close,
        }));
        const lines = lineBreakLines(bars, 3);
        expect(lines.map((line) => line.index)).toEqual([0, 1, 2, 4, 6]);
        expect(lines.map((line) => line.direction)).toEqual([
            'up', 'up', 'up', 'down', 'up']);
        expect(lines[3]).toMatchObject({ open: 108, close: 99 });
        expect(lines[4]).toMatchObject({ open: 99, close: 110 });
    });

    it('splits range bars at fixed price ranges', () => {
        const closes = [100, 108, 104, 112, 94];
        const bars = closes.map((close, i) => ({
            time: i + 1, open: close, high: close,
            low: close, close,
        }));
        expect(autoRangeSize(bars)).toBeGreaterThan(0);
        const out = rangeBars(bars, 5);
        expect(out).toHaveLength(5);
        expect(out.map((bar) => bar.index)).toEqual([1, 3, 4, 4, 4]);
        expect(out.map((bar) => bar.direction)).toEqual([
            'up', 'up', 'down', 'down', 'down']);
        expect(out.map((bar) => [bar.open, bar.close])).toEqual([
            [100, 105], [105, 110], [110, 105], [105, 100], [100, 95],
        ]);
    });

    it('scales volume candle colors by relative volume', () => {
        const bars = [
            {time: 1, open: 10, high: 11, low: 9, close: 10.5, volume: 10},
            {time: 2, open: 10, high: 11, low: 9, close: 10.5, volume: 1000},
        ];
        const out = volumeCandleData(bars, '#ef5350', '#26a69a');
        expect(out).toHaveLength(2);
        expect(out[0].color).toMatch(/^rgba\(/);
        const alpha = (text: string): number =>
            Number(/rgba\([^)]*,([0-9.]+)\)$/.exec(text)?.[1]);
        expect(alpha(out[1].color)).toBeGreaterThan(alpha(out[0].color));
        expect(out[0].time).toBe(1);
        expect(out[1].close).toBe(10.5);
    });
});
