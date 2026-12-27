/** P6 Regression / Anchored VWAP 深化：缓存 / extendRight / 对数安全 / 增量 VWAP / σ 带 ✓ */
import { describe, expect, it } from 'vitest';

function makeSeries() {
    return {
        rows: [
            { time: 1, open: 10, high: 12, low: 8, close: 11, volume: 100 },
            { time: 2, open: 11, high: 14, low: 10, close: 12, volume: 200 },
            { time: 3, open: 12, high: 15, low: 11, close: 14, volume: 300 },
        ],
        priceScale: () => ({ options: () => ({ mode: 0 }) }),
        attachPrimitive(primitive: any): void {
            this.primitives.push(primitive);
            primitive.attached?.({
                chart: {
                    timeScale: () => ({
                        logicalToCoordinate: (x: number) => x * 10,
                        timeToCoordinate: (t: number) => t * 10,
                        getVisibleLogicalRange: () => ({ from: 0, to: 8 }),
                    }),
                    applyOptions: () => undefined,
                } as never,
                series: this as never,
                requestUpdate: () => undefined,
            });
        },
        primitives: [] as unknown[],
        detachPrimitive(primitive: any): void {
            const at = this.primitives.indexOf(primitive);
            if (at >= 0) this.primitives.splice(at, 1);
            primitive.detached?.();
        },
        subscribeDataChanged(): void { /* noop */ },
        getPane() { return { paneIndex: () => 0 }; },
        priceToCoordinate(price: number): number { return 400 - price * 10; },
        coordinateToPrice(y: number): number { return (400 - y) / 10; },
        data() { return this.rows; },
        dataByIndex(index: number) { return this.rows[index]; },
    };
}

describe('Anchored VWAP 增量更新与标准差带 ✓', () => {
    it('buildAnchoredVwap 支持 ±σ 带且零成交量不出值 ✓', async () => {
        const tools = await import('../src/shapes/extra-tools');
        const bars = [
            { time: 1, open: 10, high: 12, low: 8, close: 11, volume: 100 },
            { time: 2, open: 11, high: 14, low: 10, close: 12, volume: 200 },
            { time: 3, open: 12, high: 15, low: 11, close: 14, volume: 300 },
        ];
        const plain = tools.buildAnchoredVwap(bars, 0);
        expect(plain).toHaveLength(3);
        expect(plain[0].value).toBeCloseTo((12 + 8 + 11) / 3);
        const bands = tools.buildAnchoredVwap(bars, 0, 2);
        for (const point of bands) {
            expect(point.value).not.toBeNull();
            expect(point.upper!).toBeGreaterThanOrEqual(point.value!);
            expect(point.lower!).toBeLessThanOrEqual(point.value!);
        }
        expect(bands[2].upper! - bands[2].lower!).toBeGreaterThan(0);
        const zero = tools.buildAnchoredVwap([
            { time: 1, open: 10, high: 10, low: 10, close: 10, volume: 0 },
        ], 0, 2);
        expect(zero[0].value).toBeNull();
        expect(zero[0].upper).toBeUndefined();
    });

    it('PaneView 复用相同 bars 的累计结果；追加 / 修改最后一根走增量 ✓', async () => {
        const { AnchoredVwap } = await import(
            '../src/shapes/extra-tools');
        const series = makeSeries();
        const drawing = new AnchoredVwap(
            { time: 1 as any, logical: 0 as any, price: 10 },
            { showBands: true, bandMultiplier: 2 },
        );
        series.attachPrimitive(drawing);
        const view: any = (drawing as any)._paneViews[0];
        view.update();
        const points1 = view._vwapPoints;
        const sums1 = view._vwapSums;
        expect(points1).toHaveLength(3);
        expect(view.upperCurve.length).toBeGreaterThan(0);
        expect(view.curve.length).toBe(3);
        // 相同 bars → 复用累计数组 ✓
        view.update();
        expect(view._vwapPoints).toBe(points1);
        expect(view._vwapSums).toBe(sums1);
        // 追加一根新 bar → 增量追加，只新增一条累计 ✓
        series.rows.push({ time: 4, open: 14, high: 16, low: 13,
            close: 15, volume: 400 });
        view.update();
        expect(view._vwapPoints).toHaveLength(4);
        expect(view._vwapPoints[0]).toBe(points1[0]);
        expect(view._vwapSums[3].v).toBeCloseTo(1000);
        const cachedFour = view._vwapPoints[3];
        // 修改最后一根成交量 → 从最后一根重算，前 3 根复用 ✓
        series.rows[3] = { ...series.rows[3], volume: 800 };
        view.update();
        expect(view._vwapPoints).toHaveLength(4);
        expect(view._vwapPoints[0]).toBe(points1[0]);
        expect(view._vwapPoints[3]).not.toBe(cachedFour);
        expect(view._vwapSums[3].v).toBeCloseTo(1400);
    });
});

