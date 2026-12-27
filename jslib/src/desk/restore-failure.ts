/**
 * 懒加载后执行失败（工作区恢复 / 图表页构造）的兜底提示（第二十八期）✓
 *
 * 从 `app.ts` 的 `_notifyRestoreFailure` 抽出成纯逻辑，便于单测：
 *  1. 记录失败（`record` → `recordClientFailure`，诊断包可查 ✓）
 *  2. 写 `client_log`
 *  3. 同类失败 4s 内不重复弹 toast（多页签恢复不刷屏 ✓）
 *  4. toast 带「重试恢复」「以空白页打开」「导出诊断包」三个按钮 ✓
 */
export interface RestoreToastAction {
    label: string;
    cmd: string;
    payload?: Record<string, unknown>;
    onClick?: () => void;
}

export interface RestoreFailureDeps {
    toast: (level: string, text: string,
            actions?: RestoreToastAction[], detail?: string) => void;
    sendLog?: (text: string) => void;
    record?: (kind: string, name: string, error: unknown) => void;
    warn?: (message: string) => void;
    /** 复制错误文本到剪贴板（「复制错误」按钮 ✓） */
    copy?: (text: string) => void;
    now?: () => number;
}

export interface RestoreFailureOptions {
    retry?: () => void;
    fallback?: () => void;
    /** 只记录不弹 toast（外层已经弹过加载失败提示时用 ✓） */
    quietToast?: boolean;
    /** 同类失败去重窗口（ms，默认 4000） */
    dedupeMs?: number;
}

const lastToastAt = new Map<string, number>();

/** 测试用：清空去重状态 ✓ */
export function resetRestoreFailureDedupe(): void {
    lastToastAt.clear();
}

/** kind → 中文标签（`chart-load` 等组件加载失败也走同一套）✓ */
export function restoreFailureLabel(kind: string): string {
    if (kind === 'local') return '本地图表';
    if (kind === 'local-load') return '本地图表组件';
    if (kind === 'chart-load') return '实时图表组件';
    if (kind === 'workspace') return '工作区';
    return '实时图表';
}

/** 把 Error / 任意值压成一行（去换行）✓ */
export function formatRestoreFailure(error: unknown): string {
    return String((error as { stack?: string })?.stack ?? error)
        .replace(/\n/g, ' | ');
}

export function notifyRestoreFailure(
    kind: string,
    error: unknown,
    deps: RestoreFailureDeps,
    options: RestoreFailureOptions = {},
): void {
    const message = formatRestoreFailure(error);
    const label = restoreFailureLabel(kind);
    deps.warn?.(`[desk] ${label}懒加载后执行失败 ${message}`);
    try {
        deps.record?.(`restore:${kind}`, label, message);
    } catch { /* ignore */ }
    try {
        deps.sendLog?.(`[恢复] ${label}失败：${message.slice(0, 200)}`);
    } catch { /* ignore */ }
    if (options.quietToast) return;
    const now = (deps.now || Date.now)();
    const key = kind.replace(/-load$/, '');
    const last = lastToastAt.get(key);
    if (last !== undefined && now - last < (options.dedupeMs ?? 4000)) return;
    lastToastAt.set(key, now);
    const actions: RestoreToastAction[] = [];
    if (options.retry) {
        const retry = options.retry;
        actions.push({
            label: '重试恢复', cmd: '',
            onClick: () => {
                try {
                    retry();
                } catch (repeat) {
                    notifyRestoreFailure(kind, repeat, deps, {
                        retry, fallback: options.fallback,
                    });
                }
            },
        });
    }
    if (options.fallback) {
        const fallback = options.fallback;
        actions.push({
            label: '以空白页打开', cmd: '',
            onClick: () => {
                try { fallback(); } catch { /* ignore */ }
            },
        });
    }
    if (deps.copy) {
        const copy = deps.copy;
        actions.push({
            label: '复制错误', cmd: '',
            onClick: () => {
                try { copy(message); } catch { /* ignore */ }
            },
        });
    }
    actions.push({
        label: '导出诊断包', cmd: 'diagnostics_export', payload: {},
    });
    deps.toast('warning', `${label}恢复失败，已跳过（可重试或导出诊断包）`,
        actions, message.slice(0, 500));
}
