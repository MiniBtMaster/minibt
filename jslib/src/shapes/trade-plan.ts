/** 第 6 轮 Item 4：交易计划强化（费用/滑点/爆仓价/分批止盈/挂单计划）✓ */
import {
    PositionMetricOptions, positionMetrics,
} from './position-metrics';
import { ct } from '../desk/chart-text-i18n';

export interface TradePlanOptions extends PositionMetricOptions {
    feeRate?: number;
    slippageTicks?: number;
    tickSize?: number;
    maintenanceMarginRate?: number;
    targets?: string | number[] | Array<{ price: number; weight?: number }>;
    takeProfitWeights?: number[];
}

export interface TradePlanTarget {
    price: number;
    weight: number;
    qty: number | null;
    profit: number | null;
    fee: number | null;
    netProfit: number | null;
    rMultiple: number | null;
    pctFromEntry: number | null;
}

export interface TradePlanMetrics {
    entry: number;
    target: number;
    stop: number;
    side: 'long' | 'short';
    quantity: number | null;
    rewardRisk: number | null;
    rewardRiskAfterCosts: number | null;
    riskAmount: number | null;
    cost: number | null;
    margin: number | null;
    profit: number | null;
    loss: number | null;
    targetBalance: number | null;
    stopBalance: number | null;
    feeEntry: number | null;
    feeExit: number | null;
    slippageCost: number | null;
    feeRate: number;
    slippageTicks: number;
    tickSize: number;
    leverage: number;
    liquidationPrice: number | null;
    targets: TradePlanTarget[];
    summary: string;
}

function finite(value: unknown, fallback = 0): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

/** 解析目标：`100:0.5, 110:0.5` / 数组 / 单值（用于分批止盈）✓ */
export function parseTradeTargets(
    raw: TradePlanOptions['targets'],
): Array<{ price: number; weight: number | null }> {
    const out: Array<{ price: number; weight: number | null }> = [];
    const push = (price: unknown, weight?: unknown) => {
        const p = finite(price, NaN);
        if (!Number.isFinite(p) || p <= 0) return;
        const w = weight === undefined || weight === null
            ? null : finite(weight, NaN);
        out.push({ price: p, weight: w !== null
            && Number.isFinite(w) && w > 0 ? w : null });
    };
    if (Array.isArray(raw)) {
        for (const row of raw) {
            if (row && typeof row === 'object') {
                push((row as any).price, (row as any).weight);
            } else {
                push(row);
            }
        }
    } else if (typeof raw === 'string') {
        for (const part of raw.split(/[;,，\n]+/)) {
            const text = part.trim();
            if (!text) continue;
            const m = /^(-?[\d.]+)\s*(?::|@|\s)\s*(-?[\d.]+)?$/.exec(text);
            if (m) push(m[1], m[2]);
            else push(text);
        }
    } else if (raw !== undefined && raw !== null) {
        push(raw);
    }
    return out;
}

