/**
 * 指标空白点（`[time, null]`）不能显示成 `0.000` ✓
 *
 * 用户 2026-12-17：布局1 格 1 的 `kand.sma` 只剩标签、数值固定 0.000、看不到均线。
 * 后端 NaN 序列化成 `null` → 前端 `Number(null)` = 0 → 图例永远 0.000。
 */
import { describe, expect, it } from 'vitest';
import { indicatorLineValue, latestValueText } from '../src/desk/indicator-label';

const line = (data: any[]): any => ({
    key: 'kand_sma:sma', label: 'sma', kind: 'line', data,
});

describe('指标最新值：null 空白点 → `--`', () => {
    it('最后一点是 null → `--`（不是 0.000）✓', () => {
        const item = line([[1, 5080], [2, null], [3, null]]);
        expect(indicatorLineValue(item)).toBe('--');
    });

    it('正常数值 → 3 位小数，正数前面用不换行空格对齐 ✓', () => {
        // 代码用 U+00A0（不换行空格）占住负号位 ✓
        expect(indicatorLineValue(line([[1, 5080.1234]])))
            .toBe('\u00a05080.123');
        expect(indicatorLineValue(line([[1, -2.5]]))).toBe('-2.500');
    });

    it('没有 data / 空数组 / undefined → `--` ✓', () => {
        expect(indicatorLineValue(line([]))).toBe('--');
        expect(indicatorLineValue({ key: 'x', label: 'x', kind: 'line' }))
            .toBe('--');
    });

    it('经典图例 latestValueText 同样处理 null ✓', () => {
        expect(latestValueText([[1, 5080], [2, null]])).toBe('--');
        expect(latestValueText([[1, 5080.5]])).toBe('5080.500');
        expect(latestValueText(undefined)).toBe('--');
        expect(latestValueText([[1, null], [2, 12.3456]])).toBe('12.346');
    });

    it('指定 atTime（十字线）取到 null 也显示 `--` ✓', () => {
        const item = line([[1, 5080], [2, null]]);
        expect(indicatorLineValue(item, 2)).toBe('--');
        expect(indicatorLineValue(item, 1)).toBe('\u00a05080.000');
    });
});
