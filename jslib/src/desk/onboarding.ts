/**
 * 首次进入 3 步任务卡（G1）。
 *
 * * 只在首次进入（未跳过 / 未完成）时显示；可随时跳过；
 * * 每一步可单独勾选完成 / 取消；
 * * 状态双层持久化：localStorage + 后端 `settings.onboarding`；
 * * 首次完成某一步 → 非阻塞成功提示；全部完成 → 可选 GitHub Star 提示
 *   （不强制，不阻塞操作）。
 */

export const ONBOARDING_STORAGE_KEY = 'minibt.desk.onboarding.v1';
export const ONBOARDING_SETTING_KEY = 'onboarding';

export type OnboardingStepId = 'sample' | 'backtest' | 'ai';

export interface OnboardingStepSpec {
    id: OnboardingStepId;
    title: string;
    desc: string;
    actionLabel: string;
}

export const ONBOARDING_STEPS: OnboardingStepSpec[] = [
    {
        id: 'sample',
        title: '打开示例数据',
        desc: '用自带合成行情 sample_btc_daily 快速看盘（无需登录 / 无真实行情账户）。',
        actionLabel: '打开示例数据',
    },
    {
        id: 'backtest',
        title: '运行示例回测',
        desc: '用内置双均线策略跑一次本地回测，查看权益曲线与交易记录。',
        actionLabel: '运行示例回测',
    },
    {
        id: 'ai',
        title: '试用 PI 助手 / 导出报告',
        desc: '向 PI 助手提问，或在图表页右键 / 回测结果页导出分享报告 HTML。',
        actionLabel: '打开 PI 助手',
    },
];

export interface OnboardingState {
    version: 1;
    steps: Record<OnboardingStepId, boolean>;
    skipped: boolean;
    completed: boolean;
    starHintShown: boolean;
    starHintDismissed: boolean;
    updated_at: number;
    reset_at?: number;
}

export function freshOnboardingState(now = 0): OnboardingState {
    return {
        version: 1,
        steps: { sample: false, backtest: false, ai: false },
        skipped: false,
        completed: false,
        starHintShown: false,
        starHintDismissed: false,
        updated_at: Number(now) || 0,
    };
}

export function resetOnboardingState(now = Date.now()): OnboardingState {
    return {
        ...freshOnboardingState(now),
        reset_at: Number(now) || Date.now(),
    };
}

export function parseOnboardingState(raw: unknown): OnboardingState | null {
    if (!raw || typeof raw !== 'object') return null;
    const source = raw as Record<string, unknown>;
    if (!source.steps || typeof source.steps !== 'object') {
        // 仍兼容旧 / 简化状态：只要有状态字段就按默认步骤解析
        if (!('skipped' in source) && !('completed' in source)
            && !('updated_at' in source)) return null;
    }
    const rawSteps = (source.steps || {}) as Record<string, unknown>;
    const state = freshOnboardingState(Number(source.updated_at) || 0);
    state.steps = {
        sample: rawSteps.sample === true,
        backtest: rawSteps.backtest === true,
        ai: rawSteps.ai === true,
    };
    state.skipped = source.skipped === true;
    state.completed = source.completed === true;
    state.starHintShown = source.starHintShown === true;
    state.starHintDismissed = source.starHintDismissed === true;
    if (Number.isFinite(Number(source.reset_at))) {
        state.reset_at = Number(source.reset_at);
    }
    if (state.steps.sample && state.steps.backtest && state.steps.ai) {
        state.completed = true;
    }
    return state;
}

export function normalizeOnboardingState(
    raw: unknown, now = 0): OnboardingState {
    return parseOnboardingState(raw) || freshOnboardingState(now);
}

export function onboardingDoneCount(state: OnboardingState): number {
    return ONBOARDING_STEPS.reduce(
        (count, step) => count + (state.steps[step.id] ? 1 : 0), 0);
}

export function isOnboardingComplete(state: OnboardingState): boolean {
    return !!state.completed && onboardingDoneCount(state)
        === ONBOARDING_STEPS.length;
}

export function onboardingVisible(state: OnboardingState): boolean {
    return !state.skipped && !state.completed
        && onboardingDoneCount(state) < ONBOARDING_STEPS.length;
}

export function mergeOnboardingStates(
    local: OnboardingState | null,
    remote: OnboardingState | null): OnboardingState {
    if (remote && (!local || remote.updated_at > local.updated_at)) {
        return remote;
    }
    if (local && (!remote || local.updated_at >= remote.updated_at)) {
        return local;
    }
    return remote || local || freshOnboardingState();
}

