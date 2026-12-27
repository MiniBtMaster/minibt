/** P8 每画线周期可见性：按时间单位区间过滤显示 ✓ */
export type VisibilityUnit = 'seconds' | 'minutes' | 'hours'
    | 'days' | 'weeks' | 'months';

export interface VisibilityBand {
    enabled: boolean;
    from: number;
    to: number;
}

export type DrawingVisibility = Partial<Record<VisibilityUnit, VisibilityBand>>;

export const VISIBILITY_UNITS: Array<{
    unit: VisibilityUnit; label: string; max: number;
}> = [
    { unit: 'seconds', label: '秒', max: 3600 },
    { unit: 'minutes', label: '分钟', max: 1440 },
    { unit: 'hours', label: '小时', max: 8760 },
    { unit: 'days', label: '天', max: 3650 },
    { unit: 'weeks', label: '周', max: 520 },
    { unit: 'months', label: '月', max: 120 },
];

const UNIT_MAX: Record<VisibilityUnit, number> = {
    seconds: 3600, minutes: 1440, hours: 8760,
    days: 3650, weeks: 520, months: 120,
};

const UNIT_ALIASES: Record<string, VisibilityUnit> = {
    s: 'seconds', sec: 'seconds', second: 'seconds', seconds: 'seconds',
    m: 'minutes', min: 'minutes', minute: 'minutes', minutes: 'minutes',
    h: 'hours', hour: 'hours', hours: 'hours',
    d: 'days', day: 'days', days: 'days',
    w: 'weeks', week: 'weeks', weeks: 'weeks',
    mo: 'months', month: 'months', months: 'months',
    y: 'months', year: 'months', years: 'months',
};

export function cycleToVisibilityUnit(cycleSeconds: number): {
    unit: VisibilityUnit; value: number;
} {
    const sec = Number(cycleSeconds);
    if (!Number.isFinite(sec) || sec <= 0) {
        return { unit: 'minutes', value: 1 };
    }
    if (sec < 60) return { unit: 'seconds', value: sec };
    if (sec < 3600) return { unit: 'minutes', value: sec / 60 };
    if (sec < 86400) return { unit: 'hours', value: sec / 3600 };
    if (sec < 7 * 86400) return { unit: 'days', value: sec / 86400 };
    if (sec < 30 * 86400) {
        const weeks = sec / (7 * 86400);
        if (Math.abs(weeks - Math.round(weeks)) < 1e-6) {
            return { unit: 'weeks', value: Math.round(weeks) };
        }
        return { unit: 'days', value: sec / 86400 };
    }
    if (sec >= 365 * 86400) {
        const years = sec / (365 * 86400);
        if (Math.abs(years - Math.round(years)) < 1e-6) {
            return { unit: 'months', value: Math.round(years) * 12 };
        }
    }
    return { unit: 'months', value: sec / (30 * 86400) };
}

export function isDrawingVisibleOnCycle(
    visibility: DrawingVisibility | null | undefined,
    cycleSeconds: number,
): boolean {
    if (!visibility || typeof visibility !== 'object') return true;
    if (!Object.keys(visibility).length) return true;
    const { unit, value } = cycleToVisibilityUnit(cycleSeconds);
    const band = visibility[unit];
    if (!band) return true;
    if (band.enabled === false) return false;
    const from = Number.isFinite(Number(band.from)) ? Number(band.from) : 1;
    const to = Number.isFinite(Number(band.to)) && Number(band.to) > 0
        ? Number(band.to) : Infinity;
    return value >= from - 1e-9 && value <= to + 1e-9;
}

export function parseVisibility(text: unknown): DrawingVisibility {
    const raw = String(text ?? '').trim();
    if (!raw) return {};
    const out: DrawingVisibility = {};
    for (const part of raw.split(/[;\n]+/)) {
        const item = part.trim();
        if (!item) continue;
        const colon = item.indexOf(':');
        const key = (colon >= 0 ? item.slice(0, colon) : item).trim();
        const body = (colon >= 0 ? item.slice(colon + 1) : '').trim();
        const alias = key.toLowerCase();
        const unitAlias = UNIT_ALIASES[alias] || UNIT_ALIASES[
            alias.endsWith('s') ? alias.slice(0, -1) : alias];
        if (!unitAlias) continue;
        const scale = (alias === 'y' || alias === 'year' || alias === 'years')
            ? 12 : 1;
        const lower = body.toLowerCase();
        const max = UNIT_MAX[unitAlias];
        if (!body || ['off', 'false', '0', 'no', 'hide', '隐藏', '关']
                .includes(lower)) {
            out[unitAlias] = { enabled: false, from: 1, to: max };
            continue;
        }
        if (['on', 'true', '1', 'yes', 'show', '显示', '开']
                .includes(lower)) {
            out[unitAlias] = { enabled: true, from: 1, to: max };
            continue;
        }
        const range = body.match(/^\s*(\d+(?:\.\d+)?)\s*[-~]\s*(\d+(?:\.\d+)?)\s*$/);
        if (range) {
            let from = Number(range[1]) * scale;
            let to = Number(range[2]) * scale;
            if (!Number.isFinite(from) || !Number.isFinite(to)) continue;
            if (from > to) [from, to] = [to, from];
            out[unitAlias] = {
                enabled: true,
                from: Math.max(0.001, from),
                to: Math.max(from, to),
            };
            continue;
        }
        const single = Number(body);
        if (Number.isFinite(single)) {
            const value = single * scale;
            out[unitAlias] = {
                enabled: true,
                from: Math.max(0.001, value),
                to: Math.max(0.001, value),
            };
        }
    }
    return out;
}

export function serializeVisibility(
    visibility: DrawingVisibility | null | undefined,
): string {
    if (!visibility || typeof visibility !== 'object') return '';
    const order: VisibilityUnit[] = ['seconds', 'minutes', 'hours',
        'days', 'weeks', 'months'];
    const parts: string[] = [];
    for (const unit of order) {
        const band = visibility[unit];
        if (!band) continue;
        if (band.enabled === false) {
            parts.push(`${unit}:off`);
            continue;
        }
        const from = Number(band.from);
        const to = Number(band.to);
        const max = UNIT_MAX[unit];
        if ((!Number.isFinite(from) || from <= 1)
                && (!Number.isFinite(to) || to >= max)) {
            parts.push(`${unit}:on`);
        } else {
            parts.push(`${unit}:${Number.isFinite(from) ? from : 1}`
                + `-${Number.isFinite(to) ? to : max}`);
        }
    }
    return parts.join('; ');
}
