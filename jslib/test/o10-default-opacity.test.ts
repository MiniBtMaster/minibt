/** O10 全局默认样式补透明度 / 填充透明度 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

describe('O10 全局默认透明度 ✓', () => {
    beforeEach(() => installDom());

    it('规范化 / 保存 / 读取透明度与填充透明度，新画线生效 ✓', async () => {
        const options = await import('../src/drawing/options');
        const before = options.getDrawingDefaults();
        try {
            expect(options.normalizeDrawingDefaults({
                opacity: 9, fillOpacity: -1,
            })).toEqual({
                lineColor: '#1E80F0', lineStyle: 0, width: 4,
                opacity: 1, fillOpacity: 0.05,
            });
            expect(options.normalizeDrawingDefaults({ lineColor: 'bad' }))
                .toEqual({ lineColor: '#1E80F0', lineStyle: 0, width: 4 });
            options.saveDrawingDefaults({
                lineColor: '#ff0000', lineStyle: 2, width: 3,
                opacity: 0.5, fillOpacity: 0.35,
            });
            expect(options.getDrawingDefaults()).toEqual({
                lineColor: '#ff0000', lineStyle: 2, width: 3,
                opacity: 0.5, fillOpacity: 0.35,
            });
            // 新画线应用默认透明度 / 填充透明度 ✓
            const { DrawingTool } = await import(
                '../src/drawing/drawing-tool');
            const { TrendLine } = await import(
                '../src/trend-line/trend-line');
            const series: any = {
                primitives: [],
                attachPrimitive(p: any) {
                    this.primitives.push(p);
                    p.attached?.({ chart: { applyOptions: () => undefined },
                        series: this, requestUpdate: () => undefined });
                },
                detachPrimitive(p: any) {
                    const i = this.primitives.indexOf(p);
                    if (i >= 0) this.primitives.splice(i, 1);
                    p.detached?.();
                },
                subscribeDataChanged: () => undefined,
                getPane: () => ({ paneIndex: () => 0 }),
                priceToCoordinate: (p: number) => 400 - p,
                coordinateToPrice: (y: number) => 400 - y,
                dataByIndex: () => ({ time: 60 }),
                data: () => [],
            };
            const source: any = {
                chart: {
                    timeScale: () => ({
                        logicalToCoordinate: (x: number) => x * 10,
                        coordinateToLogical: (x: number) => x / 10,
                        timeToCoordinate: (t: number) => t,
                    }),
                    applyOptions: () => undefined,
                },
                wrapper: new StubElement('div'),
                addClickListener: () => undefined,
                addCrosshairListener: () => undefined,
            };
            const dt = new DrawingTool(source, series, () => undefined,
                () => undefined);
            dt.beginDrawing(TrendLine);
            dt._onClick({ paneIndex: 0, point: { x: 0, y: 390 },
                time: 60, logical: 0 });
            dt._onClick({ paneIndex: 0, point: { x: 20, y: 380 },
                time: 120, logical: 2 });
            const drawing = dt.drawings[0] as any;
            expect(drawing._options.lineColor).toBe('rgba(255, 0, 0, 0.5)');
            expect(drawing._options.fillOpacity).toBe(0.35);
        } finally {
            options.saveDrawingDefaults({
                ...before, opacity: 1, fillOpacity: 1,
            });
        }
    });

    it('设置页透明度滑块回写 drawing_defaults，恢复默认回到 100% ✓', async () => {
        const { SettingsPage, drawingDefaultsOf } =
            await import('../src/desk/settings-page');
        const panel = await import('../src/desk/settings-chart-panel');
        expect(drawingDefaultsOf({ opacity: 0.4, fillOpacity: 2 }))
            .toEqual({
                lineColor: '#1E80F0', lineStyle: 0, width: 4,
                opacity: 0.4, fillOpacity: 1,
            });
        const picked: Array<[string, unknown]> = [];
        const page = new SettingsPage({
            theme: 'dark',
            values: {
                drawing_defaults: {
                    lineColor: '#112233', lineStyle: 2, width: 7,
                    opacity: 0.8, fillOpacity: 0.6,
                },
            },
            onSetting: (key, value) => picked.push([key, value]),
            onCommand: () => undefined,
        });
        (page as any)._chartRenderers = {
            chartConfig: panel.renderChartConfig,
            chartColors: panel.renderChartColors,
        };
        page.show('chart-config');
        const body = (page as any).body as StubElement;
        const rows = body.querySelectorAll('.desk-settings-row');
        const opacityRow = rows.find((row) =>
            row.textContent.includes('默认线条透明度'))!;
        expect(opacityRow).toBeTruthy();
        const opacity = opacityRow.querySelector('.drawing-default-opacity');
        expect(opacity.value).toBe('0.8');
        opacity.value = '0.5';
        opacity.dispatch('input', {});
        expect(picked[picked.length - 1]).toEqual(['drawing_defaults', {
            lineColor: '#112233', lineStyle: 2, width: 7,
            opacity: 0.5, fillOpacity: 0.6,
        }]);
        const fillRow = rows.find((row) =>
            row.textContent.includes('默认填充透明度'))!;
        const fill = fillRow.querySelector(
            '.drawing-default-fill-opacity');
        fill.value = '0.25';
        fill.dispatch('input', {});
        expect((picked[picked.length - 1][1] as any).fillOpacity)
            .toBe(0.25);
        expect(opacityRow.textContent).toContain('50%');
        const resetRow = rows.find((row) =>
            row.textContent.includes('恢复画线默认样式'))!;
        resetRow.querySelector('.desk-settings-btn').click();
        expect(picked[picked.length - 1]).toEqual(['drawing_defaults', {
            lineColor: '#1E80F0', lineStyle: 0, width: 4,
            opacity: 1, fillOpacity: 1,
        }]);
    });
});
