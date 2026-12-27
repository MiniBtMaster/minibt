/**
 * 「自选 / 收藏 / 自选分组」的**共享存储**（首页 + 行情报价共用 ✓）
 *
 * 首页（P74）本来就把收藏 / 分组放在 `localStorage`：
 * ```
 * minibt.desk.home.favorites   ["SHFE.rb2601", …]      ★ 收藏
 * minibt.desk.home.groups      [{id,label,symbols}]    自建分组
 * ```
 * P80 起行情报价也要能收藏 / 加入自选 → 抽到这一份，两边读写同一份数据，
 * 变更时用 `CustomEvent` 广播（`minibt:watch`）让首页重画 ✓
 *
 * 内置分组：
 * | id | 标签 | 说明 |
 * |---|---|---|
 * | `all` | 自选 | 后端 `watchlist` + 本地加入的合约（`pins.all`）|
 * | `favorites` | 收藏 | ★ 收藏列表 |
 *
 * `pins`（`minibt.desk.home.pins`）记录「手动加入某个内置分组」的合约，
 */
export type WatchKind = 'recent' | 'favorites' | 'all' | 'filter' | 'custom';

export interface WatchGroup {
    id: string;
    label: string;
    kind: WatchKind;
    prefixes?: string[];
    symbols?: string[];
}

const FAVORITES_KEY = 'minibt.desk.home.favorites';
const GROUPS_KEY = 'minibt.desk.home.groups';
const PINS_KEY = 'minibt.desk.home.pins';
/** 本地图表专属的「本地收藏」分组 + 在线取数设置 ✓ */
const LOCAL_FAVORITES_KEY = 'minibt.desk.home.localFavorites';
const LOCAL_FAV_SETTINGS_KEY = 'minibt.desk.home.localFavSettings';
/** 变更广播（首页监听 → 重画自选 / 收藏 ✓） */
export const WATCH_EVENT = 'minibt:watch-change';

/**
 * 内置分组（首页侧栏 + 右键「加入自选」子菜单同一套 ✓）
 *
 * ★ 2026-11-21 用户要求：**彻底删除**「黑色系 / 有色金属 / 股指期货 /
 *   能源化工」这 4 个系统分类分组 → 只保留「自选」（`all`）✓
 */
export const BUILTIN_GROUPS: WatchGroup[] = [
    { id: 'all', label: '自选', kind: 'all' },
];

/**
 * 是否为可订阅在线行情的合约代码（`KQ.m@SHFE.rb` / `SHFE.rb2601` / `000001.SZ`）
 *
 * 本地 CSV 是裸文件名（`l2609_60` / `pp2609_60` / `test`），不进入在线
 * 报价订阅 / 迷你图请求；本地收藏里的在线合约代码仍会正常取数 ✓
 */
export function isOnlineContractCode(symbol: string): boolean {
    const text = String(symbol || '').trim();
    if (!text) return false;
    return /^KQ\./.test(text) || /^[A-Za-z]{2,8}\.[^\s]+$/.test(text);
}

/** 自选条目来源：在线行情 / 本地 CSV ✓ */
export type WatchSource = 'online' | 'local';

export interface WatchItem {
    symbol: string;
    source: WatchSource;
}

/** 统一来源判断（以后新增收藏 / 分组入口都用它 ✓） */
export function watchSourceOf(symbol: string): WatchSource {
    return isOnlineContractCode(symbol) ? 'online' : 'local';
}

export function watchItemOf(symbol: string): WatchItem {
    const text = String(symbol || '').trim();
    return { symbol: text, source: watchSourceOf(text) };
}

export function isLocalWatchSymbol(symbol: string): boolean {
    return watchSourceOf(symbol) === 'local';
}

function read<T>(key: string, fallback: T): T {
    try {
        const text = window.localStorage.getItem(key);
        if (!text) return fallback;
        const value = JSON.parse(text);
        return value ?? fallback;
    } catch {
        return fallback;
    }
}

function write(key: string, value: unknown): void {
    try {
        window.localStorage.setItem(key, JSON.stringify(value));
    } catch {
        /* 隐私模式 / 配额满 → 忽略 ✓ */
    }
}

