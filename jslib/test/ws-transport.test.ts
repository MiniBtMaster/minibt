import { describe, expect, it } from 'vitest';
import { WebSocketTransport, coalesceClientPatches, decodeBinaryFrame, decodeBinaryPatch } from '../src/desk/transport';

function makeBinaryPatch(): ArrayBuffer {
    const header = {
        type: 'binary',
        patch: { type: 'kline', symbol: 'SHFE.rb2610', replace: true },
        blobs: [
            {
                path: ['bars'], shape: 'records', count: 2,
                fields: ['time', 'open', 'high', 'low', 'close', 'volume'],
            },
            { path: ['items', 0, 'data'], shape: 'pairs', count: 2 },
        ],
    };
    let json = new TextEncoder().encode(JSON.stringify(header));
    const pad = (8 - (json.length % 8)) % 8;
    if (pad) {
        const padded = new Uint8Array(json.length + pad).fill(0x20);
        padded.set(json);
        json = padded;
    }
    const barValues = [
        1700000000, 100, 101, 99, 100.5, 10,
        1700000060, 101, 102, 100, 101.5, 11,
    ];
    const pairValues = [1700000000, 100.5, 1700000060, 101.5];
    const total = new ArrayBuffer(8 + json.length + (barValues.length + pairValues.length) * 8);
    const bytes = new Uint8Array(total);
    bytes.set([0x44, 0x53, 0x50, 0x31], 0);          // 'DSP1'
    const view = new DataView(total);
    view.setUint32(4, json.length, true);
    bytes.set(json, 8);
    let offset = 8 + json.length;
    for (const value of barValues) {
        view.setFloat64(offset, value, true);
        offset += 8;
    }
    for (const value of pairValues) {
        view.setFloat64(offset, value, true);
        offset += 8;
    }
    return total;
}

