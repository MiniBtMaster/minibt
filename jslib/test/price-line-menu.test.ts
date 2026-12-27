import { describe, expect, it, vi } from 'vitest';
import {
    buildPriceLineMenu, closeLineQty, formatPriceLinePrice,
    type PriceLineMenuOptions,
} from '../src/desk/price-line-menu';

function options(overrides: Partial<PriceLineMenuOptions> = {})
        : PriceLineMenuOptions {
    return {
        symbol: 'DCE.l2701', price: 414.13, decimals: 2,
        long: 0, short: 0, qty: 1, canTrade: true, hasOrders: false,
        onAlert: vi.fn(), onOrder: vi.fn(), onCancel: vi.fn(),
        onHorizontal: vi.fn(), ...overrides,
    };
}

function labels(items: ReturnType<typeof buildPriceLineMenu>): string[] {
    return items.filter((item) => item.label)
        .map((item) => item.label);
}

describe('price line menu', () => {
    it('显示三个预警 + 水平线', () => {
        const menu = buildPriceLineMenu(options());
        expect(labels(menu).slice(0, 3)).toEqual([
            '上穿 414.13 添加预警',
            '下穿 414.13 添加预警',
            '穿过 414.13 添加预警',
        ]);
        expect(labels(menu).at(-1)).toBe('在 414.13 绘制水平线');
    });

    it('无仓：买入 / 卖出限价，手数来自交易页', () => {
        const opts = options({qty: 3});
        const menu = buildPriceLineMenu(opts);
        const text = labels(menu);
        expect(text).toContain('买入 3 DCE.l2701 @ 414.13 限价');
        expect(text).toContain('卖出 3 DCE.l2701 @ 414.13 限价');
        const buy = menu.find((item) => item.label.startsWith('买入'));
        buy?.run?.();
        expect(opts.onOrder).toHaveBeenCalledWith({
            side: 'buy', offset: 'open', volume: 3,
            label: '买入 3 DCE.l2701 @ 414.13 限价',
        });
    });

    it('多仓：加多 / 买平 / 平多X / 锁仓', () => {
        const opts = options({long: 5, qty: 2});
        const text = labels(buildPriceLineMenu(opts));
        expect(text).toContain('加多 2 @ 414.13 限价');
        expect(text).toContain('买平 2 @ 414.13 限价');
        expect(text).toContain('平多2 @ 414.13 限价');
        expect(text).toContain('锁仓 2 @ 414.13 限价');
    });

    it('空仓：加空 / 卖平 / 平空X / 锁仓', () => {
        const opts = options({short: 1, qty: 4});
        const text = labels(buildPriceLineMenu(opts));
        expect(text).toContain('加空 4 @ 414.13 限价');
        expect(text).toContain('卖平 4 @ 414.13 限价');
        expect(text).toContain('平空1 @ 414.13 限价');
        expect(text).toContain('锁仓 4 @ 414.13 限价');
    });

    it('锁仓：加多 / 加空 / 平空X / 平多X', () => {
        const opts = options({long: 3, short: 2, qty: 9});
        const text = labels(buildPriceLineMenu(opts));
        expect(text).toContain('加多 9 @ 414.13 限价');
        expect(text).toContain('加空 9 @ 414.13 限价');
        expect(text).toContain('平空2 @ 414.13 限价');
        expect(text).toContain('平多3 @ 414.13 限价');
    });

    it('无挂单 / 不能交易时撤单禁用', () => {
        const menu = buildPriceLineMenu(options({hasOrders: false}));
        const cancel = menu.find((item) => item.label.startsWith('撤单'));
        expect(cancel?.disabled).toBe(true);
        const disabled = buildPriceLineMenu(options({canTrade: false}));
        const buy = disabled.find((item) => item.label.startsWith('买入'));
        expect(buy?.disabled).toBe(true);
    });

    it('预警 / 水平线 / 撤单回调', () => {
        const opts = options({hasOrders: true});
        const menu = buildPriceLineMenu(opts);
        menu[0].run?.();
        menu.find((item) => item.label.startsWith('撤单'))?.run?.();
        menu.find((item) => item.label.startsWith('在 '))?.run?.();
        expect(opts.onAlert).toHaveBeenCalledWith('上穿');
        expect(opts.onCancel).toHaveBeenCalled();
        expect(opts.onHorizontal).toHaveBeenCalledWith(414.13);
    });

    it('指标预警入口：主图带闹钟图标，副图只保留指标预警 + 水平线', () => {
        const run = vi.fn();
        const alerts = [{
            label: '为 pta.macd (12, 26, 9, true, 0) 添加预警…',
            run,
        }];
        const main = buildPriceLineMenu(options({indicatorAlerts: alerts}));
        expect(labels(main)[0]).toBe('为 pta.macd (12, 26, 9, true, 0) 添加预警…');
        expect(main[0].icon).toContain('<svg');
        main[0].run?.();
        expect(run).toHaveBeenCalled();
        expect(labels(main)).toContain('上穿 414.13 添加预警');

        const sub = buildPriceLineMenu(options({
            indicatorAlerts: alerts, subpane: true,
        }));
        expect(labels(sub)).toEqual([
            '为 pta.macd (12, 26, 9, true, 0) 添加预警…',
            '在 414.13 绘制水平线',
        ]);
        expect(labels(sub)).not.toContain('买入 1 DCE.l2701 @ 414.13 限价');
    });

    it('价格 / 手数夹取', () => {
        expect(formatPriceLinePrice(414.1, 2)).toBe('414.10');
        expect(closeLineQty(9, 2)).toBe(2);
        expect(closeLineQty(0, 0)).toBe(1);
    });
});