/**
 * 落盘钩子：`app.ts` 注入 → 每次改动都把**整份**发给后端
 * （`~/.minibt/desk_user_prefs.json`，localStorage 在 Qt 里重启会丢 ✗）
 */
let persistHook: ((state: WatchState) => void) | null = null;

export interface LocalFavoriteSettings {
    /** 在线取数的 K 线周期（秒，默认 60）✓ */
    cycle: number;
    /** 在线取数的 K 线长度（根，默认 10000）✓ */
    length: number;
}

export const DEFAULT_LOCAL_FAV_SETTINGS: LocalFavoriteSettings = {
    cycle: 60,
    length: 10000,
};

export interface WatchState {
    favorites: string[];
    groups: Array<{ id: string; label: string; symbols: string[] }>;
    pins: Record<string, string[]>;
    /** 本地图表专属：本地收藏列表 / 在线取数设置 ✓ */
    localFavorites?: string[];
    localFav?: LocalFavoriteSettings;
}

export function setPersistHook(hook: ((state: WatchState) => void) | null): void {
    persistHook = hook;
    // ★ chart-core 里也有一份 watch-store（页面包从 DeskChartCommon 引入）→
    //   通过 window 共享同一个落盘钩子，保证从图表页收藏也能发给后端 ✓
    try {
        if (hook) {
            (window as unknown as {
                __deskWatchPersist?: (state: WatchState) => void;
            }).__deskWatchPersist = hook;
        }
    } catch { /* ignore */ }
}

/** 当前**整份**状态（发给后端 / 给首页渲染 ✓） */
export function snapshot(): WatchState {
    return {
        favorites: favorites(),
        groups: customGroups().map((group) => ({
            id: group.id,
            label: group.label,
            symbols: (group.symbols || []).slice(),
        })),
        pins: pins(),
        localFavorites: localFavorites(),
        localFav: localFavoriteSettings(),
    };
}

/** 后端（或别的地方）给了整份状态 → 写进 localStorage + 广播 ✓ */
export function applyState(state: WatchState | null | undefined): void {
    if (!state) return;
    if (Array.isArray(state.favorites)) {
        write(FAVORITES_KEY, state.favorites.map((item) => String(item)));
    }
    if (Array.isArray(state.groups)) {
        write(GROUPS_KEY, state.groups.map((group) => ({
            id: String(group.id),
            label: String(group.label),
            symbols: (group.symbols || []).map((item) => String(item)),
        })));
    }
    if (state.pins && typeof state.pins === 'object') {
        write(PINS_KEY, state.pins);
    }
    // ★ 旧后端没有这两个字段 → 不覆盖本地已有的本地收藏设置 ✓
    if (Array.isArray(state.localFavorites)) {
        write(LOCAL_FAVORITES_KEY,
            state.localFavorites.map((item) => String(item)));
    }
    if (state.localFav && typeof state.localFav === 'object') {
        write(LOCAL_FAV_SETTINGS_KEY, normalizeLocalFav(state.localFav));
    }
    notify(false);
}

function normalizeLocalFav(raw: unknown): LocalFavoriteSettings {
    const source = raw && typeof raw === 'object'
        ? raw as Record<string, unknown> : {};
    const cycle = Math.round(Number(source.cycle));
    const length = Math.round(Number(source.length));
    return {
        cycle: Number.isFinite(cycle) && cycle > 0 ? cycle : 60,
        length: Number.isFinite(length) && length > 0
            ? Math.min(30000, length) : 10000,
    };
}

function notify(persist = true): void {
    try {
        if (persist) {
            const globalHook = (window as unknown as {
                __deskWatchPersist?: (state: WatchState) => void;
            }).__deskWatchPersist;
            const hook = persistHook || globalHook;
            if (hook) hook(snapshot());
        }
    } catch {
        /* ignore */
    }
    try {
        window.dispatchEvent(new CustomEvent(WATCH_EVENT));
    } catch {
        /* ignore */
    }
}

// ------------------------------------------------------------------ 收藏
export function favorites(): string[] {
    const list = read<unknown>(FAVORITES_KEY, []);
    return Array.isArray(list) ? list.map((item) => String(item)) : [];
}

export function isFavorite(symbol: string): boolean {
    return !!symbol && favorites().includes(symbol);
}

