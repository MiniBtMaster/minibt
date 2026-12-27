import { describe, expect, it, vi } from 'vitest';
import {
    CompareSeries, alignCompareBarsToMain, clipReplayCompareBars,
    compareLegendHtml, compareSymbolBlockReason, filterCompareCandidates,
} from '../src/desk/compare';
import { axisForBars } from '../src/desk/chart-time-axis';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function fakeChart() {
    const scales: Record<string, any> = {
        left: {applyOptions: vi.fn(), width: () => 52},
        right: {applyOptions: vi.fn(), width: () => 58},
    };
    const series: any[] = [];
    const chart = {
        priceScale: vi.fn((id: string) => scales[id]),
        addSeries: vi.fn((definition: unknown, options: any) => {
            const scale = scales[String(options?.priceScaleId || 'right')];
            const item = {
                definition, options, data: [] as any[],
                setData: vi.fn((rows: any[]) => { item.data = rows; }),
                priceScale: vi.fn(() => scale),
            };
            series.push(item);
            return item;
        }),
        removeSeries: vi.fn(),
    };
    const handler = {
        chart,
        series: {applyOptions: vi.fn()},
        setLeftScaleVisible: vi.fn(),
    };
    return {chart, handler, series, scales};
}

describe('CompareSeries', () => {
    it('新价格坐标使用左轴，并通过 series.priceScale 显示（兼容副图）', () => {
        const {chart, handler, series, scales} = fakeChart();
        const holder = new CompareSeries();
        holder.attach(handler, {
            symbol: 'OTHER', mode: 'price',
            bars: [
                {time: 1, open: 49, high: 51, low: 48, close: 50},
                {time: 2, open: 50, high: 56, low: 49, close: 55},
            ],
        });
        expect(chart.addSeries).toHaveBeenCalledTimes(1);
        expect(series[0].options.priceScaleId).toBe('left');
        expect(series[0].data.map((row) => row.value)).toEqual([50, 55]);
        // 不再调用 chart.priceScale('left')：多 pane 时它会抛 Value is null
        expect(chart.priceScale).not.toHaveBeenCalled();
        expect(scales.left.applyOptions).toHaveBeenCalledWith({
            visible: true, autoScale: true, mode: 0,
            scaleMargins: {top: 0.1, bottom: 0.1},
        });
        expect(handler.series.applyOptions).toHaveBeenCalledWith({visible: true});
        expect(holder.leftWidth()).toBe(52);
    });


    it('相同坐标：与主图共用右轴，直接显示比较商品真实价格', () => {
        const {chart, handler, series, scales} = fakeChart();
        const holder = new CompareSeries();
        holder.attach(handler, {
            symbol: 'OTHER', mode: 'same',
            bars: [
                {time: 1, open: 49, high: 51, low: 48, close: 50},
                {time: 2, open: 50, high: 56, low: 49, close: 55},
            ],
        });
        expect(series[0].options.priceScaleId).toBe('compare');
        expect(series[0].options.lastValueVisible).toBe(false);
        expect(series[0].data.map((row) => row.value)).toEqual([50, 55]);
        expect(handler.setLeftScaleVisible).toHaveBeenCalledWith(false);
        expect(holder.leftWidth()).toBe(0);
        expect(scales.left.applyOptions).not.toHaveBeenCalled();
    });


    it('相同 bars 重复 update 不重复 setData（重绘 memo）', () => {
        const {handler, series} = fakeChart();
        const holder = new CompareSeries();
        const bars = [
            {time: 1, open: 49, high: 51, low: 48, close: 50},
            {time: 2, open: 50, high: 56, low: 49, close: 55},
        ];
        holder.attach(handler, {symbol: 'OTHER', mode: 'price', bars});
        expect(series[0].setData).toHaveBeenCalledTimes(1);
        expect(holder.update({
            symbol: 'OTHER', mode: 'price', bars: bars.map((row) => ({...row})),
        })).toBe(true);
        expect(series[0].setData).toHaveBeenCalledTimes(1);
        // 最后一根 close 变了才重新 setData
        expect(holder.update({
            symbol: 'OTHER', mode: 'price',
            bars: [...bars.slice(0, 1), {...bars[1], close: 56}],
        })).toBe(true);
        expect(series[0].setData).toHaveBeenCalledTimes(2);
    });

    it('同一模式实时更新只 setData，并同步左轴边框色', () => {
        const {handler, series, scales} = fakeChart();
        const holder = new CompareSeries();
        holder.attach(handler, {
            symbol: 'OTHER', mode: 'price', borderColor: '#e3e6ea',
            bars: [{time: 1, open: 49, high: 51, low: 48, close: 50}],
        });
        expect(scales.left.applyOptions).toHaveBeenCalledWith(
            expect.objectContaining({borderColor: '#e3e6ea'}));
        expect(holder.update({
            symbol: 'OTHER', mode: 'price', borderColor: '#e3e6ea',
            bars: [
                {time: 1, open: 49, high: 51, low: 48, close: 50},
                {time: 2, open: 50, high: 56, low: 49, close: 55},
            ],
        })).toBe(true);
        expect(series[0].data.map((row) => row.value)).toEqual([50, 55]);
    });

    it('蜡烛图叠加到左轴，不改主图数据，也不隐藏主序列', () => {
        const {chart, handler, series, scales} = fakeChart();
        const holder = new CompareSeries();
        holder.attach(handler, {
            symbol: 'OTHER', mode: 'candles',
            bars: [{time: 1, open: 49, high: 51, low: 48, close: 50}],
        });
        expect(series[0].options.priceScaleId).toBe('left');
        expect(series[0].definition.type).toBe('Candlestick');
        expect(series[0].data[0]).toMatchObject({
            open: 49, high: 51, low: 48, close: 50,
        });
        expect(scales.left.applyOptions).toHaveBeenCalledWith(expect.objectContaining({
            visible: true, mode: 0,
        }));
        expect(handler.series.applyOptions).toHaveBeenCalledWith({visible: true});
        expect(chart.priceScale).not.toHaveBeenCalled();
    });

    it('移除比较商品时先隐藏左轴，再移除第二组 series', () => {
        const {chart, handler, scales} = fakeChart();
        const holder = new CompareSeries();
        holder.attach(handler, {
            symbol: 'OTHER', mode: 'price',
            bars: [{time: 1, open: 49, high: 51, low: 48, close: 50}],
        });
        holder.clear();
        expect(scales.left.applyOptions).toHaveBeenLastCalledWith({
            visible: false,
        });
        expect(chart.removeSeries).toHaveBeenCalledTimes(1);
        expect(holder.leftWidth()).toBe(0);
    });
});