export interface OnboardingNotify {
    level: 'success' | 'info' | 'warning';
    text: string;
    /** 是否附带可选 GitHub Star 动作（不强制） */
    offerStar?: boolean;
}

export interface OnboardingCardOptions {
    onOpenSample: () => boolean | void;
    onRunBacktest: () => boolean | void;
    onOpenPi: () => boolean | void;
    /** 状态变更 → 交给 app 同步到后端 `set_setting` */
    onPersist?: (state: OnboardingState) => void;
    onNotify?: (notice: OnboardingNotify) => void;
}

type StepHandler = 'onOpenSample' | 'onRunBacktest' | 'onOpenPi';

const STEP_HANDLERS: Record<OnboardingStepId, StepHandler> = {
    sample: 'onOpenSample',
    backtest: 'onRunBacktest',
    ai: 'onOpenPi',
};

export class OnboardingCard {
    public readonly element: HTMLDivElement;
    private readonly options: OnboardingCardOptions;
    private state: OnboardingState;
    private hint = '';

    constructor(options: OnboardingCardOptions) {
        this.options = options;
        const local = this._readLocal();
        this.state = local || freshOnboardingState();
        this.element = document.createElement('div');
        this.element.className = 'desk-onboarding-card';
        this.element.dataset.onboarding = 'card';
        this.element.addEventListener('click', (event: Event) => {
            this._onClick(event);
        });
        this.render();
    }

    // ------------------------------------------------------------ 状态
    get snapshot(): OnboardingState {
        return {
            ...this.state,
            steps: { ...this.state.steps },
        };
    }

    get visible(): boolean {
        return onboardingVisible(this.state);
    }

    private _readLocal(): OnboardingState | null {
        try {
            const raw = window.localStorage.getItem(
                ONBOARDING_STORAGE_KEY);
            if (!raw) return null;
            return parseOnboardingState(JSON.parse(raw));
        } catch {
            return null;
        }
    }

    private _writeLocal(state: OnboardingState): void {
        try {
            window.localStorage.setItem(
                ONBOARDING_STORAGE_KEY, JSON.stringify(state));
        } catch { /* localStorage 禁用：继续用后端层 */ }
    }

    private _persist(): void {
        this._writeLocal(this.state);
        this.options.onPersist?.(this.snapshot);
    }

    /** 后端 `settings.onboarding` 到达 → 与本地按 updated_at 合并 */
    syncFromBackend(raw: unknown): void {
        const remote = parseOnboardingState(raw);
        const local = this._readLocal();
        if (remote && (!local || remote.updated_at > local.updated_at)) {
            this.state = remote;
            this._writeLocal(remote);
            this.hint = '';
            this.render();
            return;
        }
        if (local && (!remote || local.updated_at > remote.updated_at)
            && local.updated_at > 0) {
            this.state = local;
            this.options.onPersist?.(this.snapshot);
        }
        this.render();
    }

    /** 设置页「重新显示任务卡」等用户显式写入的状态 */
    applyUserState(raw: unknown): void {
        const next = parseOnboardingState(raw);
        if (!next) return;
        this.state = next;
        this.hint = '';
        this._writeLocal(next);
        this.render();
    }

    /** 用户跳过引导（持久化，不再自动弹出） */
    skip(): void {
        if (this.state.skipped) return;
        this.state = {
            ...this.state,
            skipped: true,
            updated_at: Date.now(),
        };
        this.hint = '';
        this._persist();
        this.render();
        this.options.onNotify?.({
            level: 'info',
            text: '已跳过新手引导；可在「设置 → 个性化」重新显示任务卡',
        });
    }

    /** 设置页重置：重新显示任务卡（保留新时间戳覆盖旧状态） */
    reset(now = Date.now()): void {
        this.state = resetOnboardingState(now);
        this.hint = '已重新打开 3 步新手引导任务卡';
        this._persist();
        this.render();
    }

    toggleStep(id: OnboardingStepId): boolean {
        return this.setStep(id, !this.state.steps[id]);
    }

    /**
     * 完成 / 取消某一步。首次完成某步 → 非阻塞成功提示；
     * 三步全完成 → 标记 completed 并隐藏任务卡；首次完成全部步骤时
     * 可选附带 GitHub Star 提示（不强制，已提示过不再重复）。
     */
    completeStep(id: OnboardingStepId, done = true): boolean {
        return this.setStep(id, done);
    }

