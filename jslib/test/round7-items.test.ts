import { describe, expect, it, beforeEach } from 'vitest';
import { installDom } from './dom';
import {
    applyInspectorPatchToItems, INSPECTOR_FIELDS, inspectorMixedValue,
    normalizeInspectorDraft,
} from '../src/drawing/inspector';
import {
    computeDynamicVarsFromBars, expandDynamicText, lookupIndicatorValue,
    setDynamicTextVars,
} from '../src/drawing/dynamic-text';
import {
    replayReportCsv, replayReportHtml, replayReportJson,
    replayStatsTemplate, verifyDrawingsPerformance,
} from '../src/drawing/replay-verify';
import {
    detectMarketStructures, structureFollowupStatus,
} from '../src/shapes/structure-scan';
import {
    clearOfflineQueue, enqueueOfflineOp, flushOfflineQueue,
    readOfflineQueue, writeOfflineQueue,
} from '../src/drawing/offline-queue';
import {
    filterItemsForSync, mergeSyncScopeItems, normalizeSyncFilter,
} from '../src/drawing/sync-scope';

const bars = Array.from({ length: 60 }, (_, i) => {
    const base = 100 + Math.sin(i / 5) * 4 + i * 0.25;
    return {
        time: 1700000000 + i * 60, open: base - 0.5,
        high: base + 1.2, low: base - 1.2, close: base + 0.2,
        volume: 1000 + i,
    };
});