describe('decodeBinaryPatch', () => {
    it('rebuilds bars and indicator pairs from Float64Array frames', () => {
        const patch = decodeBinaryPatch(makeBinaryPatch());
        expect(patch).toBeTruthy();
        expect(patch!.type).toBe('kline');
        expect(patch!.symbol).toBe('SHFE.rb2610');
        expect(patch!.bars).toHaveLength(2);
        expect(patch!.bars[1]).toEqual({
            time: 1700000060, open: 101, high: 102,
            low: 100, close: 101.5, volume: 11,
        });
        expect(patch!.items[0].data).toEqual([
            [1700000000, 100.5], [1700000060, 101.5],
        ]);
    });

    it('rebuilds vpMatrix / vpLo series from binary frames', () => {
        const header = {
            type: 'binary',
            patch: { type: 'indicator', symbol: 'X', items: [{ key: 'vp' }] },
            blobs: [
                { path: ['items', 0, 'vpMatrix'], shape: 'matrix',
                  count: 2, cols: 2 },
                { path: ['items', 0, 'vpLo'], shape: 'series', count: 3 },
            ],
        };
        let json = new TextEncoder().encode(JSON.stringify(header));
        const pad = (8 - (json.length % 8)) % 8;
        if (pad) {
            const padded = new Uint8Array(json.length + pad).fill(0x20);
            padded.set(json);
            json = padded;
        }
        const values = [1, 2, 3, 4, 100, 101, 102];
        const total = new ArrayBuffer(8 + json.length + values.length * 8);
        const bytes = new Uint8Array(total);
        bytes.set([0x44, 0x53, 0x50, 0x31], 0);
        const view = new DataView(total);
        view.setUint32(4, json.length, true);
        bytes.set(json, 8);
        let offset = 8 + json.length;
        for (const value of values) {
            view.setFloat64(offset, value, true);
            offset += 8;
        }
        const patch = decodeBinaryPatch(total);
        expect(patch).toBeTruthy();
        expect(patch!.items[0].vpMatrix).toEqual([[1, 2], [3, 4]]);
        expect(patch!.items[0].vpLo).toEqual([100, 101, 102]);
    });

    it('exposes source timestamp metadata from binary header', () => {
        const header = {
            type: 'binary', t: 1700000000123.5,
            patch: { type: 'toast', text: 'x' },
            blobs: [{ path: ['items', 0, 'data'], shape: 'pairs', count: 0 }],
        };
        let json = new TextEncoder().encode(JSON.stringify(header));
        const pad = (8 - (json.length % 8)) % 8;
        if (pad) {
            const padded = new Uint8Array(json.length + pad).fill(0x20);
            padded.set(json);
            json = padded;
        }
        const total = new ArrayBuffer(8 + json.length);
        const bytes = new Uint8Array(total);
        bytes.set([0x44, 0x53, 0x50, 0x31], 0);
        const view = new DataView(total);
        view.setUint32(4, json.length, true);
        bytes.set(json, 8);
        const decoded = decodeBinaryFrame(total);
        expect(decoded).toBeTruthy();
        expect(decoded!.sourceMs).toBe(1700000000123.5);
        expect(decoded!.patch.type).toBe('toast');
    });

    it('decodes DSP2 binary batch frames into all patches', () => {
        const itemA = {
            patch: { type: 'kline', symbol: 'A', replace: true },
            blobs: [{ path: ['bars'], shape: 'records', count: 1,
                fields: ['time', 'open', 'high', 'low', 'close', 'volume'] }],
        };
        const itemB = {
            patch: { type: 'replay', symbol: 'B', bars: [] },
            blobs: [{ path: ['items', 0, 'data'], shape: 'pairs', count: 1 }],
        };
        const header = {
            type: 'binary_batch', t: 1700000000999,
            patches: [itemA, itemB],
        };
        let json = new TextEncoder().encode(JSON.stringify(header));
        const pad = (8 - (json.length % 8)) % 8;
        if (pad) {
            const padded = new Uint8Array(json.length + pad).fill(0x20);
            padded.set(json);
            json = padded;
        }
        const values = [1700000000, 1, 2, 0.5, 1.5, 3, 1700000000, 1.25];
        const total = new ArrayBuffer(8 + json.length + values.length * 8);
        const bytes = new Uint8Array(total);
        bytes.set([0x44, 0x53, 0x50, 0x32], 0);        // 'DSP2'
        const view = new DataView(total);
        view.setUint32(4, json.length, true);
        bytes.set(json, 8);
        let offset = 8 + json.length;
        for (const value of values) {
            view.setFloat64(offset, value, true);
            offset += 8;
        }
        const decoded = decodeBinaryFrame(total);
        expect(decoded).toBeTruthy();
        expect(decoded!.sourceMs).toBe(1700000000999);
        expect(decoded!.patches).toHaveLength(2);
        expect(decoded!.patches![0].symbol).toBe('A');
        expect(decoded!.patches![0].bars[0].close).toBe(1.5);
        expect(decoded!.patches![1].symbol).toBe('B');
        expect(decoded!.patches![1].items[0].data).toEqual([[1700000000, 1.25]]);
        expect(decodeBinaryPatch(total)!.symbol).toBe('A');
    });

    it('returns null for malformed buffers', () => {
        expect(decodeBinaryPatch(new ArrayBuffer(4))).toBeNull();
        const bad = new ArrayBuffer(16);
        expect(decodeBinaryPatch(bad)).toBeNull();
    });

    it('exports WebSocketTransport class', () => {
        expect(typeof WebSocketTransport).toBe('function');
    });

    it('coalesces same-target snapshot patches with last-write-wins', () => {
        const merged = coalesceClientPatches([
            { type: 'book', symbol: 'A', page: 'chart:A', bids: [1] },
            { type: 'book', symbol: 'B', page: 'chart:B', bids: [2] },
            { type: 'toast', text: 'x' },
            { type: 'book', symbol: 'A', page: 'chart:A', bids: [3] },
            { type: 'orders', symbol: 'A', cell: 0, items: [1] },
            { type: 'orders', symbol: 'A', cell: 1, items: [2] },
            { type: 'orders', symbol: 'A', cell: 0, items: [3] },
        ]);
        const books = merged.filter((item) => item.type === 'book');
        expect(books).toHaveLength(2);
        expect(books.find((item) => item.symbol === 'A')!.bids).toEqual([3]);
        expect(books.find((item) => item.symbol === 'B')!.bids).toEqual([2]);
        const orders = merged.filter((item) => item.type === 'orders');
        expect(orders).toHaveLength(2);
        expect(orders.find((item) => item.cell === 0)!.items).toEqual([3]);
        expect(orders.find((item) => item.cell === 1)!.items).toEqual([2]);
        expect(merged.some((item) => item.type === 'toast')).toBe(true);
    });

    it('merges client-side kline deltas and indicator last batches', () => {
        const merged = coalesceClientPatches([
            { type: 'kline', symbol: 'X', replace: true,
              bars: [{ time: 1, close: 1 }, { time: 2, close: 2 }] },
            { type: 'kline', symbol: 'X', replace: false,
              bars: [{ time: 3, close: 3 }] },
            { type: 'indicator', symbol: 'X', mode: 'last',
              items: [{ key: 'MA5', kind: 'line', data: [[1, 1.0]] }] },
            { type: 'indicator', symbol: 'X', mode: 'last',
              items: [{ key: 'MA5', kind: 'line', data: [[1, 1.1], [2, 1.2]] }] },
        ]);
        expect(merged).toHaveLength(2);
        expect(merged[0].bars).toHaveLength(3);
        expect(merged[1].items[0].data).toEqual([[1, 1.1], [2, 1.2]]);
    });
});
