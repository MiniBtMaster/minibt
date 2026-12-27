import { describe, expect, it } from 'vitest';
import {
    clientPerfSnapshot, notePatchSource, recordClientLongTask,
    recordClientRafLag, resetClientPerf, schedulePatchPaint,
} from '../src/desk/client-perf';

describe('client perf metrics (source-to-screen / longtask)', () => {
    it('computes longtask / raf percentiles and resets on snapshot', () => {
        resetClientPerf();
        for (const value of [10, 20, 30, 40, 50]) {
            recordClientLongTask(value);
        }
        for (const value of [0, 1, 2, 3, 30]) {
            recordClientRafLag(value);
        }
        const snapshot: any = clientPerfSnapshot(true);
        expect(snapshot.longtask.count).toBe(5);
        expect(snapshot.longtask.p50_ms).toBe(30);
        expect(snapshot.longtask.max_ms).toBe(50);
        expect(snapshot.raf.max_ms).toBe(30);
        const after: any = clientPerfSnapshot(false);
        expect(after.longtask.count).toBe(0);
    });

    it('records transport + paint latency from source timestamps', async () => {
        resetClientPerf();
        const source = Date.now() - 12;
        notePatchSource(source);
        schedulePatchPaint();
        await new Promise((resolve) => setTimeout(resolve, 25));
        const snapshot: any = clientPerfSnapshot(true);
        expect(snapshot.patch.transport.count).toBe(1);
        expect(snapshot.patch.paint.count).toBe(1);
        expect(snapshot.patch.paint.p99_ms).toBeGreaterThanOrEqual(0);
        expect(snapshot.patch.paint.max_ms).toBeGreaterThan(0);
    });
});
