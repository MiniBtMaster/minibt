import { buildVolumeProfile } from '../volume-profile/volume-profile';

/**
 * 画线联动预警：支持工具清单 + 画线价格计算 + 动态穿越判断 ✓
 *
 * 与 Talyx `ALERT_TOOLS` 对齐；纯函数，前后端 / 本地预警共用同一套几何语义。
 */
export const DRAWING_ALERT_TYPES = [
    'TrendLine', 'TrendRay', 'ExtendedLine', 'HorizontalLine',
    'RayLine', 'ParallelChannel', 'PriceChannel', 'VolumeProfile',
] as const;

const ALERT_TYPE_SET = new Set<string>(DRAWING_ALERT_TYPES as unknown as string[]);

export const DRAWING_ALERT_LABELS: Record<string, string> = {
    TrendLine: '趋势线',
    TrendRay: '射线',
    ExtendedLine: '延长线',
    HorizontalLine: '水平线',
    RayLine: '水平射线',
    ParallelChannel: '平行通道',
    PriceChannel: '价格通道',
    VolumeProfile: '成交量分布',
};

export const VOLUME_PROFILE_ALERT_LEVELS = ['poc', 'vah', 'val'] as const;
export const VOLUME_PROFILE_LEVEL_LABELS: Record<string, string> = {
    poc: 'POC', vah: 'VAH', val: 'VAL',
};

export function isDrawingAlertType(type: unknown): boolean {
    return ALERT_TYPE_SET.has(String(type || ''));
}

export function drawingAlertLabel(type: unknown): string {
    const key = String(type || '');
    return DRAWING_ALERT_LABELS[key] || key || '画线';
}

export interface AlertPointLike {
    time?: unknown;
    logical?: unknown;
    price?: unknown;
}

function finite(value: unknown): number | null {
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
}

/** 画线在指定时间 / bar 序号处的价格（无法计算 / 不在有效区间 → null）✓ */
export function drawingLinePriceAt(
    drawing: { type?: unknown; points?: AlertPointLike[] } | null | undefined,
    nowTime: number | null = null,
    nowLogical: number | null = null,
): number | null {
    if (!drawing) return null;
    const type = String(drawing.type || '');
    if (!isDrawingAlertType(type)) return null;
    if (type === 'VolumeProfile') return null;
    const points = Array.isArray(drawing.points)
        ? drawing.points.filter((point) => point && typeof point === 'object')
        : [];
    if (!points.length) return null;
    const p1 = points[0];
    const price1 = finite(p1.price);
    if (price1 === null) return null;
    if (type === 'HorizontalLine' || type === 'RayLine') return price1;

    const p2 = points[1];
    if (!p2) return null;
    const price2 = finite(p2.price);
    if (price2 === null) return null;
    const isRay = type === 'TrendRay';
    const segment = type === 'TrendLine' || type === 'ParallelChannel'
        || type === 'PriceChannel';
    const eps = 1e-6;

    const t1 = finite(p1.time);
    const t2 = finite(p2.time);
    const now = finite(nowTime);
    if (t1 !== null && t2 !== null && now !== null && Math.abs(t2 - t1) > eps) {
        if (segment) {
            if (now < Math.min(t1, t2) - eps || now > Math.max(t1, t2) + eps) {
                return null;
            }
        }
        if (isRay) {
            const dir = t2 - t1;
            if ((now - t1) * dir < -eps) return null;
        }
        const ratio = (now - t1) / (t2 - t1);
        return price1 + (price2 - price1) * ratio;
    }

    const l1 = finite(p1.logical);
    const l2 = finite(p2.logical);
    const logical = finite(nowLogical);
    if (l1 !== null && l2 !== null && logical !== null
            && Math.abs(l2 - l1) > eps) {
        if (segment) {
            if (logical < Math.min(l1, l2) - eps
                    || logical > Math.max(l1, l2) + eps) return null;
        }
        if (isRay) {
            const dir = l2 - l1;
            if ((logical - l1) * dir < -eps) return null;
        }
        const ratio = (logical - l1) / (l2 - l1);
        return price1 + (price2 - price1) * ratio;
    }
    return null;
}

