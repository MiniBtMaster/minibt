/** O5/B6 形态比例读数（谐波 / 头肩 / 艾略特）：纯函数便于测试 ✓ */
import { ct, ctf } from '../desk/chart-text-i18n';

export interface PatternPoint {
    price: number;
}

export interface PatternRatio {
    key: string;
    label: string;
    value: number | null;
    text: string;
    idealRange?: [number, number];
    ok?: boolean;
}

export interface PatternMetrics {
    type: string;
    ratios: PatternRatio[];
    summary: string;
    prz: { min: number; max: number } | null;
    przStatus?: 'in' | 'above' | 'below' | null;
    invalidCount?: number;
    riskReward?: number | null;
    entry: number | null;
    target: number | null;
    stop: number | null;
    targetText: string;
}

export const PATTERN_METRIC_TYPES = new Set([
    'XABCDPattern', 'ABCDPattern', 'CypherPattern', 'HeadShoulders',
    'ElliottImpulse', 'ElliottCorrection', 'ElliottTriangle',
    'GartleyPattern', 'BatPattern', 'ButterflyPattern', 'CrabPattern',
    'SharkPattern', 'WolfeWave', 'ThreeDrive', 'FiveZeroPattern',
    'SharkVariantPattern', 'NenStarPattern',
]);

export function isPatternMetricsType(type: string): boolean {
    return PATTERN_METRIC_TYPES.has(String(type || ''));
}

interface HarmonicSpec {
    ab: [number, number];
    bc: [number, number];
    cd: [number, number];
    ad: [number, number];
    prz: number;
}

const HARMONICS: Record<string, HarmonicSpec> = {
    GartleyPattern: {
        ab: [0.618, 0.618], bc: [0.382, 0.886],
        cd: [1.13, 1.618], ad: [0.786, 0.786], prz: 0.786,
    },
    BatPattern: {
        ab: [0.382, 0.5], bc: [0.382, 0.886],
        cd: [1.618, 2.618], ad: [0.886, 0.886], prz: 0.886,
    },
    ButterflyPattern: {
        ab: [0.786, 0.786], bc: [0.382, 0.886],
        cd: [1.618, 2.24], ad: [1.27, 1.618], prz: 1.27,
    },
    CrabPattern: {
        ab: [0.382, 0.618], bc: [0.382, 0.886],
        cd: [2.24, 3.618], ad: [1.618, 1.618], prz: 1.618,
    },
    SharkPattern: {
        ab: [1.13, 1.618], bc: [0.382, 0.886],
        cd: [1.13, 1.618], ad: [0.886, 1.13], prz: 0.886,
    },
    FiveZeroPattern: {
        ab: [1.13, 1.618], bc: [0.382, 0.886],
        cd: [1.13, 1.618], ad: [0.5, 0.618], prz: 0.5,
    },
    SharkVariantPattern: {
        ab: [1.13, 1.618], bc: [0.382, 0.886],
        cd: [1.13, 1.618], ad: [0.886, 1.13], prz: 0.886,
    },
    NenStarPattern: {
        ab: [0.382, 0.618], bc: [0.382, 0.886],
        cd: [1.13, 1.618], ad: [0.786, 1.0], prz: 0.786,
    },
};

function ratioOf(a: number, b: number): number | null {
    if (!Number.isFinite(a) || !Number.isFinite(b) || Math.abs(b) < 1e-12) {
        return null;
    }
    return Math.abs(a / b);
}

function ratio(key: string, label: string, a: number, b: number,
               pct = false, idealRange?: [number, number]): PatternRatio {
    const value = ratioOf(a, b);
    const text = value === null ? '--'
        : (pct ? `${(value * 100).toFixed(1)}%` : value.toFixed(3));
    const out: PatternRatio = { key, label, value,
        text: `${label} ${text}` };
    if (idealRange) {
        out.idealRange = idealRange;
        out.ok = value !== null && value >= Math.min(...idealRange) - 1e-6
            && value <= Math.max(...idealRange) + 1e-6;
    }
    return out;
}

function diff(list: number[], i: number, j: number): number {
    return Number(list[i] ?? NaN) - Number(list[j] ?? NaN);
}

function validPrices(points: PatternPoint[]): number[] {
    return (points || []).map((point) => Number(point?.price))
        .filter((value) => Number.isFinite(value));
}

