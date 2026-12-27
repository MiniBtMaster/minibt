/**
 * 页面级懒加载（第 7 项）：把大页面从首屏 `desk.js` 拆成独立 IIFE，
 * 第一次打开对应页面时才插 `<script src="./desk-xxx.js">` ✓
 *
 * `desk.js` 是 IIFE（Rollup 不能在 IIFE 内代码分割），所以和
 * `lab-loader.ts` / `code-editor.ts` / `terminal-view.ts` 同一套做法：
 * 每个懒包挂一个全局对象，加载器缓存 `Promise`，重复打开不重复下载。
 */

import {
    notePrefetchLoad, notePrefetchRequest, recordClientChunk,
    recordClientFailure,
} from './client-perf';

const pending = new Map<string, Promise<unknown>>();
const stamped = new Map<string, string>();
const prefetched = new Set<string>();
const prefetchedStyles = new Set<string>();
let buildToken = '';
let pagesCssPromise: Promise<void> | null = null;
/** 这些懒页面的样式在 `desk-pages.css`（构建期从 desk.css 拆出）✓ */
const PAGE_CSS_BUNDLES = new Set([
    'desk-strategy.js', 'desk-suite.js', 'desk-tv.js', 'desk-info.js',
    'desk-pi.js', 'desk-overlays.js', 'desk-editor-panel.js',
    'desk-lab.js', 'desk-settings.js', 'desk-screener.js',
]);

/** 构建版本号：优先取 desk.html 里 `desk.js?v=<内容哈希>`，
 *  让懒加载 chunk 在多次启动间可命中 WebEngine 缓存；测试 / 旧页面回退随机数 ✓ */
