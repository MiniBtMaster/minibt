/**
 * 画线工具箱显隐（实时 / 本地两组**进程内全局状态** + localStorage 持久化）。
 *
 * 为什么需要进程内状态：同一个 desk 会话里先打开 A 图表、再打开 B 图表时，
 * B 构造时不能只读 localStorage（可能还没写入 / 被浏览器限制）→ 统一从这里取。
 */
export const TOOLBOX_KEY_REALTIME = 'minibt.desk.drawToolbox.realtime';
export const TOOLBOX_KEY_LOCAL = 'minibt.desk.drawToolbox.local';

const memory: Record<string, boolean | undefined> = {};

function load(key: string): boolean {
    try {
        const raw = window.localStorage.getItem(key);
        // ★ 没设置过（新安装 / 新主题）：默认显示左侧画线栏（对齐 Talyx）✓
        if (raw === null) return true;
        return raw === '1';
    } catch {
        return true;
    }
}

function save(key: string, on: boolean): void {
    try {
        window.localStorage.setItem(key, on ? '1' : '0');
    } catch {
        /* 隐身窗口 / 存储禁用：忽略 ✓ */
    }
}

/** 读取全局状态；第一次读 localStorage ✓ */
export function getToolboxOn(key: string): boolean {
    if (memory[key] === undefined) memory[key] = load(key);
    return !!memory[key];
}

/** 写入全局状态 + 持久化（点击工具栏画线按钮时调用 ✓） */
export function setToolboxOn(key: string, on: boolean): void {
    memory[key] = !!on;
    save(key, !!on);
}

/** 兼容旧调用 ✓ */
export function readToolboxOn(key: string): boolean {
    return getToolboxOn(key);
}

export function writeToolboxOn(key: string, on: boolean): void {
    setToolboxOn(key, on);
}
