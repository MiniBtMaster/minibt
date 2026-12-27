/** C Talyx 风格 draw document id/patch 对象模型（前端纯函数 + 同步器）✓ */
import { beforeAll, describe, expect, it, vi } from 'vitest';
import {
    applyDrawingPatch, diffDrawingItems, ensureDrawingIds,
} from '../src/drawing/document';

class Box {
    div = { style: { display: '' } };
    items: unknown[] = [];
    cleared = 0;
    loadDrawings(items: unknown[]) { this.items = items; }
    clearDrawings() { this.items = []; this.cleared += 1; }
}

function handler(id: string) {
    const box = new Box();
    return { id, toolBox: box, createToolBox() { /* noop */ } };
}

type Sync = import('../src/desk/drawings-sync').DrawingsSync;
let MakeSync: typeof import('../src/desk/drawings-sync').DrawingsSync;

beforeAll(async () => {
    (globalThis as unknown as { window: unknown }).window = {
        setTimeout: () => 0,
        callbackFunction: (_message: string) => undefined,
    };
    const mod = await import('../src/desk/drawings-sync');
    MakeSync = mod.DrawingsSync;
});

function callback() {
    return (window as unknown as { callbackFunction: (m: string) => void })
        .callbackFunction;
}

describe('C 文档 id 与 patch 纯函数 ✓', () => {
    it('ensureDrawingIds 补齐唯一 id；diff 生成最小 ops；apply 还原 ✓', () => {
        const items = ensureDrawingIds([
            { type: 'TrendLine', points: [], options: {} },
            { id: 'dw-a', type: 'Box', points: [1], options: { width: 2 } },
            { id: 'dw-a', type: 'Box', points: [], options: {} },
        ]);
        expect(items).toHaveLength(3);
        expect(new Set(items.map((i) => i.id)).size).toBe(3);
        expect(items[1].id).toBe('dw-a');

        const previous = [
            { id: 'a', type: 'TrendLine', points: [1], options: { c: 1 } },
            { id: 'b', type: 'Box', points: [2], options: { c: 2 } },
        ];
        const next = [
            { id: 'b', type: 'Box', points: [2], options: { c: 3 } },
            { id: 'c', type: 'HorizontalLine', points: [3], options: {} },
        ];
        const ops = diffDrawingItems(previous, next);
        expect(ops.map((op) => op.op)).toEqual(
            ['update', 'add', 'delete']);
        const applied = applyDrawingPatch(previous, ops);
        expect(applied.map((item) => item.id)).toEqual(['b', 'c']);
        expect(applied[0].options).toEqual({ c: 3 });
        expect(applied[1].type).toBe('HorizontalLine');
        expect(diffDrawingItems(next, next)).toEqual([]);
        expect(applyDrawingPatch(next, [{ op: 'clear' }])).toEqual([]);
        const replaced = applyDrawingPatch(next, [{
            op: 'replace', id: 'b',
            item: { id: 'b', type: 'Box', points: [9], options: {} },
        }]);
        expect(replaced[0].points).toEqual([9]);
    });
});

describe('C DrawingsSync patch 通道 ✓', () => {
    it('保存时发送 patch ops；applyPatch 消费远端补丁与版本 ✓', () => {
        const save = vi.fn();
        const patch = vi.fn();
        const sync: Sync = new MakeSync({
            cells: () => [{ id: 'cell-0', key: 'A|60',
                            handler: handler('cell-0') }],
            save,
            patch,
            fallback: () => ({ id: 'cell-0', key: 'A|60' }),
        });
        sync.refresh();
        const item = { id: 'dw-1', type: 'TrendLine',
            points: [{ logical: 0, price: 10 }], options: {} };
        callback()(`save_drawingscell-0_~_${JSON.stringify([item])}`);
        expect(patch).toHaveBeenCalledTimes(1);
        expect(save).not.toHaveBeenCalled();
        const [key, ops, baseVersion] = patch.mock.calls[0];
        expect(key).toBe('A|60');
        expect(ops).toEqual([{ op: 'add', item }]);
        expect(baseVersion).toBe(0);

        const updated = { ...item, options: { lineColor: '#ff0000' } };
        sync.applyPatch({ key: 'A|60', version: 3,
            items: [updated], ops: [], conflict: false });
        expect(sync.versionOf('A|60')).toBe(3);
        sync.applyPatch({ key: 'A|60', version: 4, ops: [
            { op: 'update', id: 'dw-1',
                patch: { options: { lineColor: '#00ff00' } } },
            { op: 'add', item: { id: 'dw-2', type: 'Box',
                points: [], options: {} } },
        ] });
        expect(sync.versionOf('A|60')).toBe(4);
        const cached = sync.snapshot()['A|60'] as any[];
        expect(cached).toHaveLength(2);
        expect(cached[0].options.lineColor).toBe('#00ff00');
        patch.mockClear();
        callback()('save_drawingscell-0_~_[]');
        expect(patch.mock.calls[0][1]).toEqual([
            { op: 'delete', id: 'dw-1' },
            { op: 'delete', id: 'dw-2' },
        ]);
        expect(patch.mock.calls[0][2]).toBe(4);
    });
});