describe('compareLegendHtml', () => {
    it('标签最后一行：图标 + 名称 + 周期 + 市场 + 最新价 + 涨跌幅', () => {
        const html = compareLegendHtml({
            symbol: 'US.TEST', name: 'Test Co', mode: 'price',
            bars: [
                {time: 1, open: 100, high: 101, low: 99, close: 100},
                {time: 2, open: 101, high: 111, low: 100, close: 110},
            ],
        }, '1天');
        expect(html).toContain('desk-kline-badge');
        expect(html).toContain('Test Co');
        expect(html).toContain('1天');
        expect(html).toContain('US');
        expect(html).toContain('110.00');
        expect(html).toContain('+10.00 (+10.00%)');
        expect(html).toContain('desk-kline-change up');
    });

    it('下跌用 down 颜色；没有数据返回空字符串', () => {
        const html = compareLegendHtml({
            symbol: 'TEST', bars: [
                {time: 1, open: 100, high: 101, low: 99, close: 100},
                {time: 2, open: 100, high: 101, low: 89, close: 90},
            ],
        }, '1分');
        expect(html).toContain('desk-kline-change down');
        expect(html).toContain('-10.00 (-10.00%)');
        expect(compareLegendHtml({symbol: 'TEST', bars: []}, '1分')).toBe('');
    });
});


describe('clipReplayCompareBars', () => {
    const bar = (time: number, close = 10) => ({
        time, open: close, high: close + 1, low: close - 1, close,
    });

    it('按主图当前回放时间段左右截取，不加载完整比较数据', () => {
        const main = [bar(100), bar(160), bar(220)];
        const compare = [bar(40), bar(100), bar(160), bar(220), bar(280)];
        const clipped = clipReplayCompareBars(main, compare, 10);
        expect(clipped.map((item) => item.time)).toEqual([100, 160, 220]);
    });

    it('暂停在 seek 位置时也立即截取到当前回放段', () => {
        const main = [bar(60), bar(120)];
        const compare = [bar(60), bar(120), bar(180), bar(240), bar(300), bar(360)];
        // 主图回放总长 6 根；当前停在 2 根（暂停）
        const clipped = clipReplayCompareBars(main, compare, 6);
        expect(clipped.map((item) => item.time)).toEqual([60, 120]);
    });

    it('时间戳完全对不上时按比例兜底', () => {
        const main = [bar(1000), bar(1060)];
        const compare = [bar(1), bar(2), bar(3), bar(4), bar(5), bar(6)];
        const clipped = clipReplayCompareBars(main, compare, 6);
        expect(clipped.map((item) => item.time)).toEqual([1, 2]);
    });
});


