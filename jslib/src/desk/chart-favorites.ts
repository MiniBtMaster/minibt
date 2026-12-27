/** 周期 / 图表类型工具栏收藏（默认值 + localStorage 持久化 + 跨页同步）✓ */
import { CHART_KINDS } from './chart-types';

export const FAVORITE_CYCLES_KEY = 'minibt.desk.chart.favoriteCycles';
export const FAVORITE_CHART_TYPES_KEY = 'minibt.desk.chart.favoriteChartTypes';
export const DEFAULT_FAVORITE_CYCLES: number[] = [60, 180, 300, 900, 1800, 3600];
export const DEFAULT_FAVORITE_CHART_TYPES: string[] = ['bar', 'candle', 'area'];

const FAVORITES_EVENT = 'minibt-chart-favorites-change';

function readArray(key: string): unknown[] | null {
    try {
        const raw = window.localStorage.getItem(key);
        if (raw === null) return null;
        const parsed = JSON.parse(raw);
        return Array.isArray(parsed) ? parsed : null;
    } catch {
        return null;
    }
}

function writeArray(key: string, value: unknown[]): void {
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    } catch { /* ignore */ }
    try {
        window.dispatchEvent(new CustomEvent(FAVORITES_EVENT));
    } catch { /* ignore */ }
}

export function favoriteCycles(): number[] {
    const raw = readArray(FAVORITE_CYCLES_KEY);
    if (raw === null) return [...DEFAULT_FAVORITE_CYCLES];
    const out = raw.map((value) => Number(value))
        .filter((value) => Number.isFinite(value) && value > 0)
        .map((value) => Math.round(value));
    return [...new Set(out)].sort((a, b) => a - b);
}

export function toggleFavoriteCycle(cycle: number): boolean {
    const value = Math.max(1, Math.round(Number(cycle) || 0));
    if (!(value > 0)) return false;
    const list = favoriteCycles();
    const on = !list.includes(value);
    const next = on ? [...list, value].sort((a, b) => a - b)
        : list.filter((item) => item !== value);
    writeArray(FAVORITE_CYCLES_KEY, next);
    return on;
}

export function favoriteChartTypes(): string[] {
    const raw = readArray(FAVORITE_CHART_TYPES_KEY);
    if (raw === null) return [...DEFAULT_FAVORITE_CHART_TYPES];
    const set = new Set(raw.map((value) => String(value)));
    return CHART_KINDS.map((item) => item.key).filter((key) => set.has(key));
}

export function toggleFavoriteChartType(kind: string): boolean {
    const key = String(kind || '');
    if (!CHART_KINDS.some((item) => item.key === key)) return false;
    const list = favoriteChartTypes();
    const on = !list.includes(key);
    const set = new Set(list);
    if (on) set.add(key); else set.delete(key);
    const next = CHART_KINDS.map((item) => item.key).filter((item) => set.has(item));
    writeArray(FAVORITE_CHART_TYPES_KEY, next);
    return on;
}

/** 同页自定义事件 + 其它窗口 `storage` 事件 → 自动刷新工具栏收藏 ✓ */
export function onFavoritesChange(handler: () => void): () => void {
    if (typeof window === 'undefined') return () => undefined;
    const custom = (): void => handler();
    const storage = (event: StorageEvent): void => {
        if (!event?.key || event.key === FAVORITE_CYCLES_KEY
                || event.key === FAVORITE_CHART_TYPES_KEY) {
            handler();
        }
    };
    window.addEventListener(FAVORITES_EVENT, custom);
    window.addEventListener('storage', storage);
    return () => {
        window.removeEventListener(FAVORITES_EVENT, custom);
        window.removeEventListener('storage', storage);
    };
}