describe('final round pure helpers', () => {
    beforeEach(() => installDom());

    it('1 unified inspector normalizes draft and applies mixed fields', () => {
        expect(INSPECTOR_FIELDS.length).toBeGreaterThan(15);
        const draft = normalizeInspectorDraft({
            name: '新名称', text: '现价 {price}', group: 'g1',
            tags: 'a, b', lineColor: '#ff0000', lineStyle: '2',
            width: '3', opacity: '0.5', fillColor: '#00ff00',
            fillOpacity: '0.25', fontSize: '14', textAlign: 'center',
            maxWidth: '200', borderRadius: '6', shadow: true,
            avoidOverlaps: true, autoRotate: true, locked: true,
            hidden: false, sync: 'layout',
            visibility: 'minutes:5-30; days:off',
            condition: 'touch',
        });
        expect(draft.name).toBe('新名称');
        expect(draft.options.text).toBe('现价 {price}');
        expect(draft.options.lineColor).toBe('#ff0000');
        expect(draft.options.lineStyle).toBe(2);
        expect(draft.options.width).toBe(3);
        expect(draft.options.opacity).toBe(0.5);
        expect(draft.options.fillOpacity).toBe(0.25);
        expect(draft.options.shadow).toBe(true);
        expect(draft.options.visibility?.minutes?.from).toBe(5);
        expect(draft.options.visibility?.minutes?.to).toBe(30);
        expect(draft.options.visibility?.days?.enabled).toBe(false);
        expect(draft.locked).toBe(true);
        expect(draft.hidden).toBe(false);
        expect(draft.sync).toBe('layout');
        expect(draft.tags).toEqual(['a', 'b']);
        const items = [
            { id: 'a', type: 'TrendLine', options: { lineColor: '#111111', width: 2 } },
            { id: 'b', type: 'Box', options: { lineColor: '#222222', width: 2 } },
        ];
        expect(inspectorMixedValue(items, 'lineColor')).toBeNull();
        expect(inspectorMixedValue(items, 'width')).toBe(2);
        const updated = applyInspectorPatchToItems(items, draft);
        expect(updated[0].options.lineColor).toBe('#ff0000');
        expect(updated[1].options.shadow).toBe(true);
        expect(updated[0].name).toBe('新名称');
        expect(updated[0].sync).toBe('layout');
        expect(updated[1].options.tags).toEqual(['a', 'b']);
    });

    it('7 dynamic text supports formatting, indicator binding and formula', () => {
        const vars = computeDynamicVarsFromBars([
            { time: 1700000000, open: 10, high: 12, low: 9, close: 10 },
            { time: 1700000060, open: 10, high: 13, low: 10, close: 12, volume: 12345 },
        ], 'SHFE.ag2612', { 'MA5@5m': 11.25, MA5: 11 }, '5m');
        setDynamicTextVars(vars);
        expect(lookupIndicatorValue({ 'MA5@5m': 11.25 }, 'MA5@5m')).toBeCloseTo(11.25);
        expect(lookupIndicatorValue({ MA5: 11 }, 'MA5@5m')).toBe(11);
        expect(expandDynamicText('{price} | {price|0} | {volume|cn}', vars))
            .toContain('12.00 | 12 | 1.23万');
        expect(expandDynamicText('{indicator:MA5@5m}', vars)).toBe('11.25');
        expect(expandDynamicText('{formula:price*(1+changePct/100)}', vars))
            .toBe('14.40');
        expect(expandDynamicText('{changePct|2}', vars)).toContain('+20.00%');
    });

    it('3 replay reports CSV / JSON / HTML / PI template', () => {
        const items = [{
            id: 'd1', type: 'HorizontalLine', name: 'line',
            points: [{ time: 1700000060, price: 103 }],
        }];
        const small = bars.slice(0, 12);
        const csv = replayReportCsv(items, small);
        expect(csv).toContain('touches');
        expect(csv).toContain('d1');
        const json = JSON.parse(replayReportJson(items, small, { symbol: 'X' }));
        expect(json.format).toBe('minibt-drawing-replay-report');
        expect(json.rows).toHaveLength(1);
        const html = replayReportHtml(items, small, { symbol: 'X' });
        expect(html).toContain('画线回放复盘报告');
        expect(html).toContain('line');
        const template = replayStatsTemplate(items, small, { symbol: 'X' });
        expect(template).toContain('请基于以上画线表现');
        expect(verifyDrawingsPerformance(items, small).summary.total).toBe(1);
    });


    it('4b DrawingsSync offline queue persists and flushes on reconnect', async () => {
        installDom();
        clearOfflineQueue();
        const { DrawingsSync } = await import('../src/desk/drawings-sync');
        let online = false;
        const saved: Array<[string, unknown[]]> = [];
        const statuses: string[] = [];
        const sync = new DrawingsSync({
            cells: () => [],
            save: (key, items) => { saved.push([key, items]); },
            onStatus: (status) => statuses.push(status),
            isOnline: () => online,
        });
        (sync as any)._onSave('A|60', JSON.stringify([{ id: 'a1' }]));
        expect(statuses).toContain('offline');
        expect(readOfflineQueue()).toHaveLength(1);
        expect(saved).toHaveLength(0);
        online = true;
        expect(sync.flushOffline()).toBe(1);
        expect(saved).toHaveLength(1);
        expect(saved[0][0]).toBe('A|60');
        expect(readOfflineQueue()).toHaveLength(0);
        expect(statuses).toContain('synced');
    });

    it('5 structure scan options and followup status', () => {
        const found = detectMarketStructures(bars, {
            swingStrength: 2, minConfidence: 0.1,
        });
        expect(found.length).toBeGreaterThan(0);
        const strict = detectMarketStructures(bars, { minConfidence: 0.99 });
        expect(strict.length).toBe(0);
        const status = structureFollowupStatus({
            direction: 'bullish',
            drawings: [{ type: 'HorizontalLine',
                points: [{ time: 1, logical: 0, price: 100 }],
                options: {} }],
        }, [
            { time: 1, open: 100, high: 101, low: 99, close: 100 },
            { time: 2, open: 101, high: 106, low: 100, close: 105 },
        ]);
        expect(status.status).toBe('triggered');
        const invalid = structureFollowupStatus({
            direction: 'bullish',
            drawings: [{ type: 'HorizontalLine',
                points: [{ time: 1, logical: 0, price: 100 }],
                options: {} }],
        }, [
            { time: 1, open: 100, high: 101, low: 99, close: 100 },
            { time: 2, open: 98, high: 99, low: 94, close: 95 },
        ]);
        expect(invalid.status).toBe('invalidated');
    });

    it('4 offline queue merges full saves and flushes in order', () => {
        installDom();
        clearOfflineQueue();
        enqueueOfflineOp({ key: 'A|60', items: [{ id: '1' }] });
        enqueueOfflineOp({ key: 'A|60', items: [{ id: '2' }] });
        enqueueOfflineOp({ key: 'B|60', ops: [{ op: 'delete', id: 'x' }] });
        const queue = readOfflineQueue();
        expect(queue).toHaveLength(2);
        expect(queue[0].key).toBe('A|60');
        expect((queue[0].items as any[])[0].id).toBe('2');
        let stop = false;
        const sent: string[] = [];
        const first = flushOfflineQueue((op) => {
            if (stop) return false;
            sent.push(op.key);
            if (op.key === 'A|60') { stop = true; }
            return true;
        });
        expect(first.sent).toBe(1);
        expect(first.remaining).toBe(1);
        const second = flushOfflineQueue((op) => {
            sent.push(op.key);
            return true;
        });
        expect(second.sent).toBe(1);
        expect(sent).toEqual(['A|60', 'B|60']);
        expect(readOfflineQueue()).toHaveLength(0);
        writeOfflineQueue([{ id: 'x', at: 1, key: 'C|60' }]);
        expect(readOfflineQueue()).toHaveLength(1);
        clearOfflineQueue();
    });

    it('6 sync scope filters and merges selected/group/layout', () => {
        const items = [
            { id: 'a', sync: 'layout', options: { group: 'g1' } },
            { id: 'b', options: { group: 'g2' } },
            { id: 'c', options: {} },
        ];
        expect(filterItemsForSync(items, { mode: 'all' })).toHaveLength(3);
        expect(filterItemsForSync(items, { mode: 'selected',
            selectedIds: ['b'] }).map((i) => i.id)).toEqual(['b']);
        expect(filterItemsForSync(items, { mode: 'group', group: 'g1' })
            .map((i) => i.id)).toEqual(['a']);
        expect(normalizeSyncFilter({ mode: 'bad' }).mode).toBe('all');
        const incoming = [
            { id: 'a', revision: 2, options: { group: 'g1', color: '#f00' } },
            { id: 'd', options: {} },
        ];
        const merged = mergeSyncScopeItems(items, incoming, true);
        // b/c 没有 sync:'layout'，不应被删除；a 被更新（但旧版删除逻辑只删同步项）
        expect(merged.items.find((i) => i.id === 'd')).toBeTruthy();
        expect(merged.added).toBe(1);
        expect(merged.updated).toBe(1);
        const mergedDelete = mergeSyncScopeItems([
            { id: 'x', sync: 'layout' }, { id: 'keep' },
        ], [{ id: 'keep' }], true);
        expect(mergedDelete.removed).toBe(1);
        expect(mergedDelete.items.map((i) => i.id)).toEqual(['keep']);
    });
});