/** ★ 收藏 / 取消收藏（只影响「收藏」这一类 ✓） */
export function toggleFavorite(symbol: string): boolean {
    if (!symbol) return false;
    const list = favorites();
    const next = list.includes(symbol)
        ? list.filter((item) => item !== symbol)
        : [symbol, ...list].slice(0, 200);
    write(FAVORITES_KEY, next);
    notify();
    return next.includes(symbol);
}

// ---------------------------------------------------------- 本地收藏
/** 本地图表专属收藏（只在本地图表的自选面板出现 ✓） */
export function localFavorites(): string[] {
    const list = read<unknown>(LOCAL_FAVORITES_KEY, []);
    return Array.isArray(list) ? list.map((item) => String(item)) : [];
}

export function isLocalFavorite(symbol: string): boolean {
    return !!symbol && localFavorites().includes(symbol);
}

/** 加入本地收藏（已存在返回 false）✓ */
export function addLocalFavorite(symbol: string): boolean {
    const target = String(symbol || '');
    if (!target) return false;
    const list = localFavorites();
    if (list.includes(target)) return false;
    write(LOCAL_FAVORITES_KEY, [target, ...list].slice(0, 200));
    notify();
    return true;
}

export function removeLocalFavorite(symbol: string): boolean {
    const target = String(symbol || '');
    if (!target) return false;
    const list = localFavorites();
    if (!list.includes(target)) return false;
    write(LOCAL_FAVORITES_KEY, list.filter((item) => item !== target));
    notify();
    return true;
}

export function toggleLocalFavorite(symbol: string): boolean {
    const target = String(symbol || '');
    if (!target) return false;
    if (isLocalFavorite(target)) {
        removeLocalFavorite(target);
        return false;
    }
    addLocalFavorite(target);
    return true;
}

export function reorderLocalFavorites(symbols: string[]): boolean {
    const seen = new Set<string>();
    const next: string[] = [];
    for (const raw of symbols || []) {
        const symbol = String(raw || '').trim();
        if (!symbol || seen.has(symbol)) continue;
        seen.add(symbol);
        next.push(symbol);
    }
    write(LOCAL_FAVORITES_KEY, next.slice(0, 200));
    notify();
    return true;
}

export function localFavoriteSettings(): LocalFavoriteSettings {
    const raw = read<unknown>(LOCAL_FAV_SETTINGS_KEY, null);
    return normalizeLocalFav(raw);
}

export function setLocalFavoriteSettings(
    values: Partial<LocalFavoriteSettings> = {},
): LocalFavoriteSettings {
    const merged = normalizeLocalFav({
        ...localFavoriteSettings(),
        ...(values || {}),
    });
    write(LOCAL_FAV_SETTINGS_KEY, merged);
    notify();
    return merged;
}

// ------------------------------------------------------------------ 分组
export function customGroups(): WatchGroup[] {
    const raw = read<unknown>(GROUPS_KEY, []);
    if (!Array.isArray(raw)) return [];
    return raw.filter((item): item is WatchGroup =>
        !!item && typeof item === 'object' && !!(item as WatchGroup).id
        && !!(item as WatchGroup).label)
        .map((item) => ({
            id: String(item.id),
            label: String(item.label),
            kind: 'custom',
            symbols: Array.isArray(item.symbols)
                ? item.symbols.map((symbol) => String(symbol)) : [],
        }));
}

/** 全部可选分组（首页侧栏 / 右键子菜单）✓ */
export function allGroups(): WatchGroup[] {
    return [...BUILTIN_GROUPS, ...customGroups()];
}

/** 能「加入」的分组（排除最近打开 / 收藏）✓ */
export function writableGroups(): WatchGroup[] {
    return allGroups().filter((group) => group.kind !== 'recent'
        && group.kind !== 'favorites');
}

function pins(): Record<string, string[]> {
    const raw = read<unknown>(PINS_KEY, {});
    if (!raw || typeof raw !== 'object') return {};
    const out: Record<string, string[]> = {};
    for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
        if (Array.isArray(value)) {
            out[key] = value.map((item) => String(item));
        }
    }
    return out;
}

/** 某个分组里手动加入的合约（内置分组靠 pins，自建分组在 symbols ✓） */
export function pinnedSymbols(groupId: string): string[] {
    return pins()[groupId] || [];
}