export function assetVersion(): string {
    if (buildToken) return buildToken;
    try {
        const nodes = document.querySelectorAll('script[src]');
        for (const node of Array.from(nodes)) {
            const src = String((node as HTMLScriptElement).src || '');
            const match = src.match(/desk\.js\?v=([^&#]+)/);
            if (match && match[1]) {
                buildToken = match[1];
                return buildToken;
            }
        }
    } catch { /* ignore */ }
    buildToken = `${Date.now().toString(36)}${Math.random()
        .toString(36).slice(2, 6)}`;
    return buildToken;
}

export function cachedPageBundle<T>(globalName: string): T | null {
    const raw = (window as unknown as Record<string, unknown>)[globalName];
    return raw ? raw as T : null;
}

export interface OrderedBundleSpec {
    key: string;
    file: string;
    globalName: string;
}

/** 注入一个懒加载 <script>；`ordered=true` 时用 async=false，让浏览器
 *  并行下载、按插入顺序执行（前一个 bundle 的全局对后一个可见 ✓） */
function injectBundleScript<T>(
    key: string,
    file: string,
    globalName: string,
    ordered: boolean,
): Promise<T> {
    const cached = cachedPageBundle<T>(globalName);
    if (cached) return Promise.resolve(cached);
    const existing = pending.get(key);
    if (existing) return existing as Promise<T>;
    const promise = new Promise<T>((resolve, reject) => {
        notePrefetchLoad(file, prefetched.has(file));
        const script = document.createElement('script');
        let stamp = stamped.get(file);
        if (!stamp) {
            stamp = assetVersion();
            stamped.set(file, stamp);
        }
        const started = Date.now();
        script.src = `./${file}?v=${stamp}`;
        script.async = !ordered;
        script.onload = () => {
            try {
                recordClientChunk(file, Date.now() - started,
                    ordered ? 'ordered' : 'lazy');
            } catch { /* ignore */ }
            const bundle = cachedPageBundle<T>(globalName);
            if (bundle) resolve(bundle);
            else {
                try {
                    recordClientFailure('chunk', file, `缺少 ${globalName}`);
                } catch { /* ignore */ }
                reject(new Error(`${file} 加载了但没有挂上 ${globalName}`));
            }
        };
        script.onerror = () => {
            try { recordClientFailure('chunk', file, '加载失败'); } catch { /* ignore */ }
            reject(new Error(`${file} 加载失败`));
        };
        document.head.appendChild(script);
    });
    pending.set(key, promise as Promise<unknown>);
    promise.catch(() => {
        pending.delete(key);
    });
    return promise;
}

/** 图表低频公共 chunk（画线同步 / 回放交易控件）：desk-chart-common-extra.js ✓ */
export function ensureChartCommonExtra(): Promise<void> {
    if (cachedPageBundle<Record<string, unknown>>('DeskChartCommonExtra')) {
        return Promise.resolve();
    }
    return loadPageBundle<Record<string, unknown>>(
        'chart-common-extra', 'desk-chart-common-extra.js',
        'DeskChartCommonExtra').then(() => undefined);
}

/** LightweightCharts（193KB）不再在首屏同步加载；打开图表页时才加载 ✓ */
export function ensureLightweightCharts(): Promise<void> {
    if ((window as unknown as Record<string, unknown>).LightweightCharts) {
        return Promise.resolve();
    }
    return injectBundleScript<Record<string, unknown>>(
        'lightweight-charts', 'lightweight-charts.js', 'LightweightCharts',
        false).then(() => undefined);
}

/** 按依赖顺序批量注入多个 bundle：并行下载、顺序执行 ✓
 *
 * 图表页需要 LWC → core → page，以前串行等三次下载；
 * 现在 async=false 按顺序插入，下载并发、执行仍保持依赖顺序。
 * 如果其中某个脚本已经在别的调用里加载中，先等它完成再注入后续，
 * 避免旧的 async 脚本晚于新脚本执行导致依赖未就绪。
 */
export function ensureOrderedBundles(
    specs: OrderedBundleSpec[],
): Promise<void> {
    const inFlight = specs.filter((spec) => (
        !cachedPageBundle(spec.globalName) && pending.has(spec.key)));
    if (inFlight.length) {
        return Promise.all(inFlight.map((spec) => (
            pending.get(spec.key) as Promise<unknown>))).then(() => (
            ensureOrderedBundles(specs)));
    }
    const waits: Array<Promise<unknown>> = [];
    for (const spec of specs) {
        if (cachedPageBundle(spec.globalName)) continue;
        waits.push(injectBundleScript<unknown>(
            spec.key, spec.file, spec.globalName, true));
    }
    if (!waits.length) return Promise.resolve();
    return Promise.all(waits).then(() => undefined);
}

export function loadPageBundle<T>(
    key: string,
    file: string,
    globalName: string,
): Promise<T> {
    // 页面级 CSS 与脚本并行下载；不阻塞 bundle 解析（样式到了立即生效 ✓）
    if (PAGE_CSS_BUNDLES.has(file)) void ensureDeskPagesCss();
    return injectBundleScript<T>(key, file, globalName, false);
}

/** 懒加载页面样式（desk-pages.css）：首次打开对应页面时下载一次 ✓ */
export function ensureDeskPagesCss(): Promise<void> {
    if (pagesCssPromise) return pagesCssPromise;
    if (typeof document === 'undefined'
            || typeof document.createElement !== 'function') {
        pagesCssPromise = Promise.resolve();
        return pagesCssPromise;
    }
    pagesCssPromise = new Promise<void>((resolve) => {
        let done = false;
        const finish = (): void => {
            if (done) return;
            done = true;
            resolve();
        };
        try {
            const link = document.createElement('link');
            link.rel = 'stylesheet';
            link.href = `./desk-pages.css?v=${assetVersion()}`;
            try {
                (link as HTMLElement).dataset.deskPagesCss = '1';
            } catch { /* ignore */ }
            link.onload = finish;
            link.onerror = finish;
            document.head.appendChild(link);
        } catch {
            finish();
        }
    });
    return pagesCssPromise;
}

/** 空闲预取：只提前下载到缓存，不执行脚本（不阻塞首屏）✓ */
export function prefetchPageBundle(file: string): void {
    if (typeof document === 'undefined' || prefetched.has(file)) return;
    prefetched.add(file);
    notePrefetchRequest(file);
    try {
        if (document.querySelector(
                `link[data-desk-prefetch="${file}"]`)) return;
        let stamp = stamped.get(file);
        if (!stamp) {
            stamp = assetVersion();
            stamped.set(file, stamp);
        }
        const link = document.createElement('link');
        link.rel = 'prefetch';
        link.as = 'script';
        link.href = `./${file}?v=${stamp}`;
        link.dataset.deskPrefetch = file;
        document.head.appendChild(link);
    } catch { /* 测试 / 旧内核忽略 */ }
}

/** 只预加载 `desk-pages.css`（不立即生效）：悬停路由入口时提前下载 ✓ */
export function prefetchPageStyle(file = 'desk-pages.css'): void {
    if (typeof document === 'undefined' || prefetchedStyles.has(file)) return;
    prefetchedStyles.add(file);
    try {
        if (document.querySelector(
                `link[data-desk-prefetch-style="${file}"]`)) return;
        const link = document.createElement('link');
        link.rel = 'prefetch';
        link.as = 'style';
        link.href = `./${file}?v=${assetVersion()}`;
        link.dataset.deskPrefetchStyle = file;
        document.head.appendChild(link);
    } catch { /* 测试 / 旧内核忽略 */ }
}

/** 路由入口悬停 / 空闲预取：脚本 +（需要时）页面级 CSS ✓ */
export function prefetchPageAssets(file: string): void {
    prefetchPageBundle(file);
    if (PAGE_CSS_BUNDLES.has(file)) prefetchPageStyle();
}
