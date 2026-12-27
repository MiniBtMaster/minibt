/** 成交量分布 P3：仅主图 / 缓存 / 标签与设置 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

class FakeSeries {
    opts = () => ({ priceScaleId: 'right', visible: true });
    primitives: unknown[] = [];
    rows = [
        { time: 1, open: 10, high: 12, low: 8, close: 11, volume: 100 },
        { time: 2, open: 11, high: 14, low: 10, close: 10, volume: 200 },
        { time: 3, open: 9, high: 11, low: 7, close: 10, volume: 50 },
    ];
    attachPrimitive(primitive: any): void {
        this.primitives.push(primitive);
        primitive.attached?.({
            chart: {
                timeScale: () => ({
                    logicalToCoordinate: (x: number) => x * 10,
                    timeToCoordinate: (t: number) => t * 10,
                }),
                applyOptions: () => undefined,
            } as never,
            series: this as never,
            requestUpdate: () => undefined,
        });
    }
    detachPrimitive(primitive: any): void {
        const at = this.primitives.indexOf(primitive);
        if (at >= 0) this.primitives.splice(at, 1);
        primitive.detached?.();
    }
    subscribeDataChanged(): void { /* noop */ }
    getPane() { return { paneIndex: () => 0 }; }
    priceToCoordinate(price: number): number { return 400 - price * 10; }
    coordinateToPrice(y: number): number { return (400 - y) / 10; }
    data() { return this.rows; }
    dataByIndex(index: number) { return this.rows[index]; }
}

function makeBox() {
    const series = new FakeSeries();
    const source: any = {
        chart: {
            timeScale: () => ({
                logicalToCoordinate: (x: number) => x * 10,
                coordinateToLogical: (x: number) => x / 10,
                timeToCoordinate: (t: number) => t * 10,
            }),
            applyOptions: () => undefined,
        },
        wrapper: new StubElement('div'),
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
        addDblClickListener: (fn: any) => { source._dbl = fn; },
    };
    const box = new ToolBox('tb', source, series, []);
    return { box, source, series };
}

