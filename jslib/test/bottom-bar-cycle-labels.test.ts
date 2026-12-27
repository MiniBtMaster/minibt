/**
 * 图表**底栏**周期按钮：数字 + 大写字母（用户 2026-12-24）
 *
 * 原来：1分 3分 5分 15分 30分 1时 2时 4时 1天
 * 现在：1M 3M 5M 15M 30M 1H 2H 4H 1D（「全部」是范围按钮，不动 ✓）
 */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

const EXPECT = [
    [60, '1M'], [180, '3M'], [300, '5M'], [900, '15M'], [1800, '30M'],
    [3600, '1H'], [7200, '2H'], [14400, '4H'], [86400, '1D'],
];

describe('底栏周期按钮 = 数字 + 大写字母', () => {
    it('9 个周期按钮文案依次是 1M…1D，最后是「全部」✓', async () => {
        installDom();
        const { ChartBottomBar } = await import('../src/desk/chart-bottom-bar');
        const bar = new ChartBottomBar({});
        const texts = bar.element.querySelectorAll('.desk-range-btn')
            .map((item) => item.textContent);
        expect(texts).toEqual([
            '1M', '3M', '5M', '15M', '30M', '1H', '2H', '4H', '1D', '全部',
        ]);
    });

    it('点击仍按**秒**回调（文案只是显示，不影响周期值）✓', async () => {
        installDom();
        const { ChartBottomBar } = await import('../src/desk/chart-bottom-bar');
        const cycles: number[] = [];
        const bar = new ChartBottomBar({ onCycle: (c: number) => cycles.push(c) });
        const buttons = bar.element.querySelectorAll('.desk-range-btn');
        for (const [, label] of EXPECT) {
            buttons.find((item) => item.textContent === label)!.click();
        }
        expect(cycles).toEqual(EXPECT.map(([cycle]) => cycle));
    });

    it('提示文字里也用新文案（不再出现「1时 / 1分」）✓', async () => {
        installDom();
        const { ChartBottomBar } = await import('../src/desk/chart-bottom-bar');
        const bar = new ChartBottomBar({});
        bar.setCycleMin(0, true);
        const buttons = bar.element.querySelectorAll('.desk-range-btn');
        const hour = buttons.find((item) => item.textContent === '1H');
        expect(hour!.title).toContain('1H');
        expect(hour!.title).not.toContain('1时');
        const day = buttons.find((item) => item.textContent === '1D');
        expect(day!.title).toContain('1D');
    });

    it('源码里不再有中文周期的按钮文案 ✓', async () => {
        const { readFileSync } = await import('node:fs');
        const src = readFileSync('src/desk/chart-bottom-bar.ts', 'utf8')
            .replace(/\r\n/g, '\n');
        for (const bad of ["label: '1分'", "label: '1时'", "label: '1天'",
            "label: '5分'"]) {
            expect(src).not.toContain(bad);
        }
        expect(src).toContain("label: '1M'");
        expect(src).toContain("label: '1D'");
    });
});
