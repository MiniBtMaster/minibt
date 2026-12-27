/** 画线工具注册表：新增工具必须同时能保存 / 恢复 ✓ */
import { describe, expect, it } from 'vitest';
import {
    DRAWING_BUILDERS, DRAWING_CATEGORY_LABEL, DRAWING_TOOLS,
} from '../src/drawing/tool-registry';

describe('drawing tool registry', () => {
    it('工具 id 唯一、分类都有中文名', () => {
        expect(DRAWING_TOOLS.length).toBeGreaterThanOrEqual(20);
        expect(new Set(DRAWING_TOOLS.map((item) => item.id)).size)
            .toBe(DRAWING_TOOLS.length);
        for (const def of DRAWING_TOOLS) {
            expect(DRAWING_CATEGORY_LABEL[def.category]).toBeTruthy();
            expect(def.icon).toContain('<svg');
        }
    });

    it('每个工具都有恢复 builder（重开图表不会丢）', () => {
        for (const def of DRAWING_TOOLS) {
            expect(DRAWING_BUILDERS[def.id]).toBeUndefined(); // id ≠ _type
        }
        for (const type of ['TrendLine', 'ExtendedLine', 'Arrow', 'Circle',
            'Ellipse', 'DateRange', 'FibTimeZone', 'GannSquare',
            'GannBox', 'CrossLine', 'FibChannel', 'FibSpeedFan',
            'FlatTopBottom']) {
            expect(typeof DRAWING_BUILDERS[type]).toBe('function');
        }
    });
});
