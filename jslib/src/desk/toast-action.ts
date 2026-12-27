/**
 * Toast 动作执行（第二十八期）：抽出成纯函数便于单测 ✓
 *
 * - 带 `onClick` 的动作：前端本地执行（如「重试恢复」「以空白页打开」）；
 * - 否则按原有协议发给后端（`send(cmd, payload)`）。
 */
export interface ToastActionLike {
    label: string;
    cmd: string;
    payload?: Record<string, unknown>;
    onClick?: () => void;
}

export function runToastAction(
    action: ToastActionLike,
    send: (cmd: string, payload: Record<string, unknown>) => void,
): void {
    if (typeof action.onClick === 'function') {
        action.onClick();
        return;
    }
    send(action.cmd, action.payload || {});
}
