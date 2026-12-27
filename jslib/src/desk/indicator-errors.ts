/** A6：指标失败信息整理（纯函数，可单测）✓ */

export interface IndicatorErrorRow {
    key: string;
    label: string;
    message: string;
    params: Record<string, unknown>;
}

export function normalizeIndicatorErrors(raw: unknown): Record<string, string> {
    const out: Record<string, string> = {};
    if (!raw || typeof raw !== 'object') return out;
    for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
        const text = String(key || '').trim();
        if (!text || value === null || value === undefined) continue;
        const message = String(value).trim();
        if (!message) continue;
        out[text] = message;
    }
    return out;
}

export function normalizeIndicatorErrorParams(
    raw: unknown, errors: Record<string, string>,
): Record<string, Record<string, unknown>> {
    const out: Record<string, Record<string, unknown>> = {};
    const source = raw && typeof raw === 'object'
        ? raw as Record<string, unknown> : {};
    for (const key of Object.keys(errors)) {
        const value = source[key];
        out[key] = value && typeof value === 'object'
            ? { ...(value as Record<string, unknown>) } : {};
    }
    return out;
}

export function indicatorErrorRows(
    errors: Record<string, string> | null | undefined,
    params?: Record<string, Record<string, unknown>> | null,
): IndicatorErrorRow[] {
    const clean = normalizeIndicatorErrors(errors);
    return Object.keys(clean).sort().map((key) => {
        const short = key.split(':')[0] || key;
        return {
            key,
            label: short,
            message: clean[key],
            params: { ...((params && params[key]) || {}) },
        };
    });
}

export function indicatorErrorSignature(
    errors: Record<string, string> | null | undefined,
    params?: Record<string, Record<string, unknown>> | null,
): string {
    return indicatorErrorRows(errors, params).map((row) =>
        `${row.key}=${row.message}=${JSON.stringify(row.params)}`).join('|');
}
