import { describe, expect, it } from 'vitest';
import { installDom } from './dom';
import {
    applyStylePreset, captureCurrentStylePreset, deleteStylePreset,
    exportStylePresetsJson, importStylePresetsJson, listStylePresets,
    reorderStylePresets, resetStylePresetCache,
} from '../src/drawing/style-presets';
import { getDrawingDefaults, saveDrawingDefaults } from '../src/drawing/options';
import { detectMarketStructures, findSwingPivots } from '../src/shapes/structure-scan';
import {
    clipDrawingsForReplay, drawingReadyTime, verifyDrawingPerformance,
    verifyDrawingsPerformance,
} from '../src/drawing/replay-verify';
import {
    buildTradePlanOrderPayload, parseTradeTargets, tradePlanMetrics,
} from '../src/shapes/trade-plan';
import {
    getSnapSettingsForTool, normalizeSnapSettings, ohlcSnapValues,
    orderSnapValues, projectionSnap, setSnapSettings,
} from '../src/drawing/snap-enhanced';
import {
    batchPatchBrowserRows, filterBrowserRows, groupBrowserRows,
    normalizeBrowserRow, rowsToCsv, rowsToJson,
} from '../src/drawing/global-browser';
import {
    buildCrossMetaFromBars, buildPriceTransform, mapDrawingItem,
    mapDrawingsToSymbol,
} from '../src/drawing/cross-symbol';
import {
    computeDynamicVarsFromBars, expandDynamicText,
} from '../src/drawing/dynamic-text';
import {
    labelRotationAngle, parseIconPrefix, parseLinkText,
    parseTableText, placeLabelBoxes,
} from '../src/drawing/label-layout';
import {
    buildCalibrationFromAnchors, calibrateImageRecord,
    mapChartPointToImage, mapImagePointToChart,
    normalizeImageCalibration,
} from '../src/drawing/image-calibration';
import {
    exportTradingViewDrawings, exportDrawingsReportHtml,
    parseTradingViewDrawings,
} from '../src/drawing/drawings-io';
import { benchmarkDrawings } from '../src/drawing/perf';
import {
    buildDrawingConditions, evaluateDrawingConditions,
    exportConditionsJson, exportStrategyPython, parseConditionsJson,
} from '../src/drawing/strategy-conditions';
import {
    buildVersionTree, buildSyncPackage, formatVersionTree,
    mergeSyncPackage, parseSyncPackage,
} from '../src/drawing/version-tree';

const bars = Array.from({ length: 80 }, (_, i) => {
    const base = 100 + Math.sin(i / 4) * 3 + i * 0.35;
    return {
        time: 1700000000 + i * 60,
        open: base - 0.4,
        high: base + 1.2,
        low: base - 1.2,
        close: base + 0.3,
        volume: 1000 + i * 10,
    };
});

