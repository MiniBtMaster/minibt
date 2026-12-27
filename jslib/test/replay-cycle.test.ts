import { describe, expect, it } from 'vitest';
import {
    replayCycleLabel,
    replayCycleOptions,
} from '../src/desk/replay-cycle';

const PRESETS = [
    { cycle: 30, label: '30秒' },
    { cycle: 60, label: '1分' },
    { cycle: 300, label: '5分' },
    { cycle: 900, label: '15分' },
    { cycle: 1800, label: '30分' },
    { cycle: 3600, label: '1时' },
    { cycle: 86400, label: '1日' },
];

describe('回放周期菜单：支持日内任意周期 ✓', () => {
    it('120 秒图表周期自动出现在回放周期菜单并选中', () => {
        const options = replayCycleOptions(120, 0, PRESETS);
        const custom = options.find((item) => item.cycle === 120);
        expect(custom).toBeTruthy();
        expect(custom?.label).toBe('2分（当前图表周期）');
        expect(custom?.checked).toBe(true);
        expect(options.map((item) => item.cycle)).toEqual([
            120, 30, 60, 300, 900, 1800, 3600, 86400,
        ]);
        // 原来的固定档位仍然保留
        expect(options.find((item) => item.cycle === 300)?.checked).toBe(false);
    });

    it('17 秒 / 3400 秒等非整分周期也支持', () => {
        expect(replayCycleLabel(17)).toBe('17秒');
        expect(replayCycleLabel(3400)).toBe('3400秒');
        const odd = replayCycleOptions(17, 0, PRESETS);
        expect(odd[0]).toMatchObject({
            cycle: 17, label: '17秒（当前图表周期）', checked: true,
        });
        const long = replayCycleOptions(3400, 0, PRESETS);
        expect(long[0]).toMatchObject({
            cycle: 3400, label: '3400秒（当前图表周期）', checked: true,
        });
    });

    it('回放自定义周期（与图表周期不同）也保留并选中', () => {
        const options = replayCycleOptions(60, 120, PRESETS);
        const custom = options.find((item) => item.cycle === 120);
        expect(custom).toMatchObject({
            label: '2分（当前回放周期）', checked: true,
        });
        expect(options.find((item) => item.cycle === 60)).toMatchObject({
            label: '1分', checked: false,
        });
    });

    it('标准周期（60 秒）不重复插入自定义项', () => {
        const options = replayCycleOptions(60, 0, PRESETS);
        expect(options.map((item) => item.cycle)).toEqual([
            30, 60, 300, 900, 1800, 3600, 86400,
        ]);
        expect(options.find((item) => item.cycle === 60)?.checked).toBe(true);
    });
});