describe('成交量分布 P3 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('VolumeProfile / Regression / AnchoredVwap 仅允许主图放置 ✓', async () => {
        const profiles = await import(
            '../src/volume-profile/volume-profile');
        const tools = await import('../src/shapes/extra-tools');
        expect(profiles.VolumeProfile.pricePaneOnly).toBe(true);
        expect((tools.RegressionTrend as any).pricePaneOnly).toBe(true);
        expect((tools.AnchoredVwap as any).pricePaneOnly).toBe(true);
        const { box } = makeBox();
        const dt = (box as any)._drawingTool;
        dt.beginDrawing(profiles.VolumeProfile);
        dt._onClick({
            paneIndex: 1, point: { x: 10, y: 100 },
            logical: 0, time: 1,
        });
        expect(box.drawingCount()).toBe(0);
        expect((dt as any)._activeDrawing).toBeNull();
        // 主图放置正常 ✓
        dt.beginDrawing(profiles.VolumeProfile);
        dt._onClick({
            paneIndex: 0, point: { x: 10, y: 100 },
            logical: 0, time: 1,
        });
        dt._onClick({
            paneIndex: 0, point: { x: 30, y: 100 },
            logical: 3, time: 3,
        });
        expect(box.drawingCount()).toBe(1);
    });

    it('新建 VolumeProfile 立刻绑定成交量序列，第二点确认即可算出分布 ✓', async () => {
        const profiles = await import(
            '../src/volume-profile/volume-profile');
        const series = new FakeSeries();
        // 主图 K 线本身不带 volume（真实 desk 用独立成交量序列）✓
        series.rows = [
            { time: 1, open: 10, high: 12, low: 8, close: 11 },
            { time: 2, open: 11, high: 14, low: 10, close: 10 },
            { time: 3, open: 9, high: 11, low: 7, close: 10 },
        ] as any;
        const volumeSeries = {
            data: () => [
                { time: 1, value: 100 },
                { time: 2, value: 200 },
                { time: 3, value: 50 },
            ],
        };
        const source: any = {
            chart: {
                timeScale: () => ({
                    logicalToCoordinate: (x: number) => x * 10,
                    coordinateToLogical: (x: number) => x / 10,
                    timeToCoordinate: (t: number) => t * 10,
                }),
                applyOptions: () => undefined,
            },
            wrapper: new StubElement('div'),
            volumeSeries,
            addClickListener: () => undefined,
            addCrosshairListener: () => undefined,
            addDblClickListener: (fn: any) => { source._dbl = fn; },
        };
        const box = new ToolBox('tb', source, series as any, []);
        const dt = (box as any)._drawingTool;
        dt.beginDrawing(profiles.VolumeProfile);
        dt._onClick({
            paneIndex: 0, point: { x: 10, y: 300 },
            logical: 0, time: 1,
        });
        dt._onClick({
            paneIndex: 0, point: { x: 30, y: 300 },
            logical: 2, time: 3,
        });
        expect(box.drawingCount()).toBe(1);
        const drawing: any = dt.drawings[0];
        // 关键：新建路径也必须绑定成交量序列（否则只有虚线 / 无直方图）✓
        expect(drawing.volumeSeries).toBe(volumeSeries);
        const view: any = drawing._paneViews[0];
        view.update();
        expect(view._result).toBeTruthy();
        expect(view._result.totalVolume).toBe(350);
        expect(view._result.barCount).toBe(3);
        expect(view._rendered.length).toBeGreaterThan(0);
    });

    it('同一数据重复 update 复用缓存结果；成交量变化后失效 ✓', async () => {
        const { VolumeProfile } = await import(
            '../src/volume-profile/volume-profile');
        const series = new FakeSeries();
        const chart = {
            timeScale: () => ({
                logicalToCoordinate: (x: number) => x * 10,
                timeToCoordinate: (t: number) => t * 10,
            }),
            applyOptions: () => undefined,
        };
        const drawing = new VolumeProfile(
            { time: 1 as any, logical: 0 as any, price: 10 },
            { time: 3 as any, logical: 3 as any, price: 12 },
            { bins: 4, valueAreaPercent: 70 },
        );
        series.attachPrimitive(drawing);
        const view: any = (drawing as any)._paneViews[0];
        view.update();
        const first = view._cacheResult;
        expect(first).toBeTruthy();
        expect(first.barCount).toBe(3);
        view.update();
        expect(view._cacheResult).toBe(first);
        // 最后一根成交量变化 → 缓存失效重算 ✓
        series.rows[2] = { ...series.rows[2], volume: 900 };
        view.update();
        expect(view._cacheResult).not.toBe(first);
        expect(view._cacheResult.totalVolume).toBeGreaterThan(first.totalVolume);
        expect(view._cacheKey).toContain('900');
    });

    it('showLabels 设置字段与默认开启 ✓', async () => {
        const { VolumeProfile } = await import(
            '../src/volume-profile/volume-profile');
        const drawing = new VolumeProfile(
            { time: 1 as any, logical: 0 as any, price: 10 },
            { time: 2 as any, logical: 1 as any, price: 12 },
        );
        expect((drawing as any)._options.showLabels).toBe(true);
        const settings = await import('../src/drawing/tool-settings');
        const keys = settings.toolSettingFields('VolumeProfile', {})
            .map((field) => field.key);
        expect(keys).toContain('showLabels');
        expect(settings.toolSettingPatch('VolumeProfile', {
            showLabels: false,
        })).toEqual({ showLabels: false });
    });
});

