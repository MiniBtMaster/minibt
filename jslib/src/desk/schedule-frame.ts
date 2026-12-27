/**
 * P0-3：统一帧调度（`scheduleFrame`）+ 最小 DOM 写入工具。
 *
 * 高频补丁（行情 / 账户 / 盘口 / 自选）可能在同一帧里来好几条；每个组件各自
 * `requestAnimationFrame` 或直接 `innerHTML` 会重复算样式 / 重排。这里：
 *
 *   - `scheduleFrame(key, task)`：同一 key 一帧内只跑最后一次；
 *   - `scheduleFrame(task)`：匿名任务按函数引用去重；
 *   - 一帧内所有任务在**同一个 rAF** 回调里顺序执行；没有 rAF（Node 测试 /
 *     极老内核）自动退回 `setTimeout(16)`；
 *   - `setText / setClass / setAttr`：值没变就不碰 DOM（避免无意义的样式重算）。
 */

type Task = () => void;

const pending = new Map<unknown, Task>();
let scheduled = false;

function raf(callback: () => void): void {
    const host = globalThis as unknown as {
        requestAnimationFrame?: (cb: (time: number) => void) => number;
    };
    if (typeof host.requestAnimationFrame === 'function') {
        host.requestAnimationFrame(() => callback());
        return;
    }
    setTimeout(callback, 16);
}

export function scheduleFrame(task: () => void): void;
export function scheduleFrame(key: string | symbol, task: () => void): void;
export function scheduleFrame(
    keyOrTask: string | symbol | Task, maybeTask?: Task,
): void {
    const isFn = typeof keyOrTask === 'function';
    const key: unknown = isFn ? keyOrTask : keyOrTask;
    const task: Task | undefined = isFn ? keyOrTask as Task : maybeTask;
    if (typeof task !== 'function') return;
    pending.set(key, task);
    if (scheduled) return;
    scheduled = true;
    raf(() => flushFrames());
}

/** 立刻执行当前帧排队的任务（主线程 / 测试用 ✓） */
export function flushFrames(): void {
    scheduled = false;
    const jobs = Array.from(pending.values());
    pending.clear();
    for (const job of jobs) {
        try {
            job();
        } catch (error) {
            // eslint-disable-next-line no-console
            console.error('[desk] scheduleFrame 任务失败', error);
        }
    }
}

export function cancelFrame(key: string | symbol | Task): boolean {
    return pending.delete(key);
}

export function pendingFrameTasks(): number {
    return pending.size;
}

/** 只在文字真的变了时才写 `textContent` ✓ */
export function setText(node: Element | null | undefined, text: string): boolean {
    if (!node) return false;
    const value = String(text ?? '');
    if (node.textContent === value) return false;
    node.textContent = value;
    return true;
}

/** 只在 class 状态真的变了时才切换（避免无意义 style recalc）✓ */
export function setClass(node: Element | null | undefined,
                         name: string, on: boolean): boolean {
    if (!node) return false;
    const has = node.classList.contains(name);
    if (has === !!on) return false;
    node.classList.toggle(name, !!on);
    return true;
}

export function setAttr(node: Element | null | undefined,
                        name: string, value: string): boolean {
    if (!node) return false;
    if (node.getAttribute(name) === value) return false;
    node.setAttribute(name, value);
    return true;
}

export function setStyle(node: HTMLElement | null | undefined,
                         name: string, value: string): boolean {
    if (!node) return false;
    if (node.style.getPropertyValue(name) === value) return false;
    node.style.setProperty(name, value);
    return true;
}

const htmlCache = new WeakMap<Element, string>();

/** 只在 HTML 字符串变了时才写 `innerHTML`（图标 / 迷你 SVG 用 ✓） */
export function setHtmlIfChanged(node: Element | null | undefined,
                                 html: string): boolean {
    if (!node) return false;
    if (htmlCache.get(node) === html) return false;
    htmlCache.set(node, html);
    node.innerHTML = html;
    return true;
}
