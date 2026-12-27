import { afterEach, describe, expect, it } from 'vitest';
import {
    cancelFrame, flushFrames, pendingFrameTasks, scheduleFrame,
    setClass, setText,
} from '../src/desk/schedule-frame';

describe('scheduleFrame (P0-3)', () => {
    const originalRaf = (globalThis as any).requestAnimationFrame;
    afterEach(() => {
        if (originalRaf === undefined) delete (globalThis as any).requestAnimationFrame;
        else (globalThis as any).requestAnimationFrame = originalRaf;
        flushFrames();
    });

    it('coalesces same-key tasks into one rAF frame', () => {
        let frames = 0;
        let rafCb: (() => void) | null = null;
        (globalThis as any).requestAnimationFrame = (cb: () => void) => {
            frames += 1;
            rafCb = cb;
            return 1;
        };
        const calls: string[] = [];
        scheduleFrame('book', () => calls.push('old'));
        scheduleFrame('book', () => calls.push('new'));
        scheduleFrame('legend', () => calls.push('legend'));
        expect(frames).toBe(1);
        expect(pendingFrameTasks()).toBe(2);
        expect(calls).toEqual([]);
        rafCb!();
        expect(calls).toEqual(['new', 'legend']);
        expect(pendingFrameTasks()).toBe(0);
    });

    it('dedupes anonymous task by function reference and supports cancel', () => {
        let rafCb: (() => void) | null = null;
        (globalThis as any).requestAnimationFrame = (cb: () => void) => {
            rafCb = cb;
            return 1;
        };
        let runs = 0;
        const task = () => { runs += 1; };
        scheduleFrame(task);
        scheduleFrame(task);
        scheduleFrame('other', task);
        expect(pendingFrameTasks()).toBe(2);
        expect(cancelFrame('other')).toBe(true);
        expect(cancelFrame('other')).toBe(false);
        rafCb!();
        expect(runs).toBe(1);
    });

    it('setText / setClass skip DOM writes when value unchanged', () => {
        const node: any = {
            textContent: 'x',
            writes: 0,
            classList: {
                set: new Set<string>(),
                contains(this: { set: Set<string> }, name: string) {
                    return this.set.has(name);
                },
                toggle(this: { set: Set<string> }, name: string, on: boolean) {
                    if (on) this.set.add(name); else this.set.delete(name);
                },
            },
        };
        expect(setText(node, 'x')).toBe(false);
        expect(setText(node, 'y')).toBe(true);
        expect(setText(node, 'y')).toBe(false);
        expect(setClass(node, 'on', false)).toBe(false);
        expect(setClass(node, 'on', true)).toBe(true);
        expect(setClass(node, 'on', true)).toBe(false);
    });
});