function formatPrice(value: number | null): string {
    if (value === null || !Number.isFinite(value)) return '--';
    const abs = Math.abs(value);
    if (abs >= 1000) return value.toFixed(2);
    if (abs >= 1) return value.toFixed(abs >= 100 ? 2 : 3);
    return value.toPrecision(4).replace(/\.?0+$/, '');
}

function genericTargetStop(prices: number[]): {
    entry: number | null; target: number | null; stop: number | null;
} {
    if (prices.length < 2) {
        return { entry: null, target: null, stop: null };
    }
    const prev = prices[prices.length - 2];
    const last = prices[prices.length - 1];
    if (!Number.isFinite(prev) || !Number.isFinite(last)) {
        return { entry: null, target: null, stop: null };
    }
    const delta = last - prev;
    return {
        entry: last,
        target: last - delta * 0.618,
        stop: last + delta * 0.382,
    };
}

function summarize(ratios: PatternRatio[]): string {
    return ratios.filter((item) => item.value !== null)
        .map((item) => item.text).join(' · ');
}

export function patternMetrics(
    type: string,
    points: PatternPoint[],
): PatternMetrics {
    const prices = validPrices(points);
    const result: PatternMetrics = {
        type: String(type || ''),
        ratios: [],
        summary: '',
        prz: null,
        przStatus: null,
        invalidCount: 0,
        riskReward: null,
        entry: null,
        target: null,
        stop: null,
        targetText: '',
    };
    if (prices.length < 2) return result;

    const harmonic = HARMONICS[type];
    if (harmonic) {
        if (prices.length >= 5) {
            const [x, a, b, c] = prices;
            result.ratios = [
                ratio('ab_xa', 'AB/XA', diff(prices, 2, 1),
                    diff(prices, 1, 0), false, harmonic.ab),
                ratio('bc_ab', 'BC/AB', diff(prices, 3, 2),
                    diff(prices, 2, 1), false, harmonic.bc),
                ratio('cd_bc', 'CD/BC', diff(prices, 4, 3),
                    diff(prices, 3, 2), false, harmonic.cd),
                ratio('ad_xa', 'AD/XA', diff(prices, 4, 1),
                    diff(prices, 1, 0), false, harmonic.ad),
            ];
            const expected = a + (x - a) * harmonic.prz;
            const half = Math.abs(x - a) * 0.06;
            result.prz = {
                min: Math.min(expected - half, expected + half),
                max: Math.max(expected - half, expected + half),
            };
            void b; void c;
        }
    } else if (type === 'XABCDPattern') {
        if (prices.length >= 5) {
            const [x, a, b, c] = prices;
            result.ratios = [
                ratio('ab_xa', 'AB/XA', diff(prices, 2, 1),
                    diff(prices, 1, 0), false, [0.382, 0.618]),
                ratio('bc_ab', 'BC/AB', diff(prices, 3, 2),
                    diff(prices, 2, 1), false, [0.382, 0.886]),
                ratio('cd_bc', 'CD/BC', diff(prices, 4, 3),
                    diff(prices, 3, 2), false, [1.13, 1.618]),
                ratio('ad_xa', 'AD/XA', diff(prices, 4, 1),
                    diff(prices, 1, 0), false, [0.786, 1.0]),
            ];
            const ab = b - a;
            const bc = c - b;
            const proj = [c - ab, c + bc * 1.272, c + bc * 1.618]
                .filter((value) => Number.isFinite(value));
            if (proj.length) {
                result.prz = {
                    min: Math.min(...proj), max: Math.max(...proj),
                };
            }
            void x;
        }
    } else if (type === 'CypherPattern') {
        if (prices.length >= 5) {
            const [x, a, b, c] = prices;
            result.ratios = [
                ratio('b_xa', 'B/XA', diff(prices, 2, 1),
                    diff(prices, 1, 0), false, [0.382, 0.618]),
                ratio('c_ab', 'C/AB', diff(prices, 3, 2),
                    diff(prices, 2, 1), false, [1.13, 1.414]),
                ratio('d_xa', 'D/XA', diff(prices, 4, 1),
                    diff(prices, 1, 0), false, [0.786, 0.786]),
            ];
            const expected = a + (x - a) * 0.786;
            const half = Math.abs(x - a) * 0.06;
            result.prz = {
                min: Math.min(expected - half, expected + half),
                max: Math.max(expected - half, expected + half),
            };
            void c;
        }
    } else if (type === 'ABCDPattern') {
        if (prices.length >= 4) {
            const [a, b] = prices;
            result.ratios = [
                ratio('bc_ab', 'BC/AB', diff(prices, 2, 1),
                    diff(prices, 1, 0), false, [0.382, 0.886]),
                ratio('cd_ab', 'CD/AB', diff(prices, 3, 2),
                    diff(prices, 1, 0), false, [0.9, 1.1]),
                ratio('cd_bc', 'CD/BC', diff(prices, 3, 2),
                    diff(prices, 2, 1), false, [1.13, 1.618]),
            ];
            const c = prices[2];
            const expected = c + (b - a);
            const half = Math.abs(b - a) * 0.05;
            result.prz = {
                min: Math.min(expected - half, expected + half),
                max: Math.max(expected - half, expected + half),
            };
        }
    } else if (type === 'HeadShoulders') {
        if (prices.length >= 7) {
            const [, ls, n1, head, n2, rs] = prices;
            const neck = (n1 + n2) / 2;
            result.ratios = [
                ratio('ls_head', ct('左肩/头'), ls - neck, head - neck,
                    false, [0.7, 1.0]),
                ratio('rs_head', ct('右肩/头'), rs - neck, head - neck,
                    false, [0.7, 1.0]),
                ratio('rs_ls', ct('右肩/左肩'), rs - neck, ls - neck,
                    false, [0.85, 1.15]),
                ratio('neck_slope', ct('颈线倾斜'),
                    ((n2 - n1) / Math.max(1e-9, Math.abs(neck))) * 100,
                    1, true),
            ];
            const headHeight = head - neck;
            result.entry = neck;
            result.target = neck - headHeight;
            result.stop = rs;
        }
    } else if (type === 'ElliottImpulse') {
        if (prices.length >= 6) {
            result.ratios = [
                ratio('w2_w1', 'W2/W1', diff(prices, 2, 1),
                    diff(prices, 1, 0), false, [0.382, 0.786]),
                ratio('w3_w1', 'W3/W1', diff(prices, 3, 2),
                    diff(prices, 1, 0), false, [1.0, 2.618]),
                ratio('w4_w3', 'W4/W3', diff(prices, 4, 3),
                    diff(prices, 3, 2), false, [0.236, 0.5]),
                ratio('w5_w3', 'W5/W3', diff(prices, 5, 4),
                    diff(prices, 3, 2), false, [0.382, 1.0]),
            ];
        }
    } else if (type === 'ElliottCorrection') {
        if (prices.length >= 4) {
            result.ratios = [
                ratio('b_a', 'B/A', diff(prices, 2, 1),
                    diff(prices, 1, 0), false, [0.382, 0.786]),
                ratio('c_b', 'C/B', diff(prices, 3, 2),
                    diff(prices, 2, 1), false, [0.618, 1.618]),
                ratio('c_a', 'C/A', diff(prices, 3, 1),
                    diff(prices, 1, 0)),
            ];
        }
    } else if (type === 'WolfeWave') {
        if (prices.length >= 5) {
            result.ratios = [
                ratio('w2_w1', 'Wave2/Wave1', diff(prices, 2, 1),
                    diff(prices, 1, 0)),
                ratio('w3_w2', 'Wave3/Wave2', diff(prices, 3, 2),
                    diff(prices, 2, 1)),
                ratio('w4_w3', 'Wave4/Wave3', diff(prices, 4, 3),
                    diff(prices, 3, 2)),
            ];
        }
    } else if (type === 'ThreeDrive') {
        if (prices.length >= 5) {
            result.ratios = [
                ratio('d2_d1', 'Drive2/Drive1', diff(prices, 2, 1),
                    diff(prices, 1, 0)),
                ratio('d3_d2', 'Drive3/Drive2', diff(prices, 4, 3),
                    diff(prices, 3, 2)),
            ];
        }
    } else if (type === 'ElliottTriangle') {
        if (prices.length >= 6) {
            result.ratios = [
                ratio('b_a', 'B/A', diff(prices, 2, 1),
                    diff(prices, 1, 0)),
                ratio('c_b', 'C/B', diff(prices, 3, 2),
                    diff(prices, 2, 1)),
                ratio('d_c', 'D/C', diff(prices, 4, 3),
                    diff(prices, 3, 2)),
                ratio('e_d', 'E/D', diff(prices, 5, 4),
                    diff(prices, 4, 3)),
                ratio('e_a', 'E/A', diff(prices, 5, 1),
                    diff(prices, 1, 0), false, [0.618, 1.0]),
            ];
        }
    }

    result.summary = summarize(result.ratios);
    result.invalidCount = result.ratios.filter((item) =>
        item.ok === false).length;
    if (result.invalidCount > 0) result.summary += ct(' · ⚠ 有偏离比例');
    if (type !== 'HeadShoulders') {
        const ts = genericTargetStop(prices);
        result.entry = ts.entry;
        result.target = ts.target;
        result.stop = ts.stop;
    }
    if (result.prz && prices.length) {
        const lastPrice = prices[prices.length - 1];
        if (lastPrice < result.prz.min) result.przStatus = 'below';
        else if (lastPrice > result.prz.max) result.przStatus = 'above';
        else result.przStatus = 'in';
    }
    if (result.entry !== null && result.target !== null
            && result.stop !== null) {
        const risk = Math.abs(result.entry - result.stop);
        const reward = Math.abs(result.target - result.entry);
        if (risk > 1e-9) {
            result.riskReward = Math.round(reward / risk * 100) / 100;
        }
    }
    const parts: string[] = [];
    if (result.entry !== null) parts.push(ct(`入场 ${formatPrice(result.entry)}`));
    if (result.target !== null) {
        parts.push(ct(`目标 ${formatPrice(result.target)}`));
    }
    if (result.stop !== null) parts.push(ct(`止损 ${formatPrice(result.stop)}`));
    if (result.riskReward !== null && result.riskReward !== undefined) {
        parts.push(ct(`盈亏比 ${result.riskReward.toFixed(2)}`));
    }
    if (result.przStatus) {
        parts.push(ct(result.przStatus === 'in' ? 'D 在 PRZ'
            : (result.przStatus === 'above' ? 'D 高于 PRZ' : 'D 低于 PRZ')));
    }
    result.targetText = parts.join(' · ');
    return result;
}

