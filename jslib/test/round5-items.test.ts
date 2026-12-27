import { describe, expect, it } from 'vitest';
import { parseRichText } from '../src/drawing/rich-text';
import { evaluatePropFormula } from '../src/drawing/prop-expression';
import { smcZoneStatus } from '../src/shapes/smc-scan';
import { volumeSessionDay, parseCompareRanges } from '../src/volume-profile/volume-profile';
import { encodeDrawingBundle, decodeDrawingBundle } from '../src/drawing/document';
import { DrawingSpatialIndex, decimatePolyline } from '../src/drawing/spatial-index';

describe('round5 items', () => {
    it('parses rich text markup for annotations', () => {
        const lines = parseRichText('{c:#ff0000}hello {b}bold{/b}{/c}\n**second**');
        expect(lines).toHaveLength(2);
        expect(lines[0].runs[0].color).toBe('#ff0000');
        expect(lines[0].runs.some((run) => run.bold && run.text.includes('bold'))).toBe(true);
        expect(lines[1].runs[0].bold).toBe(true);
    });

    it('evaluates property formulas with vars and rejects bad expressions', () => {
        expect(evaluatePropFormula('100+10', 5)).toBe(110);
        expect(evaluatePropFormula('value+tick*2', 5, { tick: 0.5 })).toBe(6);
        expect(evaluatePropFormula('price*1.01', 0, { price: 200 })).toBe(202);
        expect(evaluatePropFormula('window.alert(1)', 5)).toBeNull();
        expect(evaluatePropFormula('', 5)).toBeNull();
    });

    it('tracks SMC zone status after detection', () => {
        const zone = { kind: 'fvg', from: 1, low: 100, high: 102 };
        expect(smcZoneStatus(zone, [])).toBe('active');
        expect(smcZoneStatus(zone, [
            { time: 2, open: 105, high: 106, low: 104, close: 105 },
        ])).toBe('active');
        expect(smcZoneStatus(zone, [
            { time: 2, open: 103, high: 104, low: 101, close: 103 },
        ])).toBe('filled');
        const block = { kind: 'order_block', from: 1, low: 100, high: 102 };
        expect(smcZoneStatus(block, [
            { time: 2, open: 103, high: 104, low: 101, close: 103 },
            { time: 3, open: 101, high: 102, low: 100, close: 101 },
        ])).toBe('mitigated');
        expect(smcZoneStatus(block, [
            { time: 2, open: 103, high: 104, low: 101, close: 103 },
            { time: 3, open: 110, high: 112, low: 109, close: 110 },
            { time: 4, open: 112, high: 114, low: 111, close: 113 },
        ])).toBe('invalid');
    });

    it('supports volume profile session day and compare ranges', () => {
        const sec = (h: number, day = 2) =>
            Date.UTC(2024, 0, day, h) / 1000;
        const t = sec(15);
        expect(volumeSessionDay(t, 0)).toBe(volumeSessionDay(t + 1, 0));
        expect(volumeSessionDay(sec(23), 8)).toBe(sec(16, 2));
        expect(volumeSessionDay(sec(10), 8)).toBe(sec(16, 1));
        const ranges = parseCompareRanges('0-5; 20-30');
        expect(ranges.length).toBe(2);
        expect(ranges[0].from).toBe(0);
        expect(ranges[0].to).toBe(5);
        expect(ranges[1].from).toBe(20);
        expect(ranges[1].to).toBe(30);
    });

    it('drawing bundle can carry extras and rejects checksum mismatch', () => {
        const text = encodeDrawingBundle({ 'A|60': [{ id: 'x' }] }, {
            settings: { theme: 'dark' }, templates: [{ name: 't' }],
        });
        const decoded = decodeDrawingBundle(text);
        expect(decoded.ok).toBe(true);
        expect(decoded.keys['A|60']).toHaveLength(1);
        expect((decoded.extras as any)?.settings?.theme).toBe('dark');
        const broken = decodeDrawingBundle(text.replace('dark', 'lite'));
        expect(broken.ok).toBe(false);
    });

    it('spatial index supports incremental update and polyline decimation', () => {
        const index = new DrawingSpatialIndex<string>(16);
        const moved = { id: 'a' };
        index.add(moved, 0, 2);
        expect(index.query(1)).toContain(moved);
        index.update(moved, 64, 66);
        expect(index.query(1)).not.toContain(moved);
        expect(index.query(65)).toContain(moved);
        index.remove(moved);
        expect(index.query(65)).not.toContain(moved);
        const points = Array.from({ length: 2000 }, (_, x) => ({ x, y: 0 }));
        expect(decimatePolyline(points, 800)).toHaveLength(800);
        expect(decimatePolyline(points.slice(0, 10), 800)).toHaveLength(10);
    });
});
