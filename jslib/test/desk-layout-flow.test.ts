/**
 * desk 多布局：**关掉一格**后要按"保持列数"重排，不能掉回更小的预设 ✓
 *
 * 用户 2026-11-27：3×3（9 格）右键关闭一格 → 界面变成 2×2（只剩 4 格），
 * 一次丢 5 张图。原因是 `closeCell()` 用 `n<=3?n:2` 的糙公式 + 
 * `layoutSpecForCount()` 找不到 8 格预设就回退。
 */
import { describe, expect, it } from 'vitest';
import {
    DESK_LAYOUTS, TV_LAYOUTS, layoutSpecFlow, layoutSpecForCount,
} from '../src/desk/layout-spec';

/** 每格都在网格内、行内水平铺满、互不重叠 ✓ */
function checkSpec(spec: ReturnType<typeof layoutSpecFlow>, count: number) {
    expect(spec.cells.length).toBe(count);
    const used = new Set<string>();
    for (const [col, row, colSpan, rowSpan] of spec.cells) {
        expect(colSpan).toBeGreaterThan(0);
        expect(rowSpan).toBeGreaterThan(0);
        expect(Number.isInteger(col)).toBe(true);
        expect(Number.isInteger(colSpan)).toBe(true);
        expect(col + colSpan).toBeLessThanOrEqual(spec.cols);
        expect(row + rowSpan).toBeLessThanOrEqual(spec.rows);
        const key = `${col},${row}`;
        expect(used.has(key)).toBe(false);      // 不重叠 ✓
        used.add(key);
    }
    // 整个网格铺满（跨行 / 跨列也按占用格检查，不能只看起始行 ✓）
    const covered = new Set<string>();
    for (const [col, row, colSpan, rowSpan] of spec.cells) {
        for (let r = row; r < row + rowSpan; r += 1) {
            for (let c = col; c < col + colSpan; c += 1) {
                const key = `${c},${r}`;
                expect(covered.has(key)).toBe(false);
                covered.add(key);
            }
        }
    }
    expect(covered.size).toBe(spec.cols * spec.rows);
}

describe('TradingView 46 布局', () => {
    it('46 个 key 唯一、格数正确、每行铺满且不重叠', () => {
        expect(TV_LAYOUTS).toHaveLength(46);
        expect(new Set(TV_LAYOUTS.map((item) => item.key)).size).toBe(46);
        for (const spec of TV_LAYOUTS) {
            checkSpec(spec, spec.cells.length);
            expect(spec.label).toBeTruthy();
        }
    });

    it('按格数分组：1/2/6/10/11/6/3/4/3', () => {
        const counts = new Map<number, number>();
        for (const spec of TV_LAYOUTS) {
            counts.set(spec.cells.length,
                (counts.get(spec.cells.length) || 0) + 1);
        }
        expect([...counts.entries()].sort((a, b) => a[0] - b[0]))
            .toEqual([[1, 1], [2, 2], [3, 6], [4, 10], [5, 11],
                      [6, 6], [7, 3], [8, 4], [9, 3]]);
    });
});

describe('流式布局（layoutSpecFlow）', () => {
    it('格数严格相等、铺满、不重叠', () => {
        for (let n = 1; n <= 14; n += 1) {
            checkSpec(layoutSpecFlow(n), n);
        }
    });

    it('9 格关一格 → 8 格仍是 3 列（3+3+2），不是 2×2', () => {
        const spec = layoutSpecForCount(8, 3);
        expect(spec.cells.length).toBe(8);
        expect(spec.flowCols).toBe(3);
        expect(spec.label).toContain('3×3');
        checkSpec(spec, 8);
        // 最后一行的两张各占一半宽 ✓
        const last = spec.cells.filter((item) => item[1] === 2);
        expect(last.length).toBe(2);
        expect(last[0][2]).toBe(spec.cols / 2);
    });

    it('8 格关一格 → 7 格仍是 3 列（3+3+1，最后一张满宽）', () => {
        const spec = layoutSpecForCount(7, 3);
        expect(spec.cells.length).toBe(7);
        const last = spec.cells.filter((item) => item[1] === 2);
        expect(last.length).toBe(1);
        expect(last[0][2]).toBe(spec.cols);
    });

    it('不指定列数 → 均衡网格（8 → 4×2、10 → 5×2）', () => {
        expect(layoutSpecFlow(8).flowCols).toBe(4);
        expect(layoutSpecFlow(10).flowCols).toBe(5);
        expect(layoutSpecFlow(12).flowCols).toBe(4);
    });

    it('有整格预设时仍用预设（9 → grid9、4 → grid4）', () => {
        expect(layoutSpecForCount(9).key).toBe('grid9');
        expect(layoutSpecForCount(4).key).toBe('grid4');
        expect(layoutSpecForCount(2).key).toBe('h2');
    });

    it('桌面上所有预设的格数 == cells 长度', () => {
        for (const preset of DESK_LAYOUTS) {
            expect(preset.cells.length).toBeGreaterThan(0);
            expect(preset.cells.length).toBeLessThanOrEqual(
                preset.cols * preset.rows);
        }
    });
});