/** 把合约加入某个分组（自选 / 自建分组 ✓） */
export function addToGroup(groupId: string, symbol: string): boolean {
    const id = String(groupId || '');
    if (!id || !symbol) return false;
    const group = allGroups().find((item) => item.id === id);
    if (!group) return false;
    if (group.kind === 'favorites') {
        if (isFavorite(symbol)) return false;
        write(FAVORITES_KEY, [symbol, ...favorites()].slice(0, 200));
        notify();
        return true;
    }
    if (group.kind === 'custom') {
        const list = customGroups();
        const target = list.find((item) => item.id === id);
        if (!target) return false;
        target.symbols = [symbol, ...(target.symbols || [])
            .filter((item) => item !== symbol)];
        write(GROUPS_KEY, list);
        notify();
        return true;
    }
    // 内置（只剩「自选」）→ pins ✓
    const map = pins();
    const list = [symbol, ...(map[id] || []).filter((item) => item !== symbol)];
    map[id] = list.slice(0, 200);
    write(PINS_KEY, map);
    notify();
    return true;
}

/** 某个分组的全部标记合约（给后端 `home_symbols` 拉报价用 ✓） */
export function groupSymbols(groupId: string): string[] {
    const group = allGroups().find((item) => item.id === groupId);
    if (!group) return [];
    if (group.kind === 'custom') return group.symbols || [];
    return pinnedSymbols(groupId);
}

/** 自建分组：新建（首页「＋」按钮用 ✓） */
export function createGroup(label: string, symbols: string[] = []): WatchGroup | null {
    const text = String(label || '').trim();
    if (!text) return null;
    const list = customGroups();
    const group: WatchGroup = {
        id: `custom-${Date.now().toString(36)}`,
        label: text,
        kind: 'custom',
        symbols: symbols.slice(),
    };
    list.push(group);
    write(GROUPS_KEY, list);
    notify();
    return group;
}

export function saveGroupSymbols(groupId: string, symbols: string[]): void {
    const list = customGroups();
    const target = list.find((item) => item.id === groupId);
    if (!target) return;
    target.symbols = symbols;
    write(GROUPS_KEY, list);
    notify();
}

/** 从某个分组里**移除**一个标的（首页自选表格右侧「删除」按钮 ✓） */
export function removeFromGroup(groupId: string, symbol: string): boolean {
    const id = String(groupId || '');
    const target = String(symbol || '');
    if (!id || !target) return false;
    const group = allGroups().find((item) => item.id === id);
    if (!group) return false;
    if (group.kind === 'favorites') {
        if (!isFavorite(target)) return false;
        write(FAVORITES_KEY, favorites().filter((item) => item !== target));
        notify();
        return true;
    }
    if (group.kind === 'custom') {
        const list = customGroups();
        const row = list.find((item) => item.id === id);
        if (!row) return false;
        const before = (row.symbols || []).length;
        row.symbols = (row.symbols || []).filter((item) => item !== target);
        if (row.symbols.length === before) return false;
        write(GROUPS_KEY, list);
        notify();
        return true;
    }
    // 内置（只剩「自选」）→ 从 pins 里删 ✓
    const map = pins();
    const list = (map[id] || []).filter((item) => item !== target);
    if (list.length === (map[id] || []).length) return false;
    map[id] = list;
    write(PINS_KEY, map);
    notify();
    return true;
}

export interface WatchLocalScan {
    /** 在线收藏 / 分组 / pins 里混入的本地名出现次数 ✓ */
    total: number;
    /** 去重后的本地名 ✓ */
    names: string[];
}

/** 扫描在线收藏 / 分组里混入的本地 CSV 名（不修改存储 ✓） */
export function scanWatchLocalNames(
    isLocal?: (symbol: string) => boolean,
): WatchLocalScan {
    const localOf = isLocal || isLocalWatchSymbol;
    const names: string[] = [];
    let total = 0;
    const collect = (values: unknown[]): void => {
        for (const raw of values) {
            const text = String(raw || '').trim();
            if (!text || !localOf(text)) continue;
            total += 1;
            if (!names.includes(text)) names.push(text);
        }
    };
    collect(favorites());
    const pinMap = pins();
    for (const list of Object.values(pinMap)) collect(list || []);
    for (const group of customGroups()) collect(group.symbols || []);
    return { total, names };
}