/** 动态目标穿越判断：目标价（画线）本身也会随时间移动 ✓ */
export function dynamicCrossed(
    cross: string,
    prevLast: number | null | undefined,
    prevTarget: number | null | undefined,
    last: number,
    target: number,
): boolean {
    if (!Number.isFinite(last) || !Number.isFinite(target)) return false;
    const p = Number(prevLast);
    const t = Number(prevTarget);
    const tol = Math.max(1e-9, Math.abs(target) * 0.0005);
    const hasPrev = prevLast !== null && prevLast !== undefined
        && Number.isFinite(p) && prevTarget !== null && prevTarget !== undefined
        && Number.isFinite(t);
    if (!hasPrev) return Math.abs(last - target) <= tol;
    const before = p - t;
    const after = last - target;
    if (cross === '上穿') return before < 0 && after >= 0;
    if (cross === '下穿') return before > 0 && after <= 0;
    return before * after <= 0 || Math.abs(after) <= tol;
}

/** 画线保存 / 清空后：重置关联预警穿越基准，删除画线时暂停关联预警 ✓ */
export function updateDrawingAlertsAfterSave(
    alerts: Array<Record<string, any>>,
    key: string,
    items: unknown[],
): boolean {
    const ids = new Set((Array.isArray(items) ? items : [])
        .map((item: any) => String(item?.id || ''))
        .filter(Boolean));
    let changed = false;
    for (const alert of alerts || []) {
        if (!alert || String(alert.kind || '') !== 'drawing') continue;
        if (String(alert.drawing_key || '') !== String(key || '')) continue;
        const did = String(alert.drawing_id || '');
        if (did && ids.has(did)) {
            if (alert.drawing_missing) {
                alert.drawing_missing = false;
                changed = true;
            }
            if (alert.prev !== undefined || alert._prev_target !== undefined) {
                alert.prev = undefined;
                alert._prev_target = undefined;
                changed = true;
            }
        } else if (!alert.paused || !alert.drawing_missing) {
            alert.paused = true;
            alert.drawing_missing = true;
            changed = true;
        }
    }
    return changed;
}


/** 成交量分布画线的 POC / VAH / VAL 价格（使用当前区间 K 线 ✓） */
export function volumeProfileAlertPrice(
    drawing: { type?: unknown; points?: AlertPointLike[];
        options?: Record<string, any> } | null | undefined,
    bars: Array<Record<string, any>>,
    level = 'poc',
): number | null {
    if (!drawing || String(drawing.type || '') !== 'VolumeProfile') return null;
    const points = Array.isArray(drawing.points) ? drawing.points : [];
    if (points.length < 2 || !Array.isArray(bars) || !bars.length) return null;
    const num = (value: unknown): number => {
        const n = Number(value);
        return Number.isFinite(n) ? n : 0;
    };
    const timeOf = (point: AlertPointLike): number | null => {
        const direct = finite(point?.time);
        if (direct !== null) return direct;
        const logical = finite(point?.logical);
        if (logical === null) return null;
        return finite(bars[Math.round(logical)]?.time);
    };
    const from = timeOf(points[0]);
    const to = timeOf(points[1]);
    if (from === null || to === null) return null;
    const profileBars = bars
        .filter((bar) => bar && Number.isFinite(Number(bar.time)))
        .map((bar) => ({
            time: Number(bar.time),
            open: num(bar.open),
            high: num(bar.high),
            low: num(bar.low),
            close: num(bar.close),
            volume: Math.max(0, num(bar.volume)),
        }));
    const options = drawing.options || {};
    const result = buildVolumeProfile(profileBars, from, to,
        Number(options.bins) || 24, Number(options.valueAreaPercent) || 70);
    if (!result) return null;
    const key = String(level || 'poc').toLowerCase();
    if (key === 'vah') return result.valueAreaHigh;
    if (key === 'val') return result.valueAreaLow;
    return result.pocPrice;
}
