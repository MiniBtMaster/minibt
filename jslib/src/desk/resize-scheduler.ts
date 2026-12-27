/**
 * 共享 ResizeObserver + rAF resize 调度（第 6 项）。
 *
 * 以前每个图表页各自 `new ResizeObserver(() => this.resize())`，并且散落着
 * `requestAnimationFrame(() => { this.resize(); setTimeout(..., 80) })`；
 * 多图表 / 本地图表同开后同一帧可能触发多次布局读写。这里统一：
 *
 *   - `observeResize(el, cb)`：所有页面共用一个 ResizeObserver，触发时把
 *     回调排队到同一个 rAF；
 *   - `scheduleResize(task)`：同一帧内多次调用只执行一次（按任务引用去重）；
 *   - `scheduleResizeWithRetry(task, ms)`：首帧 resize + 延迟补一次
 *     （兼容布局刚切换 / 面板展开后需要二次测量 ✓）。
 */
import { scheduleFrame } from './schedule-frame';

type ResizeTask = () => void;
type Listener = () => void;

const listeners = new Map<Element, Set<Listener>>();
const pendingTasks = new Set<ResizeTask>();
let observer: ResizeObserver | null = null;
let frameQueued = false;

function flushResizeTasks(): void {
    frameQueued = false;
    const tasks = Array.from(pendingTasks);
    pendingTasks.clear();
    for (const task of tasks) {
        try {
            task();
        } catch (error) {
            // eslint-disable-next-line no-console
            console.error('[desk] resize 任务失败', error);
        }
    }
}

function queueResizeTask(task: ResizeTask): void {
    pendingTasks.add(task);
    if (frameQueued) return;
    frameQueued = true;
    scheduleFrame('desk.layout.resize', flushResizeTasks);
}

function ensureObserver(): ResizeObserver | null {
    if (observer) return observer;
    if (typeof ResizeObserver === 'undefined') return null;
    observer = new ResizeObserver((entries) => {
        for (const entry of entries) {
            const set = listeners.get(entry.target);
            if (!set) continue;
            for (const callback of set) queueResizeTask(callback);
        }
    });
    return observer;
}

/** 共享 ResizeObserver：返回取消监听函数 ✓ */
export function observeResize(element: Element, callback: Listener): () => void {
    const shared = ensureObserver();
    if (!shared) {
        // 没有 ResizeObserver（Node 测试 / 老内核）→ 退化为直接监听 window resize ✓
        const onWindowResize = (): void => callback();
        if (typeof window !== 'undefined') {
            window.addEventListener('resize', onWindowResize);
        }
        return () => {
            if (typeof window !== 'undefined') {
                window.removeEventListener('resize', onWindowResize);
            }
        };
    }
    let set = listeners.get(element);
    if (!set) {
        set = new Set<Listener>();
        listeners.set(element, set);
        shared.observe(element);
    }
    set.add(callback);
    return () => {
        const current = listeners.get(element);
        if (!current) return;
        current.delete(callback);
        if (current.size === 0) {
            listeners.delete(element);
            try { shared.unobserve(element); } catch { /* ignore */ }
        }
    };
}

/** 同一帧内合并多次 resize 任务（按函数引用去重）✓ */
export function scheduleResize(task: ResizeTask): void {
    queueResizeTask(task);
}

/** 立即排一帧 resize，并在 `retryMs` 后再补一次（布局稳定后重新量）✓ */
export function scheduleResizeWithRetry(task: ResizeTask, retryMs = 80): void {
    scheduleResize(task);
    setTimeout(() => scheduleResize(task), Math.max(0, retryMs));
}

/** 测试用：清空待执行任务与监听表（不销毁共享 observer 的引用也没关系）✓ */
export function resetResizeSchedulerForTests(): void {
    pendingTasks.clear();
    frameQueued = false;
    listeners.clear();
    observer = null;
}