export function formatPatternPrice(value: number | null): string {
    return formatPrice(value);
}

/** Item 11：谐波/形态校验报告（比例是否在理想区间 + PRZ 状态 + 目标止损）✓ */
export function patternValidationReport(
    type: string, points: PatternPoint[],
): string[] {
    const m = patternMetrics(type, points);
    const lines = [ct(`## ${type} 校验报告`)];
    for (const item of m.ratios) {
        const range = item.idealRange
            ? ct(`（理想 ${item.idealRange[0]}–${item.idealRange[1]}）`) : '';
        const status = item.ok === undefined ? ''
            : (item.ok ? ' ✓' : ' ⚠');
        lines.push(`- ${item.label} = ${item.text.split(' ')[1] || '--'}`
            + `${range}${status}`);
    }
    if (m.prz) {
        lines.push(ctf('- PRZ 区间：{v1}–{v2}', {
            v1: formatPatternPrice(m.prz.min),
            v2: formatPatternPrice(m.prz.max),
        }) + (m.przStatus ? ct(`（D 点状态：${m.przStatus}）`) : ''));
    }
    if (m.riskReward !== null && m.riskReward !== undefined) {
        lines.push(ct(`- 盈亏比：${m.riskReward.toFixed(2)}`));
    }
    lines.push(ctf('- 有效比例：{v1}/{v2}', {
        v1: m.ratios.length - (m.invalidCount || 0),
        v2: m.ratios.length,
    }));
    return lines;
}

/** Item 11：自动识别最近摆动高低点（供形态候选吸附）✓ */
export function findSwingPivots(
    bars: Array<{ time: number; high: number; low: number }>,
    lookback = 2,
): Array<{ index: number; time: number; price: number;
    kind: 'high' | 'low' }> {
    const out: Array<{ index: number; time: number; price: number;
        kind: 'high' | 'low' }> = [];
    const n = bars.length;
    const k = Math.max(1, Math.floor(Number(lookback) || 1));
    for (let i = k; i < n - k; i += 1) {
        let isHigh = true, isLow = true;
        for (let j = i - k; j <= i + k; j += 1) {
            if (j === i) continue;
            if (bars[j].high >= bars[i].high) isHigh = false;
            if (bars[j].low <= bars[i].low) isLow = false;
        }
        if (isHigh) out.push({ index: i, time: bars[i].time,
            price: bars[i].high, kind: 'high' });
        if (isLow) out.push({ index: i, time: bars[i].time,
            price: bars[i].low, kind: 'low' });
    }
    return out;
}

if (typeof window !== 'undefined') {
    (window as any).__patternValidation = patternValidationReport;
}
