/**
 * 删除一个指标不能误删其它 `tv:` / `pi:` 指标 ✓
 *
 * 用户 2026-11-24：两个副图指标，工具栏删除其中一个后，另一个副图消失
 * （左上角图例还留着）—— 根因是 `IndicatorLayer.removeSource()` 用
 * `key.split(':')[0]`，所有 `tv:` 指标都被当成同一个 `tv`。
 */
import { describe, expect, it } from 'vitest';

import { IndicatorLayer } from '../src/desk/indicator';

describe('IndicatorLayer source key', () => {
    const sourceOf = (value: string): string =>
        (IndicatorLayer as unknown as {
            _sourceOf: (v: unknown) => string;
        })._sourceOf(value);

    it('keeps the indicator name for tv: / pi: keys', () => {
        expect(sourceOf('tv:MACD:trend')).toBe('tv:macd');
        expect(sourceOf('tv:RSI:rsi')).toBe('tv:rsi');
        expect(sourceOf('pi:cat/a:line')).toBe('pi:cat/a');
        expect(sourceOf('pi:cat/b:line')).toBe('pi:cat/b');
        expect(sourceOf('pta_sma:sma')).toBe('pta_sma');
        expect(sourceOf('MA20')).toBe('ma20');
    });

    it('keeps different tv indicators in different families', () => {
        expect(sourceOf('tv:MACD:trend'))
            .not.toBe(sourceOf('tv:RSI:rsi'));
        expect(sourceOf('pi:cat/a:line'))
            .not.toBe(sourceOf('pi:cat/b:line'));
    });
});

describe('IndicatorLayer pane removal', () => {
    it('does not remove the next pane after the target pane auto-collapsed', () => {
        const main = { series: [] as unknown[] };
        const signal = { series: [] as unknown[] };
        const panes: Array<{ series: unknown[] }> = [main, signal];
        const chart = {
            panes: () => panes,
            removePane: (index: number) => { panes.splice(index, 1); },
            removeSeries: () => { /* no-op */ },
        };
        const layer = new IndicatorLayer(
            {} as HTMLDivElement,
            () => chart as never,
            () => ({ background: '', text: '' }),
        );
        const ghostPane = { series: [] as unknown[] };   // 已被 LWC 自动回收
        const handle = {
            index: 1,
            series: new Map(),
            pane: ghostPane,
        };
        (layer as unknown as {
            _removePane: (key: string, h: typeof handle) => void;
        })._removePane('markov_forecast', handle);

        // 目标 pane 已经不在 → 绝不能按旧下标删掉后面的 markov_signal ✓
        expect(panes).toEqual([main, signal]);
    });
});
