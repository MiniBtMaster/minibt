/** 当前自选集合（供图表页 / 侧栏共用；独立模块避免把整个侧栏打进 chart-core）✓ */
import {
    customGroups, favorites, groupSymbols, localFavorites, watchSourceOf,
} from './watch-store';

/** 当前自选 / 收藏 / 自建分组里所有合约（去重，最多 200）✓ */
export function collectWatchSymbols(): string[] {
    const out: string[] = [];
    const seen = new Set<string>();
    const push = (symbol: unknown): void => {
        const text = String(symbol || '').trim();
        if (!text || seen.has(text)) return;
        // 本地 CSV 名 / 通达信裸名不订阅在线行情 ✓
        if (watchSourceOf(text) !== 'online') return;
        seen.add(text);
        out.push(text);
    };
    for (const item of favorites()) push(item);
    for (const item of localFavorites()) push(item);
    for (const item of groupSymbols('all')) push(item);
    for (const group of customGroups()) {
        for (const item of group.symbols || []) push(item);
    }
    return out.slice(0, 200);
}
