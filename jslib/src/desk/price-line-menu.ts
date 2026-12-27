/**
 * 价格轴右侧 `+` 菜单（TradingView user-price-lines 同款交互）
 *
 * 实时图表 / 本地图表共用：
 *   - 三个价格预警：上穿 / 下穿 / 穿过
 *   - 按当前仓位给出和交易页一致的四个限价按钮
 *   - 撤单（当前合约全部挂单）
 *   - 用当前价格绘制水平线（复用画线工具箱的 HorizontalLine）
 *
 * 价格 = 点击 `+` 时的价格；手数 = 交易页手数框。
 */
import { showMenuTopRight, type MenuItem } from './menu';
import { ICON_BELL } from './icons';

export interface PriceLineOrder {
    side: 'buy' | 'sell';
    offset: 'open' | 'close';
    volume: number;
    label: string;
}

export interface PriceLineMenuOptions {
    symbol: string;
    price: number;
    decimals: number;
    /** 多 / 空持仓（锁仓两边都 > 0） */
    long: number;
    short: number;
    /** 交易页手数框当前值（默认 1） */
    qty: number;
    /** 当前账户能不能交易（主连 / 未登录 / 回放只读 → false） */
    canTrade: boolean;
    /** 当前合约有没有未成交挂单 */
    hasOrders: boolean;
    /** 指标线预警入口（主图 / 副图当前 pane 的指标；和指标「更多」第一个菜单同款 ✓） */
    indicatorAlerts?: Array<{label: string; title?: string; run: () => void}>;
    /** 副图价格轴：只显示当前 pane 的指标预警 + 水平线（不显示合约下单）✓ */
    subpane?: boolean;
    onAlert: (cross: '上穿' | '下穿' | '穿过') => void;
    onOrder: (order: PriceLineOrder) => void;
    onCancel: () => void;
    onHorizontal: (price: number) => void;
}

/** 价格显示（和交易页小数位一致；没有小数位时退回 2 位） */
export function formatPriceLinePrice(price: number, decimals = 2): string {
    const value = Number(price);
    if (!Number.isFinite(value)) return '--';
    return value.toFixed(Math.max(0, Math.min(6, Number(decimals) || 0)));
}

/** 手数：整数、至少 1；「平多X / 平空X」夹在持仓内 */
export function priceLineQty(raw: number): number {
    const value = Math.round(Number(raw) || 1);
    return Number.isFinite(value) && value > 0 ? value : 1;
}

export function closeLineQty(raw: number, available: number): number {
    const cap = Math.max(0, Math.round(Number(available) || 0));
    if (cap <= 0) return 1;
    return Math.max(1, Math.min(priceLineQty(raw), cap));
}

/**
 * 生成菜单项（纯函数，方便单测）
 *
 * 交易页四按钮的定义在 `replay-ticket.ts`：
 *   多仓：加多 / 买平 / 平多X / 锁仓
 *   空仓：加空 / 卖平 / 平空X / 锁仓
 *   无仓：买开 / 卖开
 *   锁仓：加多 / 加空 / 平空X / 平多X
 * 注意：多仓第二项「买平」实际是 sell+close（卖出平多）；空仓第二项
 * 「卖平」实际是 buy+close（买入平空）。菜单文字沿用交易页，但 tooltip
 * 写清实际方向，避免误点。
 */
