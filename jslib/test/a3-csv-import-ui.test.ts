/** A3 VolumeProfile CSV 导入前端入口 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';
import { ToolBox } from '../src/general/toolbox';

function makeBox() {
    const series = {
        primitives: [] as unknown[],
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
        data: () => [{ time: 60, open: 1, high: 2, low: 1, close: 2 }],
        dataByIndex: () => ({ time: 60 }),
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
        volumeSeries: undefined,
        addClickListener: () => undefined,
        addCrosshairListener: () => undefined,
        addDblClickListener: (fn: any) => { source._dbl = fn; },
    };
    const box = new ToolBox('tb', source, series, []);
    return { box };
}

describe('A3 CSV 导入前端入口 ✓', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('设置面板提供 CSV 文件 / 写入逐笔库按钮，并更新 VolumeProfile ✓', () => {
        const { box } = makeBox();
        expect(box.addDrawingData({
            type: 'VolumeProfile',
            points: [
                { time: 60, logical: 0, price: 10 },
                { time: 120, logical: 2, price: 12 },
            ],
            options: { bins: 4 },
        })).toBe(true);
        const drawing: any = box['_drawingTool'].drawings[0];
        (box as any)._showStyleBar(drawing);
        (box as any)._openToolSettings();
        const popup = (box as any).settingsPopup;
        expect(popup).toBeTruthy();
        expect(popup.querySelector('.drawing-settings-csv-import'))
            .toBeTruthy();
        expect(popup.querySelector('.drawing-settings-csv-store'))
            .toBeTruthy();
        expect(popup.querySelector('.drawing-settings-csv-file'))
            .toBeTruthy();
        const imported: any[] = [];
        box.onImportTicksCsv = (payload) => imported.push(payload);
        const csv = 'time,price,volume,direction\n60,10,5,buy\n120,12,8,sell';
        expect(box.importVolumeProfileCsvText(csv, 'ticks.csv')).toBe(true);
        expect(drawing._options.intrabarCsv).toBe(csv);
        expect(drawing._intrabarPendingKey).toBe('');
        expect(imported).toHaveLength(0);
        expect(box.importVolumeProfileCsvText(csv, 'ticks.csv', true))
            .toBe(true);
        expect(imported).toHaveLength(1);
        expect(imported[0]).toEqual({ csv, fileName: 'ticks.csv' });
        expect(typeof (box as any)._handleCsvFile).toBe('function');
        expect(box.importVolumeProfileCsvText('   ')).toBe(false);
    });
});