export function tradePlanMetrics(
    kind: 'long' | 'short', entry: number, target: number, stop: number,
    options: TradePlanOptions = {},
): TradePlanMetrics {
    const base = positionMetrics(kind, [entry, target, stop], options);
    const dir = kind === 'short' ? -1 : 1;
    const pointValue = finite(options.pointValue, 1) || 1;
    const lot = Math.max(1e-7, finite(options.lotSize, 1));
    const fees = Math.max(0, finite(options.feeRate, 0));
    const slipTicks = Math.max(0, finite(options.slippageTicks, 0));
    const tickSize = Math.max(0, finite(options.tickSize, 0));
    const leverage = Math.max(1e-7, finite(options.leverage, 1));
    const mmr = Math.max(0, Math.min(0.99,
        finite(options.maintenanceMarginRate, 0)));
    const qty = base.quantity;
    const notional = qty === null ? null
        : entry * qty * pointValue * lot;
    const feeEntry = notional === null ? null : notional * fees;
    const feeExit = base.profit === null || notional === null
        ? (notional === null ? null : notional * fees)
        : Math.abs((entry + (target - entry)) * qty! * pointValue * lot)
            * fees;
    const slipCost = notional === null || tickSize <= 0 || slipTicks <= 0
        ? (notional === null ? null : 0)
        : notional * (slipTicks * tickSize / Math.max(entry, 1e-9));
    const roundTripSlip = slipCost === null ? null : slipCost * 2;
    const totalCost = feeEntry === null || feeExit === null
        || roundTripSlip === null
        ? null : feeEntry + feeExit + roundTripSlip;
    const grossProfit = base.profit;
    const netProfit = grossProfit === null || totalCost === null
        ? null : grossProfit - totalCost;
    const riskAfter = base.risk === 0 ? null
        : (base.reward - (totalCost === null || qty === null ? 0
            : totalCost / Math.max(qty * pointValue * lot, 1e-9)))
            / base.risk;
    let liquidationPrice: number | null = null;
    if (entry > 0 && leverage > 0) {
        const move = Math.max(0, (1 - mmr) / leverage);
        liquidationPrice = kind === 'short'
            ? entry * (1 + move) : entry * (1 - move);
        if (liquidationPrice <= 0) liquidationPrice = 0;
    }
    const parsed = parseTradeTargets(options.targets);
    if (!parsed.length && Number.isFinite(target) && target > 0) {
        parsed.push({ price: target, weight: null });
    }
    const explicitWeights = parsed.every((row) => row.weight !== null);
    const weights = parsed.map((row, index) => {
        if (row.weight !== null) return row.weight;
        if (Array.isArray(options.takeProfitWeights)
                && finite(options.takeProfitWeights[index], 0) > 0) {
            return finite(options.takeProfitWeights[index], 1);
        }
        return explicitWeights ? row.weight! : 1;
    });
    const sumWeights = weights.reduce((sum, w) => sum + w, 0) || 1;
    const targets: TradePlanTarget[] = parsed.map((row, index) => {
        const weight = (weights[index] || 0) / sumWeights;
        const targetQty = qty === null ? null : qty * weight;
        const reward = (row.price - entry) * dir;
        const profit = targetQty === null ? null
            : reward * targetQty * pointValue * lot;
        const fee = targetQty === null || entry <= 0 ? null
            : (entry + row.price) * targetQty * pointValue * lot * fees;
        const slip = targetQty === null ? 0
            : Math.max(0, slipTicks * tickSize * targetQty
                * pointValue * lot);
        const net = profit === null || fee === null
            ? null : profit - fee - slip * 2;
        return {
            price: row.price,
            weight,
            qty: targetQty,
            profit,
            fee,
            netProfit: net,
            rMultiple: base.risk > 0 ? reward / base.risk : null,
            pctFromEntry: entry > 0 ? reward / entry * 100 : null,
        };
    });
    const parts: string[] = [];
    if (base.rewardRisk !== null) {
        parts.push(ct(`盈亏比 ${base.rewardRisk.toFixed(2)}`));
    }
    if (totalCost !== null) parts.push(ct(`费用 ${totalCost.toFixed(2)}`));
    if (netProfit !== null && grossProfit !== null) {
        parts.push(ct(`净盈 ${netProfit.toFixed(2)}`));
    }
    if (liquidationPrice !== null && leverage > 1) {
        parts.push(ct(`强平 ${liquidationPrice.toFixed(2)}`));
    }
    if (targets.length > 1) {
        parts.push(ct(`分批 ${targets.length} 档`));
    }
    return {
        ...base, side: kind,
        rewardRiskAfterCosts: riskAfter,
        feeEntry, feeExit,
        slippageCost: roundTripSlip,
        feeRate: fees, slippageTicks: slipTicks, tickSize, leverage,
        liquidationPrice, targets,
        summary: parts.join(' · '),
    };
}

/** 生成挂单 / 减仓计划（供 alerts sync_position 使用）✓ */
export function buildTradePlanOrderPayload(
    symbol: string, kind: 'long' | 'short', styles: TradePlanOptions,
    prices: [number, number, number], decimals = 2,
): {
    symbol: string;
    side: 'long' | 'short';
    entry: number;
    stop: number;
    targets: Array<{ price: number; weight: number; qty: number | null;
        rMultiple: number | null }>;
    quantity: number | null;
    feeRate: number;
    slippageTicks: number;
    leverage: number;
    liquidationPrice: number | null;
    summary: string;
} {
    const metrics = tradePlanMetrics(kind, prices[0], prices[1], prices[2],
        styles);
    return {
        symbol: String(symbol || ''),
        side: kind,
        entry: Number(prices[0]),
        stop: Number(prices[2]),
        targets: metrics.targets.map((row) => ({
            price: Number(row.price.toFixed(decimals)),
            weight: row.weight,
            qty: row.qty,
            rMultiple: row.rMultiple,
        })),
        quantity: metrics.quantity,
        feeRate: metrics.feeRate,
        slippageTicks: metrics.slippageTicks,
        leverage: metrics.leverage,
        liquidationPrice: metrics.liquidationPrice,
        summary: metrics.summary,
    };
}
