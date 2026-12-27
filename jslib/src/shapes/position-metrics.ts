/**
 * 仓位工具专业计算（对齐 Talyx positionMetrics ✓）
 *
 * 支持：
 * - 多 / 空方向；
 * - 合约乘数 pointValue（volume_multiple）；
 * - 风险模式：账户百分比 / 固定金额；
 * - 杠杆上限、手数精度（向下取整不超风险 / 不超杠杆）；
 * - 名义价值 cost、目标 / 止损后账户余额。
 */
export interface PositionMetricOptions {
    accountSize?: number;
    lotSize?: number;
    riskPercent?: number;
    riskAmount?: number;
    risk?: number;
    riskMode?: string;
    leverage?: number;
    qtyPrecision?: number;
    pointValue?: number;
    marginRate?: number;
}

export interface PositionMetrics {
    entry: number;
    target: number;
    stop: number;
    reward: number;
    risk: number;
    rewardRisk: number | null;
    riskAmount: number | null;
    quantity: number | null;
    profit: number | null;
    loss: number | null;
    /** 名义价值：entry × qty × pointValue × lotSize */
    cost: number | null;
    /** 保证金占用（cost × marginRate；未配置保证金率返回 null） */
    margin: number | null;
    targetBalance: number | null;
    stopBalance: number | null;
}

function finite(value: unknown, fallback = 0): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

export function positionMetrics(
    kind: 'long' | 'short',
    prices: [number, number, number] | number[],
    options: PositionMetricOptions = {},
    pointValue?: number | null,
): PositionMetrics {
    const entry = finite(prices?.[0]);
    const target = finite(prices?.[1], entry);
    const stop = finite(prices?.[2], entry);
    const direction = kind === 'short' ? -1 : 1;
    const reward = (target - entry) * direction;
    const risk = (entry - stop) * direction;
    const accountRaw = options.accountSize;
    const account = accountRaw === undefined || accountRaw === null
        ? null : finite(accountRaw, 0);
    const lot = Math.max(0.0000001, finite(options.lotSize, 1));
    const leverage = Math.max(0.0000001, finite(options.leverage, 1));
    const qtyPrecision = Math.max(0, Math.min(8,
        Math.round(finite(options.qtyPrecision, 2))));
    const scale = 10 ** qtyPrecision;
    const mode = String(options.riskMode || 'percent').toLowerCase();
    const configuredRisk = mode === 'amount'
        ? finite(options.riskAmount ?? options.risk, 100)
        : finite(options.riskPercent ?? options.risk, 1);
    const riskAmount = account === null ? null
        : (mode === 'amount' ? configuredRisk : account * configuredRisk / 100);
    const pv = pointValue === undefined || pointValue === null
        ? options.pointValue : pointValue;
    const value = finite(pv, 1);
    let quantity: number | null = null;
    if (account !== null && account > 0 && riskAmount !== null
            && riskAmount >= 0 && risk > 0 && reward >= 0 && entry > 0
            && value > 0 && lot > 0 && leverage > 0) {
        const riskQuantity = riskAmount / (risk * value * lot);
        const leverageQuantity = account * leverage / (entry * value * lot);
        quantity = Math.floor(Math.min(riskQuantity, leverageQuantity)
            * scale) / scale;
        if (!Number.isFinite(quantity) || quantity < 0) quantity = null;
    }
    const profit = quantity === null ? null
        : reward * quantity * value * lot;
    const loss = quantity === null ? null
        : risk * quantity * value * lot;
    const cost = quantity === null ? null
        : entry * quantity * value * lot;
    const marginRate = Math.max(0, finite(options.marginRate, 0));
    const margin = cost === null || !(marginRate > 0)
        ? null : cost * marginRate;
    return {
        entry, target, stop, reward, risk,
        rewardRisk: risk > 0 ? reward / risk : null,
        riskAmount, quantity, profit, loss, cost, margin,
        targetBalance: account !== null && profit !== null
            ? account + profit : null,
        stopBalance: account !== null && loss !== null
            ? account - loss : null,
    };
}

/** 按输入价格 tick 对齐（可选；不传原样返回） */
export function alignToTick(value: number, tick?: number | null): number {
    const step = Math.abs(finite(tick, 0));
    if (!(step > 0) || !Number.isFinite(value)) return value;
    return Math.round(value / step) * step;
}
