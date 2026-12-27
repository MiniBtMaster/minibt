import { describe, expect, it } from 'vitest';
import {
    projectChartBars, isBrickChartKind, defaultProjectionBox,
} from '../src/desk/chart-projection';

const closes = [100, 102, 106, 103, 98, 101, 108];
const bars = closes.map((close, i) => ({
    time: i + 1, open: close, high: close + 2, low: close - 2,
    close, volume: 10,
}));

function rows(kind: string, options: any) {
    return projectChartBars(kind as any, bars, options)
        .map((row) => [row.time, row.open, row.high, row.low, row.close,
            row.direction, kind === 'pnf' ? row.boxes : null]);
}

describe('Talyx chart projections', () => {
    it('detects brick chart kinds', () => {
        for (const kind of ['renko', 'kagi', 'pnf', 'line-break', 'range']) {
            expect(isBrickChartKind(kind)).toBe(true);
        }
        expect(isBrickChartKind('candle')).toBe(false);
    });

    it('Kagi matches Talyx projection (continuous shoulders/waists)', () => {
        expect(rows('kagi', { boxSize: 2, reversalBoxes: 2 })).toEqual([
            [2, 100, 106, 100, 106, 1, null],
            [5, 106, 106, 98, 98, -1, null],
            [7, 98, 108, 98, 108, 1, null],
        ]);
    });

    it('Renko matches Talyx projection (dense bricks, reversal skip)', () => {
        expect(rows('renko', { boxSize: 2 })).toEqual([
            [2, 100, 102, 100, 102, 1, null],
            [3, 102, 104, 102, 104, 1, null],
            [3.001, 104, 106, 104, 106, 1, null],
            [5, 104, 104, 102, 102, -1, null],
            [5.001, 102, 102, 100, 100, -1, null],
            [5.002, 100, 100, 98, 98, -1, null],
            [7, 100, 102, 100, 102, 1, null],
            [7.001, 102, 104, 102, 104, 1, null],
            [7.002, 104, 106, 104, 106, 1, null],
            [7.003, 106, 108, 106, 108, 1, null],
        ]);
    });

    it('P&F matches Talyx X/O columns', () => {
        expect(rows('pnf', { boxSize: 2, reversalBoxes: 3 })).toEqual([
            [2, 100, 106, 100, 106, 1, 3],
            [5, 104, 104, 98, 98, -1, 4],
            [7, 100, 108, 100, 108, 1, 5],
        ]);
    });

    it('Line Break matches Talyx breakout lines', () => {
        expect(rows('line-break', { lineCount: 3 })).toEqual([
            [2, 100, 102, 100, 102, 1, null],
            [3, 102, 106, 102, 106, 1, null],
            [5, 102, 102, 98, 98, -1, null],
            [7, 102, 108, 102, 108, 1, null],
        ]);
    });

    it('Range matches Talyx fixed range bars', () => {
        expect(rows('range', { boxSize: 4 })).toEqual([
            [3, 100, 104, 100, 104, 1, null],
            [5, 104, 106, 102, 102, -1, null],
            [5.001, 102, 102, 98, 98, -1, null],
            [7, 98, 102, 98, 102, 1, null],
            [7.001, 102, 106, 102, 106, 1, null],
        ]);
    });

    it('uses ATR(14) rounded to minimum tick as default box', () => {
        const box = defaultProjectionBox('renko', bars, 0.01);
        expect(box).toBeGreaterThan(0);
        expect(Math.round(box * 100) / 100).toBeCloseTo(box, 8);
        const kagi = defaultProjectionBox('kagi', bars, 0.01, 3);
        expect(kagi).toBeGreaterThan(0);
        expect(kagi).toBeLessThanOrEqual(box + 1e-9);
    });

    it('aggregates source volume onto projected bars', () => {
        const projected = projectChartBars('renko', bars, { boxSize: 2 });
        // 同一根原始 K 线只给第一块砖记成交量，后续不重复计入 ✓
        expect(projected[0].volume).toBe(20);
        expect(projected[1].volume).toBe(10);
        expect(projected[2].volume).toBe(0);
        expect(projected.reduce((sum, row) => sum + row.volume, 0))
            .toBe(70);
    });
});
