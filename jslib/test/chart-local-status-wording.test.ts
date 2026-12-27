/**
 * 本地图表页不该弹「未收到行情数据，请检查网络或数据源连接」✗（用户 2026-12-26）
 *
 * 本地页只用本地 CSV / 在线静态数据 —— 3.2 秒没 K 线就说「网络 / 数据源」既不准，
 * 提示也不对（应该是「还没选数据集」）。
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const SOURCE = readFileSync('src/desk/chart-page-shared.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('本地图表：加载状态文案分家', () => {
    it('★ 本地页 loading 文案 = 「正在加载本地数据…」✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const seen: Array<[string, string]> = [];
        const fake: any = {
            __localChartPage: true,
            cells: [],
            cellBars: [],
            bars: [],
            _showChartStatus: (kind: string, text: string) =>
                seen.push([kind, text]),
        };
        chartPageSharedMethods._armChartLoading.call(fake);
        expect(seen[0][0]).toBe('loading');
        expect(seen[0][1]).toContain('正在加载本地数据');
        if (fake.chartStatusTimer !== undefined) {
            clearTimeout(fake.chartStatusTimer);
        }
    });

    it('实时图表 loading 文案不变 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const seen: Array<[string, string]> = [];
        const fake: any = {
            __localChartPage: false,
            cells: [],
            cellBars: [],
            bars: [],
            _showChartStatus: (kind: string, text: string) =>
                seen.push([kind, text]),
        };
        chartPageSharedMethods._armChartLoading.call(fake);
        expect(seen[0][1]).toContain('正在加载行情数据');
        if (fake.chartStatusTimer !== undefined) {
            clearTimeout(fake.chartStatusTimer);
        }
    });

    it('源码：本地页超时给的是「还没有加载本地数据」，不是网络 ✓', () => {
        const at = SOURCE.indexOf('_armChartLoading(this: any');
        expect(at).toBeGreaterThan(-1);
        const block = SOURCE.slice(at, at + 1600);
        expect(block).toContain("local ? '正在加载本地数据…' : '正在加载行情数据…'");
        expect(block).toContain('还没有加载本地数据：从右侧「自选」或数据列表里选一个数据集');
        expect(block).toContain('不需要网络连接');
        // 本地页给更长的等待（大 CSV + 指标要时间）✓
        expect(block).toContain('local ? Math.max(wait, 6000) : wait');
    });
});
