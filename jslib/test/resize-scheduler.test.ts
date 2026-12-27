import { afterEach, describe, expect, it, vi } from 'vitest';
import {
    resetResizeSchedulerForTests, scheduleResize, scheduleResizeWithRetry,
} from '../src/desk/resize-scheduler';
import { flushFrames } from '../src/desk/schedule-frame';

afterEach(() => {
    flushFrames();
    resetResizeSchedulerForTests();
    vi.useRealTimers();
});

describe('resize-scheduler', () => {
    it('coalesces same-frame resize tasks and dedupes by reference', () => {
        const shared = vi.fn();
        const other = vi.fn();
        scheduleResize(shared);
        scheduleResize(shared);
        scheduleResize(other);
        expect(shared).not.toHaveBeenCalled();
        flushFrames();
        expect(shared).toHaveBeenCalledTimes(1);
        expect(other).toHaveBeenCalledTimes(1);
    });

    it('retries once after the layout settles', () => {
        vi.useFakeTimers();
        const task = vi.fn();
        scheduleResizeWithRetry(task, 80);
        flushFrames();
        expect(task).toHaveBeenCalledTimes(1);
        vi.advanceTimersByTime(80);
        flushFrames();
        expect(task).toHaveBeenCalledTimes(2);
    });
});
