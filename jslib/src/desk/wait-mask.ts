/**
 * WaitMask —— 全屏等待遮罩（**进度条 + 已等待秒数**）
 *
 * 视觉和「因子评估 / 一键生成」用的完全一致（`.lab-wait-*` 那套样式 ✓）：
 *
 * ```
 *   ┌──────────────────────────────┐
 *   │            ◜◝  (转圈)         │
 *   │        正在搜索技能            │
 *   │   正在从 skills.sh 搜索「minibt」│
 *   │   ▓▓▓▓▓░░░░░░░░░░░░░░         │  ← 不确定进度条（来回滑动）
 *   │   已等待 3 秒 · 请保持当前页面   │  ← 每秒刷新
 *   └──────────────────────────────┘
 * ```
 *
 * 为什么单独抽出来：PI「技能」对话框搜技能要访问网络（skills.sh + GitHub 兜底），
 * 以前在后端**主线程**里跑 → 界面整个卡住、连转圈都不动（用户 2026-12-08 ✗）。
 * 现在：后端改后台线程 + 前端弹这个遮罩，搜到结果再关 ✓
 */

export interface WaitMaskOptions {
    /** 主标题（例如「正在搜索技能」） */
    title: string;
    /** 副标题 / 当前步骤 */
    detail?: string;
    /** 显示「取消」按钮（默认不显示） */
    cancelable?: boolean;
    /** 点取消 */
    onCancel?: () => void;
    /** 挂载点（默认 `document.body` ✓） */
    parent?: HTMLElement;
}

export interface WaitMaskHandle {
    /** 遮罩元素（需要量尺寸 / 强制重排时用 ✓） */
    readonly element: HTMLElement;
    /** 改副标题（「当前步骤：xxx」） */
    setDetail(detail: string): void;
    /** 0~100 切到**确定进度**；<=0 回到来回滑动的不确定进度 ✓ */
    setProgress(progress: number): void;
    /** 关掉（幂等 ✓） */
    close(): void;
    /** 还开着吗 */
    readonly active: boolean;
}

function esc(text: string): string {
    return String(text ?? '').replace(/[&<>"']/g, (char) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
    } as Record<string, string>)[char]);
}

/**
 * 弹一个等待遮罩 ✓
 *
 * 只在需要的地方调用；同一个页面**同时只保留一个**（再弹会先关掉旧的）——
 * 否则遮罩叠在一起，关的时候只关掉最上面那个 ✗
 */
export function showWaitMask(options: WaitMaskOptions): WaitMaskHandle {
    const title = String(options.title || '正在处理…');
    const detail = String(options.detail || '');
    const parent = options.parent || document.body;
    // 同一挂载点上重复调用 → 先关掉上一个（避免叠两层 ✓）
    const previous = (parent as unknown as {
        __deskWaitMask__?: WaitMaskHandle }).__deskWaitMask__;
    if (previous && previous.active) previous.close();

    const mask = document.createElement('div');
    mask.className = 'lab-wait-mask';
    mask.dataset.waitMask = '1';
    mask.innerHTML = `<div class="lab-wait-box">
            <div class="lab-wait-spinner"></div>
            <b>${esc(title)}</b>
            <div class="lab-wait-detail">${esc(detail)}</div>
            <div class="lab-wait-bar"><span></span></div>
            <div class="lab-wait-hint">已等待 0 秒 · 请保持当前页面</div>
            ${options.cancelable ? '<button class="desk-tool" data-wait-cancel>取消</button>' : ''}
        </div>`;
    mask.style.zIndex = '2147483647';
    parent.appendChild(mask);

    const started = Date.now();
    const hint = mask.querySelector<HTMLElement>('.lab-wait-hint');
    const detailNode = mask.querySelector<HTMLElement>('.lab-wait-detail');
    const bar = mask.querySelector<HTMLElement>('.lab-wait-bar span');
    let timer: number | null = window.setInterval(() => {
        const seconds = Math.floor((Date.now() - started) / 1000);
        if (hint) hint.textContent = `已等待 ${seconds} 秒 · 请保持当前页面`;
    }, 1000);
    mask.querySelector('[data-wait-cancel]')?.addEventListener('click', () => {
        options.onCancel?.();
    });

    let closed = false;
    const handle: WaitMaskHandle = {
        element: mask,
        get active() {
            return !closed;
        },
        setDetail(text: string) {
            if (detailNode) detailNode.textContent = String(text || '');
        },
        setProgress(progress: number) {
            const value = Number(progress);
            if (!bar) return;
            if (!Number.isFinite(value) || value <= 0) {
                bar.style.animation = '';
                bar.style.transform = '';
                bar.style.width = '38%';
                return;
            }
            bar.style.animation = 'none';
            bar.style.transform = 'none';
            bar.style.width = `${Math.min(100, value)}%`;
        },
        close() {
            if (closed) return;
            closed = true;
            if (timer !== null) {
                window.clearInterval(timer);
                timer = null;
            }
            mask.remove();
            const holder = parent as unknown as {
                __deskWaitMask__?: WaitMaskHandle };
            if (holder.__deskWaitMask__ === handle) {
                delete holder.__deskWaitMask__;
            }
        },
    };
    (parent as unknown as { __deskWaitMask__?: WaitMaskHandle })
        .__deskWaitMask__ = handle;
    return handle;
}