    setStep(id: OnboardingStepId, done: boolean): boolean {
        const step = ONBOARDING_STEPS.find((item) => item.id === id);
        if (!step) return false;
        const next = !!done;
        if (this.state.steps[id] === next) return false;
        const now = Date.now();
        this.state = {
            ...this.state,
            steps: { ...this.state.steps, [id]: next },
            updated_at: now,
        };
        if (!next) {
            this.state.completed = false;
            this.hint = '';
            this._persist();
            this.render();
            return true;
        }
        const allDone = ONBOARDING_STEPS.every(
            (item) => this.state.steps[item.id]);
        if (allDone) {
            const offerStar = !this.state.starHintShown
                && !this.state.starHintDismissed;
            this.state.completed = true;
            this.state.starHintShown = this.state.starHintShown || offerStar;
            this.hint = '';
            this._persist();
            this.render();
            this.options.onNotify?.({
                level: 'success',
                text: '3 步任务全部完成 🎉 现在可以开始自己的研究了',
                offerStar,
            });
            return true;
        }
        this.hint = `已记录完成：${step.title} ✓`;
        this._persist();
        this.render();
        this.options.onNotify?.({
            level: 'success',
            text: `任务完成：${step.title}`,
        });
        return true;
    }

    // ------------------------------------------------------------ 交互
    private _closestData(node: unknown, key: string): HTMLElement | null {
        let cursor = node as HTMLElement | null;
        while (cursor && cursor !== this.element) {
            const data = (cursor as unknown as {
                dataset?: Record<string, string>;
            }).dataset;
            if (data && data[key] !== undefined) return cursor;
            cursor = (cursor as unknown as {
                parentNode?: HTMLElement | null;
            }).parentNode || null;
        }
        return null;
    }

    private _onClick(event: Event): void {
        const target = (event as unknown as { target?: unknown }).target;
        const action = this._closestData(target, 'onboardingAction');
        if (action?.dataset?.onboardingAction) {
            this._runAction(
                action.dataset.onboardingAction as OnboardingStepId);
            return;
        }
        const toggle = this._closestData(target, 'onboardingToggle');
        if (toggle?.dataset?.onboardingToggle) {
            this.toggleStep(
                toggle.dataset.onboardingToggle as OnboardingStepId);
            return;
        }
        if (this._closestData(target, 'onboardingSkip')) {
            this.skip();
            return;
        }
        if (this._closestData(target, 'onboardingClose')) {
            this.element.style.display = 'none';
            return;
        }
    }

    private _runAction(id: OnboardingStepId): void {
        const handler = STEP_HANDLERS[id];
        if (!handler) return;
        let ok: boolean | void = true;
        try {
            ok = this.options[handler]();
        } catch {
            ok = false;
        }
        if (ok === false) return;
        this.completeStep(id, true);
    }

    private _stepsHtml(): string {
        return ONBOARDING_STEPS.map((step, index) => {
            const done = !!this.state.steps[step.id];
            return `<div class="desk-onboarding-step${done ? ' done' : ''}" data-onboarding-step="${step.id}">
  <button type="button" class="desk-onboarding-check${done ? ' on' : ''}" data-onboarding-toggle="${step.id}" aria-pressed="${done ? 'true' : 'false'}" title="${done ? '标记为未完成' : '标记为已完成'}">${done ? '✓' : ''}</button>
  <div class="desk-onboarding-copy">
    <div class="desk-onboarding-step-title">${index + 1}. ${step.title}${done ? ' <span class="desk-onboarding-done-tag">已完成</span>' : ''}</div>
    <div class="desk-onboarding-step-desc">${step.desc}</div>
  </div>
  <button type="button" class="desk-onboarding-action" data-onboarding-action="${step.id}">${done ? '再次打开' : step.actionLabel}</button>
</div>`;
        }).join('');
    }

    render(): void {
        const visible = onboardingVisible(this.state);
        this.element.style.display = visible ? '' : 'none';
        if (!visible) {
            this.element.innerHTML = '';
            return;
        }
        const done = onboardingDoneCount(this.state);
        this.element.innerHTML = `<div class="desk-onboarding-head">
  <div>
    <div class="desk-onboarding-eyebrow">QUICK START · 3 STEPS</div>
    <div class="desk-onboarding-title">3 步快速上手 minibt desk</div>
  </div>
  <span class="desk-onboarding-progress">${done}/${ONBOARDING_STEPS.length}</span>
</div>
<div class="desk-onboarding-lead">无需登录：先用自带合成行情体验看盘、回测与 PI 助手；可随时跳过。</div>
${this.hint ? `<div class="desk-onboarding-hint">${this.hint}</div>` : ''}
<div class="desk-onboarding-steps">${this._stepsHtml()}</div>
<div class="desk-onboarding-foot">
  <span class="desk-onboarding-muted">可在 设置 → 个性化 重新打开</span>
  <button type="button" class="desk-onboarding-skip" data-onboarding-skip>跳过引导</button>
</div>`;
    }
}