/**
 * 非破坏性整理：把在线收藏 / 分组 / pins 里的本地 CSV 名移到「本地收藏」
 *
 * 不删用户数据，只是归位；返回移动的条目次数（0 = 无需整理）。
 */
export function repairWatchLocalNames(
    isLocal?: (symbol: string) => boolean,
): number {
    const localOf = isLocal || isLocalWatchSymbol;
    const scan = scanWatchLocalNames(localOf);
    if (!scan.total) return 0;
    const moved: string[] = [];
    const keepOnline = (values: unknown): string[] => {
        if (!Array.isArray(values)) return [];
        const out: string[] = [];
        for (const raw of values) {
            const text = String(raw || '').trim();
            if (!text) continue;
            if (localOf(text)) {
                if (!moved.includes(text)) moved.push(text);
                continue;
            }
            if (!out.includes(text)) out.push(text);
        }
        return out;
    };
    write(FAVORITES_KEY, keepOnline(favorites()));
    const nextPins: Record<string, string[]> = {};
    for (const [key, list] of Object.entries(pins())) {
        const kept = keepOnline(list);
        if (kept.length) nextPins[key] = kept;
    }
    write(PINS_KEY, nextPins);
    write(GROUPS_KEY, customGroups().map((group) => ({
        id: group.id,
        label: group.label,
        symbols: keepOnline(group.symbols || []),
    })));
    const existing = localFavorites();
    write(LOCAL_FAVORITES_KEY, [
        ...moved,
        ...existing.filter((item) => !moved.includes(item)),
    ].slice(0, 200));
    notify();
    return scan.total;
}

export function renameGroup(groupId: string, label: string): boolean {
    const text = String(label || '').trim();
    if (!groupId || !text) return false;
    const list = customGroups();
    const target = list.find((item) => item.id === groupId);
    if (!target) return false;
    // ★ 系统分组（最近打开 / 收藏 / 自选 / 黑色系…）不在 `customGroups()` 里
    //   → 这里天然改不到，符合"系统分组不可重命名" ✓
    target.label = text;
    write(GROUPS_KEY, list);
    notify();
    return true;
}

/** 拖拽排序：重写分组的显示顺序（收藏 / 自选 pins / 自建分组 ✓） */
export function reorderGroup(groupId: string, symbols: string[]): boolean {
    const id = String(groupId || '');
    if (!id) return false;
    const group = allGroups().find((item) => item.id === id);
    if (!group) return false;
    const seen = new Set<string>();
    const next: string[] = [];
    for (const raw of symbols || []) {
        const symbol = String(raw || '').trim();
        if (!symbol || seen.has(symbol)) continue;
        seen.add(symbol);
        next.push(symbol);
    }
    if (group.kind === 'favorites') {
        write(FAVORITES_KEY, next.slice(0, 200));
        notify();
        return true;
    }
    if (group.kind === 'custom') {
        const list = customGroups();
        const target = list.find((item) => item.id === id);
        if (!target) return false;
        target.symbols = next;
        write(GROUPS_KEY, list);
        notify();
        return true;
    }
    const map = pins();
    map[id] = next.slice(0, 200);
    write(PINS_KEY, map);
    notify();
    return true;
}

/** 批量加入分组（多选「加入分组」用 ✓） */
export function addManyToGroup(groupId: string, symbols: string[]): number {
    let added = 0;
    for (const symbol of symbols || []) {
        if (addToGroup(groupId, String(symbol || ''))) added += 1;
    }
    return added;
}

/** 批量移出分组（多选批量移出 ✓） */
export function removeManyFromGroup(groupId: string, symbols: string[]): number {
    let removed = 0;
    for (const symbol of symbols || []) {
        if (removeFromGroup(groupId, String(symbol || ''))) removed += 1;
    }
    return removed;
}

export function deleteGroup(groupId: string): void {
    write(GROUPS_KEY, customGroups().filter((item) => item.id !== groupId));
    const map = pins();
    delete map[groupId];
    write(PINS_KEY, map);
    notify();
}
