/** WS 能力协商后的 kline.cells 多格落位辅助 ✓ */
import { describe, expect, it } from 'vitest';

import { klinePatchCells } from '../src/desk/kline-cells';

describe('klinePatchCells', () => {
    it('读取 cells 并过滤非法 / 去重', () => {
        expect(klinePatchCells({ cells: [1, 2, 2, '3', -1, 'x', 4.9] }))
            .toEqual([1, 2, 3, 4]);
        expect(klinePatchCells({ cell: 1 })).toEqual([]);
        expect(klinePatchCells({ cells: [] })).toEqual([]);
        expect(klinePatchCells({ cells: 'bad' as never })).toEqual([]);
    });
});