describe('比较商品候选校验：不能选自身 / 切换排除当前比较合约 ✓', () => {
    const rows = [
        {symbol: 'SHFE.rb2610'},
        {symbol: 'SHFE.hc2610'},
        {symbol: 'DCE.i2609'},
    ];

    it('添加比较商品时排除当前图表合约自身', () => {
        expect(filterCompareCandidates(rows, 'SHFE.rb2610')
            .map((item) => item.symbol))
            .toEqual(['SHFE.hc2610', 'DCE.i2609']);
        expect(compareSymbolBlockReason('SHFE.rb2610', 'SHFE.rb2610'))
            .toBe('比较商品不能选择当前图表合约自身');
    });

    it('切换比较商品时排除当前图表合约 + 当前比较合约', () => {
        expect(filterCompareCandidates(
            rows, 'SHFE.rb2610', 'SHFE.hc2610', true)
            .map((item) => item.symbol))
            .toEqual(['DCE.i2609']);
        expect(compareSymbolBlockReason(
            'SHFE.rb2610', 'SHFE.rb2610', 'SHFE.hc2610', true))
            .toBe('比较商品不能选择当前图表合约自身');
        expect(compareSymbolBlockReason(
            'SHFE.hc2610', 'SHFE.rb2610', 'SHFE.hc2610', true))
            .toBe('当前已比较该合约，无需切换');
        expect(compareSymbolBlockReason(
            'DCE.i2609', 'SHFE.rb2610', 'SHFE.hc2610', true))
            .toBe('');
    });

    it('未真正切换时当前比较合约可作为普通比较候选', () => {
        expect(compareSymbolBlockReason('SHFE.hc2610', 'SHFE.rb2610'))
            .toBe('');
    });
});


describe('时间轴压缩：比较商品与主图共用画布时间', () => {
    const bar = (time: number, close = 10) => ({
        time, open: close, high: close + 1, low: close - 1, close,
    });

    it('比较 bars 映射到主图虚拟时间，避免把时间轴拉回真实日期', () => {
        const main = [
            {time: 1000}, {time: 1060}, {time: 1120}, {time: 5000},
        ];
        const axis = axisForBars(main);
        expect(axis?.compressed).toBe(true);
        const compare = [bar(1000, 20), bar(1120, 22), bar(5000, 24)];
        const aligned = alignCompareBarsToMain(compare, main, axis);
        expect(aligned.map((row) => row.time)).toEqual([
            axis!.virtualAt(0), axis!.virtualAt(2), axis!.virtualAt(3),
        ]);
        expect(aligned[aligned.length - 1].time).toBe(axis!.virtualAt(3));
        expect(aligned[aligned.length - 1].time).toBeLessThan(5000);
        // 轴读数回到真实时间：十字线在不同位置会得到不同的真实时间（不再夹到最后）
        expect(axis!.toReal(aligned[0].time)).toBe(1000);
        expect(axis!.toReal(aligned[aligned.length - 1].time)).toBe(5000);
        // 实际 3000 根 60s 行情：虚拟最后一天远早于真实最后一天，但两者都在主图轴上
        expect(aligned.every((row) =>
            row.time >= axis!.virtualAt(0)
            && row.time <= axis!.virtualAt(3))).toBe(true);
    });

    it('主图时间段外的比较点被过滤，同槽位去重且保持严格递增', () => {
        const main = [{time: 1000}, {time: 1060}, {time: 5000}];
        const axis = axisForBars(main);
        const aligned = alignCompareBarsToMain([
            bar(10, 1), bar(1000, 2), bar(1060, 3),
            bar(1070, 4), bar(4900, 5), bar(9999, 6),
        ], main, axis);
        expect(aligned.map((row) => row.time)).toEqual([
            axis!.virtualAt(0), axis!.virtualAt(1), axis!.virtualAt(2),
        ]);
        // 1060 / 1070 都落到主图第 2 根槽位 → 以后一根为准；4900 落到最后一根
        expect(aligned[1].close).toBe(4);
        expect(aligned[aligned.length - 1].close).toBe(5);
        for (let i = 1; i < aligned.length; i += 1) {
            expect(aligned[i].time).toBeGreaterThan(aligned[i - 1].time);
        }
    });

    it('不压缩时原样返回；共享 payload 会按当前格时间轴对齐', () => {
        const raw = [bar(1000, 20), bar(1200, 21)];
        expect(alignCompareBarsToMain(raw, [{time: 1000}, {time: 1200}],
            null)).toBe(raw);
        const main = [
            bar(1000, 10), bar(1060, 11), bar(1120, 12), bar(5000, 13),
        ];
        const axis = axisForBars(main);
        const page: any = {
            __localChartPage: false,
            cellBars: [main],
            bars: main,
            cellTimeAxes: [axis],
            compareInfo: [{
                symbol: 'OTHER', cycle: 60, mode: 'price',
                bars: [bar(1000, 20), bar(5000, 24)],
            }],
            compareSeries: [{update: vi.fn()}],
            replaying: false,
            _gapAxis(cell: number) {
                return cell === 0 ? axis : null;
            },
        };
        Object.assign(page, chartPageSharedMethods);
        const display = page._compareDisplayPayload(0, page.compareInfo[0]);
        expect(display.bars.map((row: any) => row.time)).toEqual([
            axis!.virtualAt(0), axis!.virtualAt(3),
        ]);
        page._syncCompareChartTimes(0);
        expect(page.compareSeries[0].update).toHaveBeenCalledTimes(1);
        const written = page.compareSeries[0].update.mock.calls[0][0];
        expect(written.bars[written.bars.length - 1].time)
            .toBe(axis!.virtualAt(3));
        // 比较商品信息仍保留真实时间（图例 / 工作区 / 画线映射用）
        expect(page.compareInfo[0].bars[1].time).toBe(5000);
    });
});