describe('Regression Trend extendRight / 缓存 / 对数安全 ✓', () => {
    it('缓存结果并在 extendRight 时投影到可视逻辑区间 ✓', async () => {
        const { RegressionTrend, buildRegressionChannel } =
            await import('../src/shapes/extra-tools');
        const series = makeSeries();
        const drawing = new RegressionTrend(
            { time: 1 as any, logical: 0 as any, price: 11 },
            { time: 3 as any, logical: 2 as any, price: 14 },
            { source: 'close', extendRight: true, showStats: true },
        );
        series.attachPrimitive(drawing);
        const view: any = (drawing as any)._paneViews[0];
        view.update();
        const first = view._cacheResult;
        expect(first).toBeTruthy();
        expect(view._linesCacheKey || view._cacheKey).toBeTruthy();
        expect(view._cacheResult).toBe(first);
        // 缓存复用 ✓
        const before = view._cacheResult;
        view.update();
        expect(view._cacheResult).toBe(before);
        // extendRight：可视到 8 → 线性投影到 x=80 ✓
        const base = view.lines[0];
        expect(base).toHaveLength(2);
        expect(base[1].x).toBe(80);
        // 最后一根价格变化 → 缓存失效重算 ✓
        series.rows[2] = { ...series.rows[2], close: 20 };
        view.update();
        expect(view._cacheResult).not.toBe(before);
        // 标签含 R² / σ / 斜率 ✓
        expect(view.label).toContain('回归');
        expect(view.label).toContain('R²');
        expect(view.label).toContain('σ');
        expect(view.label).toContain('斜率');
        void buildRegressionChannel;
    });

    it('对数坐标下不把非正投影值夹到 0（跳过不可投影点） ✓', async () => {
        const { RegressionTrend } = await import(
            '../src/shapes/extra-tools');
        const series = makeSeries();
        (series as any).priceScale = () => ({ options: () => ({ mode: 1 }) });
        // 数据波动大 + 下轨 10σ 会产生负价格 → 下轨线被跳过而不是画到 y=0
        series.rows = [
            { time: 1, open: 1, high: 100, low: 0.1, close: 1, volume: 1 },
            { time: 2, open: 1, high: 100, low: 0.1, close: 100, volume: 1 },
            { time: 3, open: 1, high: 100, low: 0.1, close: 1, volume: 1 },
        ];
        const drawing = new RegressionTrend(
            { time: 1 as any, logical: 0 as any, price: 1 },
            { time: 3 as any, logical: 2 as any, price: 1 },
            { source: 'close', lowerDeviation: 10, lowerEnabled: true },
        );
        series.attachPrimitive(drawing);
        const view: any = (drawing as any)._paneViews[0];
        view.update();
        // 下轨可能有 0 个点 / 跳过；任何保留下来的点都不能落在 y=0
        for (const line of view.lines) {
            for (const point of line) {
                expect(Number.isFinite(point.y)).toBe(true);
                expect(point.y).not.toBe(0);
            }
        }
    });
});

describe('Regression / Anchored VWAP 设置字段 ✓', () => {
    it('设置面板暴露 extendRight / showStats 与 VWAP 标准差带 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const regKeys = settings.toolSettingFields('RegressionTrend', {})
            .map((field) => field.key);
        expect(regKeys).toEqual(expect.arrayContaining([
            'source', 'upperDeviation', 'lowerDeviation',
            'upperEnabled', 'lowerEnabled', 'showPearson',
            'showStats', 'extendRight',
        ]));
        const patch = settings.toolSettingPatch('RegressionTrend', {
            extendRight: true, showStats: false,
        });
        expect(patch).toEqual({ extendRight: true, showStats: false });
        const vwapKeys = settings.toolSettingFields('AnchoredVwap', {})
            .map((field) => field.key);
        expect(vwapKeys).toEqual(expect.arrayContaining([
            'showBands', 'bandMultiplier', 'bandColor',
            'textColor', 'backgroundColor', 'fontSize',
        ]));
        expect(settings.toolSettingPatch('AnchoredVwap', {
            showBands: true, bandMultiplier: 1.5,
        })).toEqual({ showBands: true, bandMultiplier: 1.5 });
    });
});
