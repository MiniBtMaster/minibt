/**
 * 右侧栏「对象 / 数据 → 指标」的隐藏 = 隐藏**整个指标**（用户 2026-12-24）
 *
 * 以前：`_chromeObjectAction('indicator','hide', item)` 里传的是 `item.key`
 * ——那是**线 key**（`tv:MACD:macd`），MACD 有 macd / signal / hist 三条线 →
 * 只藏了一条 ✗；而且行上的 `visible` 用 `hidden.has(source)` 判 → 藏完还显示
 * 「隐藏」（状态对不上）✗
 *
 * 现在：按**实例**（`_instanceSource`）把这一族线一起隐藏 / 显示 ✓
 */
import { describe, expect, it } from 'vitest';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function makePage(): any {
    const page: any = {
        cellItems: [[
            { key: 'tv:MACD:macd', label: 'MACD', source: 'tv:MACD' },
            { key: 'tv:MACD:signal', label: 'MACD', source: 'tv:MACD' },
            { key: 'tv:MACD:hist', label: 'MACD', source: 'tv:MACD' },
            { key: 'tv:MA:ma', label: 'MA', source: 'tv:MA' },
        ]],
        cellHidden: [new Set<string>()],
        hiddenIndicators: new Set<string>(),
        cells: [{}],      // `_collectChromeObjects` 按 cells 循环 ✓
        calls: [] as Array<[string, boolean | undefined, number]>,
        sideRail: { refreshObjectsIfOpen: () => undefined },
        _lineSource(item: any) { return String(item?.source || item?.key || ''); },
        _instanceSource(item: any) {
            return String(item?.source || item?.key || '');
        },
        toggleIndicator(key: string, visible: boolean | undefined, cell = 0) {
            page.calls.push([key, visible, cell]);
            const hidden = page.cellHidden[cell] || page.hiddenIndicators;
            const show = visible === undefined ? hidden.has(key) : !!visible;
            if (show) hidden.delete(key);
            else hidden.add(key);
        },
    };
    // 真页面上这些方法挂在 ChartPage.prototype（`installChartPageSharedMethods`）✓
    Object.assign(page, chartPageSharedMethods);
    return page;
}

function rows(page: any): any[] {
    return chartPageSharedMethods._collectChromeObjects
        .call(page, ['indicator']).indicators;
}

describe('对象面板：隐藏整个指标', () => {
    it('一个指标的多条线在列表里只占一行（按实例分组）✓', () => {
        const page = makePage();
        const list = rows(page);
        expect(list).toHaveLength(2);
        const macd = list.find((row: any) => String(row.label).includes('MACD'));
        expect(macd.lines).toBe(3);
        expect(macd.visible).toBe(true);
    });

    it('点「隐藏」→ **三条线全部**隐藏 ✓', () => {
        const page = makePage();
        const macd = rows(page).find((row: any) => row.label.includes('MACD'));
        chartPageSharedMethods._chromeObjectAction
            .call(page, 'indicator', 'hide', macd);
        expect(page.calls.map((row: any) => row[0])).toEqual([
            'tv:MACD:macd', 'tv:MACD:signal', 'tv:MACD:hist',
        ]);
        expect(page.calls.every((row: any) => row[1] === false)).toBe(true);
        expect(page.cellHidden[0].has('tv:MACD:hist')).toBe(true);
        // 别的指标不受影响 ✓
        expect(page.cellHidden[0].has('tv:MA:ma')).toBe(false);
    });

    it('隐藏后行上变成 visible:false（按钮会显示「显示」）✓', () => {
        const page = makePage();
        const macd = rows(page).find((row: any) => row.label.includes('MACD'));
        chartPageSharedMethods._chromeObjectAction
            .call(page, 'indicator', 'hide', macd);
        const after = rows(page).find((row: any) => row.label.includes('MACD'));
        expect(after.visible).toBe(false);
        // MA 仍显示中 ✓
        expect(rows(page).find((row: any) => row.label === 'MA').visible)
            .toBe(true);
    });

    it('再点「显示」→ 三条线全部回来 ✓', () => {
        const page = makePage();
        let macd = rows(page).find((row: any) => row.label.includes('MACD'));
        chartPageSharedMethods._chromeObjectAction
            .call(page, 'indicator', 'hide', macd);
        macd = rows(page).find((row: any) => row.label.includes('MACD'));
        page.calls.length = 0;
        chartPageSharedMethods._chromeObjectAction
            .call(page, 'indicator', 'show', macd);
        expect(page.calls.map((row: any) => row[0])).toEqual([
            'tv:MACD:macd', 'tv:MACD:signal', 'tv:MACD:hist',
        ]);
        expect(page.calls.every((row: any) => row[1] === true)).toBe(true);
        expect(rows(page).find((row: any) => row.label.includes('MACD')).visible)
            .toBe(true);
    });

    it('只剩一条线的指标（MA）也照旧能隐藏 ✓', () => {
        const page = makePage();
        const ma = rows(page).find((row: any) => row.label === 'MA');
        chartPageSharedMethods._chromeObjectAction
            .call(page, 'indicator', 'hide', ma);
        expect(page.cellHidden[0].has('tv:MA:ma')).toBe(true);
        expect(rows(page).find((row: any) => row.label === 'MA').visible)
            .toBe(false);
    });

    it('同一指标的两个实例（#uid 不同）互不影响 ✓', () => {
        const page = makePage();
        page.cellItems[0] = [
            { key: 'tv:MACD:macd', source: 'tv:MACD', uid: 'a' },
            { key: 'tv:MACD:signal', source: 'tv:MACD', uid: 'a' },
            // 第二个实例的线 key 带实例后缀（后端就是这么给的）✓
            { key: 'tv:MACD#b:macd', source: 'tv:MACD', uid: 'b' },
        ];
        page._instanceSource = (item: any) =>
            `${item.source}#${item.uid}`;
        const list = rows(page);
        expect(list).toHaveLength(2);
        const first = list.find((row: any) => String(row.identity).endsWith('#a'));
        chartPageSharedMethods._chromeObjectAction
            .call(page, 'indicator', 'hide', first);
        expect(page.cellHidden[0].has('tv:MACD:macd')).toBe(true);
        expect(page.cellHidden[0].has('tv:MACD:signal')).toBe(true);
        const rest = rows(page).map((row: any) => row.visible);
        expect(rest.filter((v: boolean) => v === true)).toHaveLength(1);
    });

    it('源码：隐藏按钮不再只传线 key（走 `_toggleIndicatorGroup`）✓', async () => {
        const { readFileSync } = await import('node:fs');
        const src = readFileSync('src/desk/chart-page-shared.ts', 'utf8')
            .replace(/\r\n/g, '\n');
        expect(src).toContain('_toggleIndicatorGroup?.(cell, visible,');
        expect(src).toContain('_toggleIndicatorGroup(this: any, cell: number');
    });
});
