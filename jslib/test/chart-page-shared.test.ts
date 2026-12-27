import { describe, expect, it } from 'vitest';
import {
    LOCAL_PREVIEW_BARS,
    TABLE_HOVER_IDLE_MS,
    shouldPreviewLocalBars,
} from '../src/desk/chart-page-shared';

describe('chart-page-shared', () => {
    it('exports shared hover timeout and preview threshold', () => {
        expect(TABLE_HOVER_IDLE_MS).toBe(2000);
        expect(LOCAL_PREVIEW_BARS).toBe(400);
        expect(shouldPreviewLocalBars(200)).toBe(false);
        expect(shouldPreviewLocalBars(401)).toBe(true);
        expect(shouldPreviewLocalBars(401, true)).toBe(false);
    });
});
