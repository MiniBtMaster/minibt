import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { VpOverlay } from '../src/desk/vp-overlay';

describe('VpOverlay paint memo (第 6 项)', () => {
    let fillRects = 0;
    let setDataCalls = 0;
    let rafQueue: Array<() => void> = [];
    const originalWindow = (globalThis as any).window;
    const originalDocument = (globalThis as any).document;

    const flushRaf = (): void => {
        let guard = 0;
        while (rafQueue.length && guard < 20) {
            guard += 1;
            const jobs = rafQueue;
            rafQueue = [];
            jobs.forEach((job) => job());
        }
    };

    beforeEach(() => {
        fillRects = 0;
        setDataCalls = 0;
        rafQueue = [];
        const ctx = {
            fillStyle: '', strokeStyle: '', lineWidth: 1,
            setTransform: () => {},
            clearRect: () => {},
            fillRect: () => { fillRects += 1; },
            strokeRect: () => {},
            beginPath: () => {}, moveTo: () => {}, lineTo: () => {},
            stroke: () => {},
        };
        const canvas: any = {
            className: '', style: {}, width: 0, height: 0,
            getContext: () => ctx,
            remove: () => {},
        };
        (globalThis as any).document = {
            createElement: () => canvas,
        };
        (globalThis as any).window = {
            devicePixelRatio: 1,
            requestAnimationFrame: (cb: () => void) => {
                rafQueue.push(cb);
                return rafQueue.length;
            },
            LightweightCharts: {LineSeries: class {}},
            localStorage: {getItem: () => null, setItem: () => {}},
        };
    });

    afterEach(() => {
        (globalThis as any).window = originalWindow;
        (globalThis as any).document = originalDocument;
    });

    function makeOverlay() {
        const series = {
            setData: () => { setDataCalls += 1; },
            priceToCoordinate: (price: number) => 300 - (price - 100) * 10,
        };
        const chart: any = {
            addSeries: () => series,
            removeSeries: () => {},
            timeScale: () => ({width: () => 400, height: () => 300}),
        };
        const host: any = {
            style: {position: ''},
            appendChild: () => {},
            getBoundingClientRect: () => ({width: 400, height: 300}),
        };
        const overlay = new VpOverlay(host, chart, () => 'dark');
        overlay.resize();
        flushRaf();
        return overlay;
    }

    it('相同 bars / 相同 VP 数据不重复 setData 或重画画布', () => {
        const overlay = makeOverlay();
        const bars = [
            {time: 1, close: 100},
            {time: 2, close: 101},
        ];
        overlay.setBars(bars);
        flushRaf();
        expect(setDataCalls).toBe(1);

        overlay.setBars(bars.map((bar) => ({...bar})));
        flushRaf();
        expect(setDataCalls).toBe(1);

        const data = {
            matrix: [[1, 2, 3], [2, 3, 4]],
            lo: [100, 100], hi: [103, 103],
            times: [1, 2],
            style: {
                bar_color: '#3498db', poc_color: '#f39c12',
                fill_alpha: 0.6, bin_ratio: 0.88, profile_frac: 0.3,
            },
        };
        overlay.setData(data);
        flushRaf();
        const painted = fillRects;
        expect(painted).toBeGreaterThan(0);

        // 相同数据（新对象）→ 重绘 key 相同 → 跳过画布
        overlay.setData(JSON.parse(JSON.stringify(data)));
        flushRaf();
        expect(fillRects).toBe(painted);

        // 最后一根分布变了 → 重新绘制
        overlay.setData({
            ...data,
            matrix: [[1, 2, 3], [2, 20, 4]],
        });
        flushRaf();
        expect(fillRects).toBeGreaterThan(painted);

        // bars 最后一根 close 变了 → 重新 setData
        overlay.setBars([...bars.slice(0, 1), {time: 2, close: 102}]);
        flushRaf();
        expect(setDataCalls).toBe(2);
    });
});