describe('VolumeProfile intrabar 与 POC 锚点跟随 ✓', () => {
    it('请求逐笔分布只请求一次；结果按 request_id 回填 ✓', async () => {
        const { VolumeProfile, buildVolumeProfile } = await import(
            '../src/volume-profile/volume-profile');
        const series = new FakeSeries();
        const drawing: any = new VolumeProfile(
            { time: 1 as any, logical: 0 as any, price: 10 },
            { time: 3 as any, logical: 3 as any, price: 12 },
            { bins: 4, valueAreaPercent: 70 },
        );
        series.attachPrimitive(drawing);
        const requests: any[] = [];
        drawing.requestIntrabar = (req: any) => requests.push(req);
        const view: any = drawing._paneViews[0];
        view.update();
        view.update();
        expect(requests).toHaveLength(1);
        expect(requests[0].from).toBe(1);
        expect(requests[0].to).toBe(3);
        expect(requests[0].bins).toBe(4);
        const bars = series.rows.map((row: any) => ({
            time: row.time, open: row.open, high: row.high, low: row.low,
            close: row.close, volume: row.volume,
        }));
        const barResult = buildVolumeProfile(bars, 1, 3, 4, 70)!;
        const tickResult = {
            ...barResult, source: 'ticks', tickCount: 42,
            pocPrice: 11.5,
        };
        drawing.setIntrabarResult(tickResult, requests[0].request_id,
            'live');
        view.update();
        expect(view._result.source).toBe('ticks');
        expect(view._result.tickCount).toBe(42);
        // 双锚点 y 跟随 POC 线 ✓
        const expectedY = series.priceToCoordinate(11.5);
        expect(view._p1.y).toBe(expectedY);
        expect(view._p2.y).toBe(expectedY);
        // 关闭 useIntrabar 后回退 K 线分布 ✓
        drawing.applyOptions({ useIntrabar: false });
        view.update();
        expect(view._result.source).not.toBe('ticks');
        expect(view._result.tickCount).toBeUndefined();
    });

    it('设置面板暴露 useIntrabar；ToolBox 自动注入请求回调 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        expect(settings.toolSettingFields('VolumeProfile', {})
            .map((field) => field.key)).toContain('useIntrabar');
        expect(settings.toolSettingPatch('VolumeProfile', {
            useIntrabar: false,
        })).toEqual({ useIntrabar: false });
        const { box } = makeBox();
        const got: any[] = [];
        box.onVolumeProfileIntrabar = (payload: any) => got.push(payload);
        expect(box.addDrawingData({
            type: 'VolumeProfile',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 120, logical: 2, price: 12 },
            ],
            options: { bins: 4 },
        })).toBe(true);
        const drawing: any = box['_drawingTool'].drawings[0];
        expect(typeof drawing.requestIntrabar).toBe('function');
        drawing.requestIntrabar({
            request_id: 'rk', from: 60, to: 120, bins: 4,
            value_area_percent: 70,
        });
        expect(got).toHaveLength(1);
        expect(got[0]).toMatchObject({
            request_id: 'rk', from: 60, to: 120, bins: 4,
            value_area_percent: 70,
        });
        expect(got[0].drawing_id).toBeTruthy();
    });
});

describe('O7 intrabar 历史深度（CSV / K 线兜底）✓', () => {
    it('设置面板暴露 CSV / K 线兜底；请求 payload 自动带入 ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const fields = settings.toolSettingFields('VolumeProfile', {});
        const keys = fields.map((field) => field.key);
        expect(keys).toContain('intrabarCsv');
        expect(keys).toContain('useBarsFallback');
        expect(settings.toolSettingPatch('VolumeProfile', {
            intrabarCsv: 'time,price,volume\n1,2,3',
            useBarsFallback: false,
        })).toMatchObject({
            intrabarCsv: 'time,price,volume\n1,2,3',
            useBarsFallback: false,
        });
        const { box } = makeBox();
        const got: any[] = [];
        box.onVolumeProfileIntrabar = (payload: any) => got.push(payload);
        expect(box.addDrawingData({
            type: 'VolumeProfile',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 120, logical: 2, price: 12 },
            ],
            options: {
                bins: 4,
                intrabarCsv: 'time,price,volume\n60,10,1',
                useBarsFallback: false,
            },
        })).toBe(true);
        const drawing: any = box['_drawingTool'].drawings[0];
        drawing.requestIntrabar({
            request_id: 'rk', from: 60, to: 120, bins: 4,
            value_area_percent: 70,
        });
        expect(got[0].csv).toBe('time,price,volume\n60,10,1');
        expect(got[0].use_bars_fallback).toBe(false);
        // source='bars' 标签显示近似 ✓
        expect(String(drawing._options.intrabarCsv)).toContain('time,price');
    });
});


describe('A5/B9 intrabar 回看天数与统计设置 ✓', () => {
    it('设置面板暴露 tickDays，请求 payload 带入 tick_days ✓', async () => {
        const settings = await import('../src/drawing/tool-settings');
        const fields = settings.toolSettingFields('VolumeProfile', {});
        expect(fields.map((field) => field.key)).toContain('tickDays');
        expect(settings.toolSettingPatch('VolumeProfile', {
            tickDays: 12,
        })).toMatchObject({ tickDays: 12 });
        const { box } = makeBox();
        const got: any[] = [];
        box.onVolumeProfileIntrabar = (payload: any) => got.push(payload);
        expect(box.addDrawingData({
            type: 'VolumeProfile',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 120, logical: 2, price: 12 },
            ],
            options: { bins: 4, tickDays: 7 },
        })).toBe(true);
        const drawing: any = box['_drawingTool'].drawings[0];
        drawing.requestIntrabar({
            request_id: 'rk-tick', from: 60, to: 120, bins: 4,
            value_area_percent: 70,
        });
        expect(got[0].tick_days).toBe(7);
    });
});