describe('round6 items pure', () => {
    it('1 style presets save/apply/reorder/import/export/delete', () => {
        installDom();
        const before = getDrawingDefaults();
        try {
            resetStylePresetCache();
            saveDrawingDefaults({ lineColor: '#ff1122', width: 3 });
            const preset = captureCurrentStylePreset('red-bold');
            expect(preset?.name).toBe('red-bold');
            expect(preset?.defaults.lineColor).toBe('#ff1122');
            saveDrawingDefaults({ lineColor: '#00aa00', width: 1 });
            const applied = applyStylePreset(preset!.id);
            expect(applied?.id).toBe(preset!.id);
            expect(getDrawingDefaults().lineColor).toBe('#ff1122');
            expect(listStylePresets()).toHaveLength(1);
            const second = captureCurrentStylePreset('second');
            reorderStylePresets([second!.id, preset!.id]);
            expect(listStylePresets()[0].name).toBe('second');
            const text = exportStylePresetsJson();
            const imported = importStylePresetsJson(text, 'merge');
            expect(imported.ok).toBe(true);
            expect(deleteStylePreset(preset!.id)).toBe(true);
            expect(listStylePresets().find((p) => p.id === preset!.id)).toBeUndefined();
        } finally {
            saveDrawingDefaults(before);
            resetStylePresetCache();
        }
    });

    it('2 structure scan detects structures and points to valid drawings', () => {
        const swings = findSwingPivots(bars, 2);
        expect(swings.length).toBeGreaterThan(3);
        // 构造明显双顶 + 头肩：先上到 120，回落，再到 120，再回落，再到 130 头
        const tailor = [];
        const peaks = [100, 112, 108, 120, 112, 119, 110, 130, 115, 118, 106, 102, 98, 92];
        for (let i = 0; i < peaks.length; i += 1) {
            const p = peaks[i];
            tailor.push({
                time: 1700000000 + i * 60, open: p - 0.5,
                high: p + 0.4, low: p - 0.8, close: p,
                volume: 1000,
            });
        }
        const detected = detectMarketStructures([...bars.slice(0, 30), ...tailor]);
        expect(detected.length).toBeGreaterThan(0);
        const kinds = detected.map((row) => row.kind);
        expect(kinds).toContain('trendline');
        for (const row of detected) {
            expect(row.confidence).toBeGreaterThan(0);
            expect(row.drawings.length).toBeGreaterThan(0);
            for (const drawing of row.drawings) {
                expect(drawing.points.length).toBeGreaterThan(0);
                expect(drawing.points.every((pt) => Number.isFinite(pt.price))).toBe(true);
            }
        }
    });

    it('3 replay clip progressive and performance stats', () => {
        const items = [
            { id: 'a', type: 'TrendLine', points: [
                { time: 1700000060, price: 100, logical: 1 },
                { time: 1700000360, price: 106, logical: 6 },
            ] },
            { id: 'b', type: 'HorizontalLine', points: [
                { time: 1700000900, price: 103, logical: 15 },
            ] },
        ];
        expect(drawingReadyTime(items[0])).toBe(1700000360);
        const clip = clipDrawingsForReplay(items, 1700000200, 'progressive');
        expect(clip.visible).toHaveLength(0);
        expect(clip.partial).toHaveLength(1);
        expect(clip.partial[0].points?.[1]?.time).toBe(1700000200);
        expect(clip.hidden).toBe(1);
        const perf = verifyDrawingPerformance(items[0],
            bars.slice(3, 10), 0.001);
        expect(perf.barsAfter).toBeGreaterThan(0);
        expect(perf.summary).toContain('触碰');
        const agg = verifyDrawingsPerformance(items, bars.slice(3, 14));
        expect(agg.summary.total).toBe(2);
    });

    it('4 trade plan fees, liquidation, scaled targets and payload', () => {
        const options = {
            accountSize: 50000, riskPercent: 1, leverage: 10,
            pointValue: 10, lotSize: 1, feeRate: 0.0005,
            slippageTicks: 2, tickSize: 0.5,
            maintenanceMarginRate: 0.05,
            targets: '110:0.5, 115:0.5',
        };
        const metrics = tradePlanMetrics('long', 100, 110, 95, options);
        expect(metrics.quantity).toBeGreaterThan(0);
        expect(metrics.feeEntry).toBeGreaterThan(0);
        expect(metrics.slippageCost).toBeGreaterThan(0);
        expect(metrics.liquidationPrice).toBeGreaterThan(0);
        expect(metrics.liquidationPrice!).toBeLessThan(100);
        expect(metrics.targets).toHaveLength(2);
        expect(metrics.targets[1].rMultiple).toBeCloseTo(3);
        expect(metrics.summary).toContain('费用');
        expect(parseTradeTargets('100:0.5; 110:0.5')).toHaveLength(2);
        const payload = buildTradePlanOrderPayload('ag2612', 'long',
            options, [100, 110, 95]);
        expect(payload.targets).toHaveLength(2);
        expect(payload.stop).toBe(95);
        expect(payload.summary).toContain('强平');
    });

    it('5 enhanced snap settings and projection', () => {
        installDom();
        const bodyOnly = normalizeSnapSettings({ ohlc: false, body: true, wick: false });
        expect(ohlcSnapValues({ open: 10, high: 12, low: 8, close: 11 }, bodyOnly))
            .toEqual([10, 11]);
        const both = orderSnapValues({
            body: [10, 11], wick: [12], drawing: [11, 13],
        }, ['body', 'wick', 'drawing']);
        expect(both).toEqual([10, 11, 12, 13]);
        const parallel = projectionSnap({ x: 20, y: 50 }, { x: 0, y: 0 },
            { x: 0, y: 0 }, { x: 10, y: 0 }, 'parallel')!;
        expect(parallel.x).toBeCloseTo(20);
        expect(parallel.y).toBeCloseTo(0);
        const perp = projectionSnap({ x: 20, y: 50 }, { x: 0, y: 0 },
            { x: 0, y: 0 }, { x: 10, y: 0 }, 'perpendicular')!;
        expect(perp.x).toBeCloseTo(0);
        expect(perp.y).toBeCloseTo(50);
        const eq = projectionSnap({ x: 20, y: 50 }, { x: 0, y: 0 },
            { x: 0, y: 0 }, { x: 10, y: 0 }, 'equidistant')!;
        expect(eq.x).toBeCloseTo(10);
        setSnapSettings({ parallel: true }, 'TrendLine');
        expect(getSnapSettingsForTool('TrendLine').parallel).toBe(true);
        expect(getSnapSettingsForTool('Box').parallel).toBe(false);
    });

    it('6 global browser filters groups batches and exports', () => {
        const rows = [
            { key: 'A|60', id: 'd1', type: 'TrendLine', label: '趋势',
                tags: ['auto'], color: '#ff0000', group: 'g1', hidden: false,
                locked: false, alertCount: 1, updatedAt: 10,
                item: { id: 'd1', type: 'TrendLine', options: { tags: ['auto'], lineColor: '#ff0000' } } },
            { key: 'A|60', id: 'd2', type: 'Box', label: '箱体',
                tags: ['manual'], color: '#00aa00', group: '', hidden: true,
                locked: true, alertCount: 0, updatedAt: 20,
                item: { id: 'd2', type: 'Box', hidden: true, options: { locked: true } } },
            { key: 'B|60', id: 'd3', type: 'HorizontalLine', label: '水平',
                tags: [], color: '#0000ff', group: '', hidden: false,
                locked: false, alertCount: 2, updatedAt: 30,
                item: { id: 'd3', type: 'HorizontalLine', options: {} } },
        ];
        const normalized = rows.map((row) => normalizeBrowserRow(row)).filter(Boolean)!;
        expect(filterBrowserRows(rows, { query: 'auto' })).toHaveLength(1);
        expect(filterBrowserRows(rows, { color: '#0000ff' })).toHaveLength(1);
        expect(filterBrowserRows(rows, { alertState: 'alerted' })).toHaveLength(2);
        expect(filterBrowserRows(rows, { hiddenState: 'hidden' })).toHaveLength(1);
        expect(groupBrowserRows(normalized)).toHaveLength(2);
        const patches = batchPatchBrowserRows(normalized, ['d1', 'd2'], 'hide');
        expect(patches['A|60']).toHaveLength(2);
        expect(patches['A|60'][0].hidden).toBe(true);
        expect(batchPatchBrowserRows(normalized, ['d2'], 'delete')['A|60'])
            .toHaveLength(1);
        expect(rowsToCsv(normalized)).toContain('TrendLine');
        expect(JSON.parse(rowsToJson(normalized)).rows).toHaveLength(3);
    });

    it('7 cross symbol mapping price/time/ratio', () => {
        const from = buildCrossMetaFromBars([
            { time: 100, close: 100 }, { time: 200, close: 200 },
        ], 'A');
        const to = buildCrossMetaFromBars([
            { time: 300, close: 10 }, { time: 400, close: 30 },
        ], 'B');
        const tx = buildPriceTransform(from, to, 'range');
        expect(tx.map(100)).toBeCloseTo(10);
        expect(tx.map(200)).toBeCloseTo(30);
        expect(buildPriceTransform({ ratio: 2 }, { symbol: 'x' }, 'ratio')
            .map(5)).toBe(10);
        const mapped = mapDrawingItem({
            type: 'TrendLine',
            points: [
                { time: 100, logical: 0, price: 100 },
                { time: 200, logical: 1, price: 200 },
            ],
            options: { name: 'line' },
        }, from, to, { labelSuffix: ' → B' });
        expect(mapped.points[0].price).toBeCloseTo(10);
        expect(mapped.points[1].price).toBeCloseTo(30);
        expect(mapped.points[1].time).toBeCloseTo(400);
        expect(mapped.points[1].logical).toBeCloseTo(1);
        expect(mapped.options.name).toContain('→ B');
        expect(mapDrawingsToSymbol([mapped], from, to)).toHaveLength(1);
    });

    it('8 dynamic text, labels, tables, links, icons, placeholder avoidance', () => {
        const vars = computeDynamicVarsFromBars([
            { time: 1700000000, open: 10, high: 12, low: 9, close: 10 },
            { time: 1700000060, open: 10, high: 13, low: 10, close: 12, volume: 88 },
        ], 'SHFE.ag2612', { MA5: 11.5 }, '5m');
        expect(expandDynamicText('{symbol} {price} {changePct} {indicator:MA5}',
            vars)).toBe('SHFE.ag2612 12.00 +20.00% 11.50');
        expect(expandDynamicText('{{price}}', vars)).toBe('{price}');
        expect(parseTableText('| a | b |\n|---|---|\n| 1 | 2 |')?.rows)
            .toEqual([['a', 'b'], ['1', '2']]);
        expect(parseLinkText('see [docs](https://x.test)').links[0].url)
            .toBe('https://x.test');
        expect(parseIconPrefix('[icon:bell] alert')).toEqual({
            icon: 'bell', text: 'alert',
        });
        expect(labelRotationAngle({ x: 0, y: 0 }, { x: 10, y: 10 }, 45))
            .toBeCloseTo(45);
        expect(labelRotationAngle({ x: 0, y: 0 }, { x: 10, y: 10 }, 30))
            .toBe(0);
        const placed = placeLabelBoxes([
            { text: 'a', rect: { x: 0, y: 0, width: 40, height: 20 } },
            { text: 'b', rect: { x: 0, y: 0, width: 40, height: 20 } },
        ]);
        expect(placed[1].moved).toBe(true);
        expect(placed[1].y).not.toBe(0);
    });

    it('9 TradingView import / report HTML / image calibration', () => {
        const tv = parseTradingViewDrawings(JSON.stringify({
            sources: [
                { id: 's1', type: 'LineToolTrendLine',
                    points: [{ time: 1700000000000, price: 10 },
                        { time: 1700000600000, price: 20 }],
                    style: { color: '#ff0000', linewidth: 3 } },
                { type: 'LineToolRectangle', points: [
                    { time: 1700000000, price: 8 },
                    { time: 1700000600, price: 12 }],
                    style: { backgroundColor: 'rgba(0,0,0,.2)' } },
            ],
        }));
        expect(tv).toHaveLength(2);
        expect(tv[0].type).toBe('TrendLine');
        expect(tv[0].points?.[0].time).toBe(1700000000);
        expect(tv[0].options?.lineColor).toBe('#ff0000');
        expect(tv[1].type).toBe('Box');
        const back = JSON.parse(exportTradingViewDrawings(tv));
        expect(back.sources[0].type).toBe('LineToolTrendLine');
        const html = exportDrawingsReportHtml(tv, { title: 'test', symbol: 'X' });
        expect(html).toContain('test');
        expect(html).toContain('TrendLine');
        const calibration = buildCalibrationFromAnchors({
            pixel1: { x: 0, y: 0 }, pixel2: { x: 100, y: 100 },
            time1: 1000, price1: 100, time2: 2000, price2: 200,
            imageWidth: 800, imageHeight: 600,
        })!;
        expect(calibration).toBeTruthy();
        const mapped = mapImagePointToChart(50, 25, calibration);
        expect(mapped.time).toBeCloseTo(1500);
        expect(mapped.price).toBeCloseTo(125);
        const inv = mapChartPointToImage(1500, 125, calibration);
        expect(inv.x).toBeCloseTo(50);
        expect(inv.y).toBeCloseTo(25);
        const rec = calibrateImageRecord({
            x: 0, y: 0, width: 100, height: 100,
        }, calibration);
        expect(rec.corners).toHaveLength(4);
        expect(rec.center.time).toBeCloseTo(1500);
        expect(normalizeImageCalibration(JSON.parse(
            JSON.stringify(calibration)))?.p2.price).toBe(200);
    });

    it('10 benchmark 1000+ drawings stays fast', () => {
        const result = benchmarkDrawings(1200);
        expect(result.count).toBe(1200);
        expect(result.reducedPoints).toBe(800);
        expect(result.queryAvgMs).toBeGreaterThan(0);
        expect(result.totalMs).toBeLessThan(4000);
    });

    it('11 drawing conditions evaluate and export strategy template', () => {
        const items = [{
            id: 'd1', type: 'HorizontalLine',
            points: [{ time: 1, price: 100 }],
            options: { name: '突破线' },
        }];
        const group = buildDrawingConditions(items, { symbol: 'X' });
        expect(group.conditions.length).toBeGreaterThanOrEqual(2);
        const map = new Map([['d1', items[0]]]);
        const matches = evaluateDrawingConditions({
            logic: 'or',
            conditions: [{
                id: 'c1', drawingId: 'd1', drawingType: 'HorizontalLine',
                label: '突破线', kind: 'breakout', side: 'both',
                price: 100, tolerancePct: 0.1, touchCount: 1,
            }],
        }, map, [
            { time: 1, open: 99, high: 100.5, low: 98, close: 99 },
            { time: 2, open: 99, high: 102, low: 99, close: 101 },
        ]);
        expect(matches).toHaveLength(1);
        expect(matches[0].side).toBe('buy');
        const json = exportConditionsJson(group, { symbol: 'X' });
        expect(parseConditionsJson(json).ok).toBe(true);
        const py = exportStrategyPython(group, {
            name: 'drawing_test', symbol: 'X', autoOrder: true,
        });
        expect(py).toContain('class drawing_test(BtStrategy)');
        expect(py).toContain('AUTO_ORDER = True');
        expect(py).toContain('send_order');
    });

    it('12 version tree and cross-device sync merge', () => {
        const history = [
            { version: 1, at: 10, count: 2, ops: [] },
            { version: 2, at: 20, count: 3, ops: [] },
        ];
        const nodes = buildVersionTree(history, 3, [
            { id: 's1', name: '快照1', version: 2 },
        ]);
        expect(nodes.map((n) => n.version)).toEqual([1, 2, 3]);
        expect(nodes[1].labels).toContain('快照1');
        expect(nodes[2].parent).toBe(2);
        expect(formatVersionTree(nodes)).toContain('v3 (当前)');
        const local = {
            A: { version: 2, updatedAt: 1, items: [
                { id: 'a', revision: 1, options: {} },
            ] },
        };
        const pkg = parseSyncPackage(buildSyncPackage({
            A: { version: 2, updatedAt: 2, items: [
                { id: 'a', revision: 2, options: { lineColor: '#f00' } },
                { id: 'b', revision: 1, options: {} },
            ] },
            B: { version: 1, updatedAt: 2, items: [
                { id: 'c', revision: 1, options: {} },
            ] },
        })).package!;
        expect(pkg.documents?.A.items).toHaveLength(2);
        const merged = mergeSyncPackage(local, pkg, 'merge');
        expect(merged.changed.A).toBe(true);
        expect(merged.documents.A.items).toHaveLength(2);
        expect(merged.documents.A.items.find((i) => i.id === 'a').options.lineColor)
            .toBe('#f00');
        expect(merged.changed.B).toBe(true);
    });
});
