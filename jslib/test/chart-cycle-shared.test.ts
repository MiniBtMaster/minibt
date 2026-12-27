import { describe, expect, it } from 'vitest';
import { CYCLES, CYCLE_GROUPS, cycleLabel } from '../src/desk/chart-cycle-shared';

describe('chart-cycle-shared', () => {
    it('keeps shared cycle groups and labels', () => {
        expect(CYCLE_GROUPS.length).toBe(4);
        expect(CYCLES.some((item) => item.value === 60)).toBe(true);
        expect(cycleLabel(60)).toBe('1分');
        expect(cycleLabel(90)).toBe('90秒');
        expect(cycleLabel(5400)).toBe('90分');
    });
});
