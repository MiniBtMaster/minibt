import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { HeatOverlay } from '../src/desk/heat-overlay';

describe('HeatOverlay legend / hover tooltip', () => {
    const originalWindow = (globalThis as any).window;
    const originalDocument = (globalThis as any).document;
    let rafQueue: Array<() => void> = [];
    let host: any;
    let listeners: Record<string, Array<(event: any) => void>> = {};

    const flushRaf = (): void => {
        let guard = 0;
        while (rafQueue.length && guard < 20) {
            guard += 1;
            const jobs = rafQueue;
            rafQueue = [];
            jobs.forEach((job) => job());
        }
    };

    const makeNode = (tag: string): any => {
        let text = '';
        const node: any = {
            tag, className: '', style: {}, title: '', children: [],
            append(...nodes: any[]) { this.children.push(...nodes); },
            appendChild(node: any) { this.children.push(node); },
            remove() {},
        };
        Object.defineProperty(node, 'textContent', {
            get() { return text; },
            set(value: string) {
                text = String(value);
                if (!text) node.children = [];
            },
        });
        return node;
    };

    const allText = (node: any): string => {
        return String(node.textContent || '')
            + (node.children || []).map(allText).join(' ');
    };

    beforeEach(() => {
        rafQueue = [];
        listeners = {};
        const ctx = {
            fillStyle: '',
            setTransform: () => {},
            clearRect: () => {},
            fillRect: () => {},
        };
        const canvas = makeNode('canvas');
        canvas.width = 0;
        canvas.height = 0;
        canvas.getContext = () => ctx;
        (globalThis as any).document = {
            createElement: (tag: string) =>
                tag === 'canvas' ? canvas : makeNode(tag),
        };
        (globalThis as any).window = {
            devicePixelRatio: 1,
            requestAnimationFrame: (cb: () => void) => {
                rafQueue.push(cb);
                return rafQueue.length;
            },
            LightweightCharts: { LineSeries: class {} },
        };
        host = {
            style: { position: '' },
            children: [],
            appendChild(node: any) { this.children.push(node); },
            getBoundingClientRect: () => ({
                left: 0, top: 0, width: 400, height: 300,
            }),
            addEventListener: (name: string, fn: (event: any) => void) => {
                (listeners[name] ||= []).push(fn);
            },
            removeEventListener: () => {},
        };
    });

    afterEach(() => {
        (globalThis as any).window = originalWindow;
        (globalThis as any).document = originalDocument;
    });

    function makeOverlay() {
        const series = {
            setData: () => {},
            priceToCoordinate: (price: number) =>
                300 - (price - 100) * 100,
        };
        const chart: any = {
            addSeries: () => series,
            removeSeries: () => {},
            timeScale: () => ({
                timeToCoordinate: (time: number) =>
                    time === 1700000000 ? 100 : 160,
            }),
        };
        const overlay = new HeatOverlay(host, chart, () => 'graphite');
        overlay.resize();
        flushRaf();
        return overlay;
    }

    const baseData = {
        matrix: [[10, 20], [30, 40]],
        bidMatrix: [[6, 12], [18, 24]],
        askMatrix: [[4, 8], [12, 16]],
        times: [1700000000, 1700000060],
        lo: 100,
        hi: 102,
        bins: 2,
        style: {
            color: '#42a5f5', alpha: 0.55,
            buyColor: '#26a69a', sellColor: '#ef5350', split: true,
        },
    };

    it('shows buy/sell legend and hover tooltip with level volume', () => {
        const overlay = makeOverlay();
        overlay.setBars([
            {time: 1700000000, close: 100},
            {time: 1700000060, close: 101},
        ]);
        overlay.setData(baseData);
        flushRaf();
        const legend = host.children.find(
            (node: any) => node.className === 'desk-heat-legend');
        const tip = host.children.find(
            (node: any) => node.className === 'desk-heat-tip');
        expect(legend.style.display).toBe('flex');
        const legendText = allText(legend);
        expect(legendText).toContain('买盘');
        expect(legendText).toContain('卖盘');
        expect(legendText).toContain('低→高');
        expect(tip.style.display).toBe('none');

        listeners.pointermove[0]({clientX: 100, clientY: 250});
        expect(tip.style.display).toBe('block');
        expect(tip.textContent).toContain('100.00–101.00');
        expect(tip.textContent).toContain('总量 10');
        expect(tip.textContent).toContain('买 6');
        expect(tip.textContent).toContain('卖 4');

        listeners.pointerleave[0]({});
        expect(tip.style.display).toBe('none');

        overlay.setData(null);
        expect(legend.style.display).toBe('none');
        expect(tip.style.display).toBe('none');
        overlay.destroy();
    });

    it('falls back to single-color legend and hides tooltip outside grid', () => {
        const overlay = makeOverlay();
        overlay.setBars([
            {time: 1700000000, close: 100},
            {time: 1700000060, close: 101},
        ]);
        overlay.setData({
            ...baseData,
            bidMatrix: [], askMatrix: [],
            style: {color: '#42a5f5', alpha: 0.55, split: false},
        });
        flushRaf();
        const legend = host.children.find(
            (node: any) => node.className === 'desk-heat-legend');
        const tip = host.children.find(
            (node: any) => node.className === 'desk-heat-tip');
        const legendText = allText(legend);
        expect(legendText).toContain('挂单量');
        expect(legendText).not.toContain('买盘');

        listeners.pointermove[0]({clientX: 100, clientY: 250});
        expect(tip.style.display).toBe('block');
        expect(tip.textContent).toContain('挂单量 10');
        expect(tip.textContent).not.toContain('买 6');

        listeners.pointermove[0]({clientX: 500, clientY: 250});
        expect(tip.style.display).toBe('none');
        overlay.destroy();
    });
});
