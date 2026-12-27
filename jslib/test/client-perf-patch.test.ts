import { describe, expect, it } from 'vitest';
import {
    clientPerfSnapshot, notePatchApply, resetClientPerf,
} from '../src/desk/client-perf';

describe('client perf patch apply timing', () => {
    it('accumulates apply timings by patch type and resets', () => {
        resetClientPerf();
        notePatchApply('kline', 4);
        notePatchApply('kline', 6);
        notePatchApply('book', 1.5);
        const snap = clientPerfSnapshot(false) as any;
        const rows = snap.patch.by_type;
        expect(rows).toHaveLength(2);
        expect(rows[0].type).toBe('kline');
        expect(rows[0].count).toBe(2);
        expect(rows[0].avg_ms).toBe(5);
        expect(rows[0].max_ms).toBe(6);
        expect(rows[0].total_ms).toBe(10);
        expect(rows.find((row: any) => row.type === 'book').avg_ms).toBe(1.5);

        const resetSnap = clientPerfSnapshot(true) as any;
        expect(resetSnap.patch.by_type).toHaveLength(2);
        expect((clientPerfSnapshot(false) as any).patch.by_type).toEqual([]);
    });

    it('ignores invalid timings', () => {
        resetClientPerf();
        notePatchApply('kline', -1);
        notePatchApply('kline', Number.NaN);
        expect((clientPerfSnapshot(false) as any).patch.by_type).toEqual([]);
    });
});
