/** A3 图表导航：日期/区间解析 + 最近 K 线定位 + 视窗区间计算（纯函数，可单测）✓ */

export interface NavBar {
    time?: number | string;
}

function normalizeSeconds(value: number): number | null {
    if (!Number.isFinite(value)) return null;
    let number = Math.abs(value);
    // 纳秒 / 微秒 / 毫秒 / 秒 → 秒（按数量级判断 ✓）
    if (number >= 1e17) number /= 1e9;
    else if (number >= 1e14) number /= 1e6;
    else if (number >= 1e11) number /= 1e3;
    if (!Number.isFinite(number) || number <= 0) return null;
    return Math.floor(number);
}

/** 解析用户输入的日期 / 时间 → unix 秒；无法识别返回 null ✓ */
export function parseNavTime(raw: unknown): number | null {
    if (raw === null || raw === undefined) return null;
    if (raw instanceof Date) {
        const seconds = raw.getTime() / 1000;
        return Number.isFinite(seconds) ? Math.floor(seconds) : null;
    }
    if (typeof raw === 'number') return normalizeSeconds(raw);
    const text = String(raw).trim();
    if (!text) return null;

    // 纯数字：YYYYMMDD / YYYYMMDDHHMM / YYYYMMDDHHMMSS / unix 秒/毫秒
    if (/^\d+$/.test(text)) {
        const digits = text;
        if (digits.length === 8) {
            const year = Number(digits.slice(0, 4));
            const month = Number(digits.slice(4, 6));
            const day = Number(digits.slice(6, 8));
            const date = new Date(year, month - 1, day, 0, 0, 0);
            return validDate(date) ? Math.floor(date.getTime() / 1000) : null;
        }
        if (digits.length === 12 || digits.length === 14) {
            const year = Number(digits.slice(0, 4));
            const month = Number(digits.slice(4, 6));
            const day = Number(digits.slice(6, 8));
            const hour = Number(digits.slice(8, 10));
            const minute = Number(digits.slice(10, 12));
            const second = digits.length === 14
                ? Number(digits.slice(12, 14)) : 0;
            const date = new Date(year, month - 1, day, hour, minute, second);
            return validDate(date) ? Math.floor(date.getTime() / 1000) : null;
        }
        return normalizeSeconds(Number(digits));
    }

    // 常见日期时间：2026-01-02 / 2026/1/2 09:30 / 2026.01.02 09:30:15
    const match = text.match(
        /^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[ T](\d{1,2})(?::(\d{1,2}))?(?::(\d{1,2}))?)?$/);
    if (!match) return null;
    const year = Number(match[1]);
    const month = Number(match[2]);
    const day = Number(match[3]);
    const hour = Number(match[4] || 0);
    const minute = Number(match[5] || 0);
    const second = Number(match[6] || 0);
    const date = new Date(year, month - 1, day, hour, minute, second);
    return validDate(date) ? Math.floor(date.getTime() / 1000) : null;
}

function validDate(date: Date): boolean {
    return Number.isFinite(date.getTime());
}

/** 解析区间输入（`2026-01-01 ~ 2026-02-01`）；顺序会自动纠正 ✓ */
export function parseNavRange(raw: unknown): [number, number] | null {
    if (Array.isArray(raw) && raw.length >= 2) {
        const start = parseNavTime(raw[0]);
        const end = parseNavTime(raw[1]);
        if (start === null || end === null) return null;
        return start <= end ? [start, end] : [end, start];
    }
    const text = String(raw ?? '').trim();
    if (!text) return null;
    const single = parseNavTime(text);
    if (single !== null) return [single, single];
    const parts = text
        .split(/\s*(?:~|～|,|，|\bto\b|到|至|\.\.)\s*/i)
        .map((part) => part.trim())
        .filter(Boolean);
    if (parts.length < 2) return null;
    const start = parseNavTime(parts[0]);
    const end = parseNavTime(parts[parts.length - 1]);
    if (start === null || end === null) return null;
    return start <= end ? [start, end] : [end, start];
}

/** 二分找离目标时间最近的 K 线下标；空数组返回 -1 ✓ */
export function nearestBarIndex(bars: NavBar[], targetTime: number): number {
    const total = Array.isArray(bars) ? bars.length : 0;
    if (!total) return -1;
    const timeAt = (index: number): number => Number(bars[index]?.time);
    const first = timeAt(0);
    const last = timeAt(total - 1);
    if (!Number.isFinite(first) || !Number.isFinite(last)) return -1;
    if (targetTime <= first) return 0;
    if (targetTime >= last) return total - 1;
    let low = 0;
    let high = total - 1;
    while (low <= high) {
        const middle = (low + high) >> 1;
        const value = timeAt(middle);
        if (!Number.isFinite(value)) break;
        if (value === targetTime) return middle;
        if (value < targetTime) low = middle + 1;
        else high = middle - 1;
    }
    const right = Math.max(0, Math.min(total - 1, low));
    const left = Math.max(0, right - 1);
    return Math.abs(timeAt(left) - targetTime) <= Math.abs(timeAt(right) - targetTime)
        ? left : right;
}

/** 以目标下标为中心、保留 `width` 根 K 线的可视逻辑区间 ✓ */
export function visibleRangeForIndex(total: number, index: number,
                                     width: number): { from: number; to: number } {
    const count = Math.max(1, Math.floor(Number(total) || 0));
    const shown = Math.max(1, Math.min(Math.round(Number(width) || 1), count));
    const at = Math.max(0, Math.min(Math.floor(Number(index) || 0), count - 1));
    let from = at - Math.floor(shown / 2);
    from = Math.max(0, Math.min(from, Math.max(0, count - shown)));
    return { from, to: from + shown };
}

/** 局部时间格式（用于 prompt 默认值与提示）✓ */
export function formatNavTime(seconds: number): string {
    const value = Number(seconds);
    if (!Number.isFinite(value) || value <= 0) return '';
    const date = new Date(value * 1000);
    const pad = (number: number): string => String(number).padStart(2, '0');
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-`
        + `${pad(date.getDate())} ${pad(date.getHours())}:`
        + `${pad(date.getMinutes())}`;
}
