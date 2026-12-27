/**
 * 懒加载英文词典的共享全局（第二十八期）✓
 *
 * 大词典（图表 / 设置 / 行情报价）各自拆成 `desk-*-en.js`，仅英文界面加载；
 * 各 chunk 独立打包，状态挂在 `globalThis.__deskLazyEnDicts` 上共享：
 *
 *   - `desk-chart-en.js` 加载后 `setLazyEnDict('chart', CHART_EN)` + 注册 UI 词典
 *   - `xT()` 通过 `getLazyEnDict('chart')` 查表；未加载时安全回退原文 ✓
 */
export type LazyEnDictKey = 'quote-page' | 'chart' | 'settings' | 'app'
    | 'home' | 'workspace';

interface SharedLazyEnRoot {
    __deskLazyEnDicts?: Partial<Record<LazyEnDictKey, Record<string, string>>>;
}

/** 注入 / 清空某份词典（懒加载 chunk 加载后调用；测试里也用它注入 ✓） */
export function setLazyEnDict(
    key: LazyEnDictKey,
    dict: Record<string, string> | null | undefined,
): void {
    const root = globalThis as unknown as SharedLazyEnRoot;
    if (!root.__deskLazyEnDicts) root.__deskLazyEnDicts = {};
    root.__deskLazyEnDicts[key] = (dict && typeof dict === 'object')
        ? dict : {};
}

/** 当前可用的词典（未加载 → 空对象，安全回退原文 ✓） */
export function getLazyEnDict(key: LazyEnDictKey): Record<string, string> {
    const root = globalThis as unknown as SharedLazyEnRoot;
    return root.__deskLazyEnDicts?.[key] || {};
}

/** 词典是否已注入（未加载时避免无谓遍历）✓ */
export function hasLazyEnDict(key: LazyEnDictKey): boolean {
    const root = globalThis as unknown as SharedLazyEnRoot;
    const dict = root.__deskLazyEnDicts?.[key];
    return !!dict && Object.keys(dict).length > 0;
}