export function buildPriceLineMenu(
        options: PriceLineMenuOptions): MenuItem[] {
    const price = formatPriceLinePrice(options.price, options.decimals);
    const qty = priceLineQty(options.qty);
    const long = Math.max(0, Math.round(Number(options.long) || 0));
    const short = Math.max(0, Math.round(Number(options.short) || 0));
    const items: MenuItem[] = [];
    const indicatorAlerts = options.indicatorAlerts || [];
    for (const entry of indicatorAlerts) {
        items.push({
            label: entry.label,
            title: entry.title || entry.label,
            icon: ICON_BELL,
            run: entry.run,
        });
    }
    if (indicatorAlerts.length) {
        items.push({label: '', separator: true, disabled: true});
    }
    // ★ 副图的价格是**指标值**（MACD / RSI 等），不是合约价：
    //   不能再拿它去下合约限价单 / 设合约价格预警 ✗
    if (options.subpane) {
        items.push({
            label: `在 ${price} 绘制水平线`,
            title: '在当前副图用该指标值绘制水平线（可保存 / 清除）',
            run: () => options.onHorizontal(options.price),
        });
        return items;
    }
    const alert = (cross: '上穿' | '下穿' | '穿过') => ({
        label: `${cross} ${price} 添加预警`,
        title: `以 ${price} 在 ${options.symbol} 上添加${cross}预警`,
        run: () => options.onAlert(cross),
    });
    items.push(alert('上穿'), alert('下穿'), alert('穿过'));
    items.push({label: '', separator: true, disabled: true});
    const order = (label: string, side: 'buy' | 'sell',
                   offset: 'open' | 'close', volume: number,
                   tip: string): MenuItem => ({
        label,
        title: tip,
        disabled: !options.canTrade,
        run: () => options.onOrder({
            side, offset, volume, label,
        }),
    });
    if (long > 0 && short > 0) {
        items.push(
            order(`加多 ${qty} @ ${price} 限价`, 'buy', 'open', qty,
                  '买入开多（和现有空头锁仓）'),
            order(`加空 ${qty} @ ${price} 限价`, 'sell', 'open', qty,
                  '卖出开空（和现有多头锁仓）'),
            order(`平空${closeLineQty(qty, short)} @ ${price} 限价`,
                  'buy', 'close', closeLineQty(qty, short),
                  '买入平掉空头（最多到空头持仓）'),
            order(`平多${closeLineQty(qty, long)} @ ${price} 限价`,
                  'sell', 'close', closeLineQty(qty, long),
                  '卖出平掉多头（最多到多头持仓）'),
        );
    } else if (long > 0) {
        items.push(
            order(`加多 ${qty} @ ${price} 限价`, 'buy', 'open', qty,
                  '买入加多'),
            order(`买平 ${qty} @ ${price} 限价`, 'sell', 'close', qty,
                  '实际是卖出平多（交易页第二个按钮）'),
            order(`平多${closeLineQty(qty, long)} @ ${price} 限价`,
                  'sell', 'close', closeLineQty(qty, long),
                  '卖出平掉多头（最多到多头持仓）'),
            order(`锁仓 ${qty} @ ${price} 限价`, 'sell', 'open', qty,
                  '卖出开空，和现有多头锁仓'),
        );
    } else if (short > 0) {
        items.push(
            order(`加空 ${qty} @ ${price} 限价`, 'sell', 'open', qty,
                  '卖出加空'),
            order(`卖平 ${qty} @ ${price} 限价`, 'buy', 'close', qty,
                  '实际是买入平空（交易页第二个按钮）'),
            order(`平空${closeLineQty(qty, short)} @ ${price} 限价`,
                  'buy', 'close', closeLineQty(qty, short),
                  '买入平掉空头（最多到空头持仓）'),
            order(`锁仓 ${qty} @ ${price} 限价`, 'buy', 'open', qty,
                  '买入开多，和现有空头锁仓'),
        );
    } else {
        items.push(
            order(`买入 ${qty} ${options.symbol} @ ${price} 限价`,
                  'buy', 'open', qty, '买入开多（限价）'),
            order(`卖出 ${qty} ${options.symbol} @ ${price} 限价`,
                  'sell', 'open', qty, '卖出开空（限价）'),
        );
    }
    items.push({
        label: '撤单（当前合约全部挂单）',
        title: '撤掉当前合约所有未成交挂单',
        disabled: !options.canTrade || !options.hasOrders,
        run: () => options.onCancel(),
    });
    items.push({label: '', separator: true, disabled: true});
    items.push({
        label: `在 ${price} 绘制水平线`,
        title: '用点击 + 时的价格绘制水平线（和画线工具的水平线相同）',
        run: () => options.onHorizontal(options.price),
    });
    return items;
}

/**
 * 打开菜单：菜单**右上角**贴在鼠标 / `+` 的位置，向左下展开 ✓
 *
 * `point` = 点击 `+` 时的鼠标坐标；没有就退回按钮右上角。
 */
export function openPriceLineMenu(
        anchor: HTMLElement, options: PriceLineMenuOptions,
        point?: {x: number; y: number}): void {
    const rect = anchor.getBoundingClientRect();
    const x = Number(point?.x ?? rect.right);
    const y = Number(point?.y ?? rect.top);
    showMenuTopRight(Number.isFinite(x) ? x : rect.right,
                     Number.isFinite(y) ? y : rect.top,
                     buildPriceLineMenu(options));
}

/** 创建价格轴 `+` 按钮（定位 / 显隐由宿主图表页负责） */
export function createPricePlusButton(): HTMLButtonElement {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'desk-price-plus';
    // 圆圈 + 号（用户 2026-12-13 指定 ✓）
    button.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" '
        + 'fill="none" stroke="currentColor" stroke-width="1.8" '
        + 'stroke-linecap="round" aria-hidden="true">'
        + '<circle cx="12" cy="12" r="9"/>'
        + '<path d="M12 7.5v9M7.5 12h9"/></svg>';
    button.title = '价格操作（预警 / 交易 / 水平线）';
    return button;
}
