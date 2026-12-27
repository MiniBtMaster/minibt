import { beforeEach, describe, expect, it } from 'vitest';
import { installDom, StubElement } from './dom';
import {
    ONBOARDING_STORAGE_KEY, OnboardingCard, ONBOARDING_STEPS,
    freshOnboardingState, isOnboardingComplete, mergeOnboardingStates,
    normalizeOnboardingState, onboardingDoneCount, onboardingVisible,
    parseOnboardingState, resetOnboardingState,
} from '../src/desk/onboarding';

function storage(): Storage {
    return (globalThis as any).window.localStorage as Storage;
}

function makeCard(over: Record<string, any> = {}) {
    const persisted: any[] = [];
    const notices: any[] = [];
    const calls: Record<string, number> = {
        sample: 0, backtest: 0, ai: 0,
    };
    const card = new OnboardingCard({
        onOpenSample: () => { calls.sample += 1; return true; },
        onRunBacktest: () => { calls.backtest += 1; return true; },
        onOpenPi: () => { calls.ai += 1; return true; },
        onPersist: (state) => persisted.push(state),
        onNotify: (notice) => notices.push(notice),
        ...over,
    });
    return { card, persisted, notices, calls };
}

beforeEach(() => {
    installDom();
});

describe('首次进入 3 步任务卡（G1）', () => {
    it('首次进入显示任务卡（3 步 + 可跳过）', () => {
        const { card } = makeCard();
        expect(ONBOARDING_STEPS.map((step) => step.id))
            .toEqual(['sample', 'backtest', 'ai']);
        expect(card.visible).toBe(true);
        expect(card.element.dataset.onboarding).toBe('card');
        expect(card.element.innerHTML).toContain('3 步快速上手 minibt desk');
        expect(card.element.innerHTML).toContain('打开示例数据');
        expect(card.element.innerHTML).toContain('运行示例回测');
        expect(card.element.innerHTML).toContain('跳过引导');
        expect(card.element.innerHTML).toContain('0/3');
        expect(card.element.style.display).toBe('');
    });

    it('每步可单独完成 / 取消，并双层持久化 + 成功提示', () => {
        const { card, persisted, notices } = makeCard();
        expect(card.completeStep('sample')).toBe(true);
        expect(card.snapshot.steps.sample).toBe(true);
        expect(card.snapshot.steps.backtest).toBe(false);
        expect(onboardingDoneCount(card.snapshot)).toBe(1);
        expect(JSON.parse(storage().getItem(ONBOARDING_STORAGE_KEY) || '{}')
            .steps.sample).toBe(true);
        expect(persisted).toHaveLength(1);
        expect(persisted[0].steps.sample).toBe(true);
        expect(notices[0].level).toBe('success');
        expect(notices[0].text).toContain('打开示例数据');
        expect(card.element.innerHTML).toContain('已记录完成：打开示例数据');
        expect(card.element.innerHTML).toContain('1/3');
        // 重复完成不重复提示 / 不重复持久化
        expect(card.completeStep('sample')).toBe(false);
        expect(persisted).toHaveLength(1);
        expect(notices).toHaveLength(1);
        // 取消勾选 → 重新可见、completed=false
        card.setStep('sample', false);
        expect(card.snapshot.steps.sample).toBe(false);
        expect(card.visible).toBe(true);
        expect(notices).toHaveLength(1);
    });

    it('点击步骤动作后自动标记完成；动作返回 false 不标记', () => {
        const { card, calls } = makeCard({
            onRunBacktest: () => { calls.backtest += 1; return false; },
        });
        const target = {
            dataset: { onboardingAction: 'sample' },
            parentNode: card.element,
        };
        (card.element as any).dispatch('click', { target });
        expect(calls.sample).toBe(1);
        expect(card.snapshot.steps.sample).toBe(true);
        const failTarget = {
            dataset: { onboardingAction: 'backtest' },
            parentNode: card.element,
        };
        (card.element as any).dispatch('click', { target: failTarget });
        expect(calls.backtest).toBe(1);
        expect(card.snapshot.steps.backtest).toBe(false);
    });

    it('跳过持久化，刷新后不再显示', () => {
        const { card, persisted, notices } = makeCard();
        card.skip();
        expect(card.snapshot.skipped).toBe(true);
        expect(card.visible).toBe(false);
        expect(card.element.style.display).toBe('none');
        expect(JSON.parse(storage().getItem(ONBOARDING_STORAGE_KEY) || '{}')
            .skipped).toBe(true);
        expect(persisted.at(-1).skipped).toBe(true);
        expect(notices.at(-1).level).toBe('info');
        expect(notices.at(-1).text).toContain('跳过');
        // 模拟刷新（新实例读 localStorage）
        const next = makeCard().card;
        expect(next.visible).toBe(false);
        expect(next.element.style.display).toBe('none');
    });

    it('3 步全部完成后隐藏且不再显示；可选 Star 提示只出现一次', () => {
        const { card, notices } = makeCard();
        card.completeStep('sample');
        card.completeStep('backtest');
        card.completeStep('ai');
        expect(isOnboardingComplete(card.snapshot)).toBe(true);
        expect(card.snapshot.completed).toBe(true);
        expect(card.visible).toBe(false);
        expect(card.element.style.display).toBe('none');
        const last = notices.at(-1);
        expect(last.level).toBe('success');
        expect(last.text).toContain('3 步任务全部完成');
        expect(last.offerStar).toBe(true);
        expect(card.snapshot.starHintShown).toBe(true);
        // 新实例读取完成状态 → 不显示
        const again = makeCard();
        expect(again.card.visible).toBe(false);
        // 取消一步后再完成，Star 提示不再重复
        again.card.setStep('ai', false);
        again.card.completeStep('ai');
        const doneNotice = again.notices.at(-1);
        expect(doneNotice.text).toContain('3 步任务全部完成');
        expect(doneNotice.offerStar).toBe(false);
    });

    it('重置后重新显示任务卡（设置页入口调用）', () => {
        const { card, persisted } = makeCard();
        card.skip();
        expect(card.visible).toBe(false);
        card.reset(123456);
        expect(card.visible).toBe(true);
        expect(card.element.style.display).toBe('');
        expect(card.snapshot.skipped).toBe(false);
        expect(card.snapshot.completed).toBe(false);
        expect(card.snapshot.reset_at).toBe(123456);
        expect(card.element.innerHTML).toContain('已重新打开');
        expect(persisted.at(-1).reset_at).toBe(123456);
        const stored = JSON.parse(
            storage().getItem(ONBOARDING_STORAGE_KEY) || '{}');
        expect(stored.skipped).toBe(false);
        expect(stored.reset_at).toBe(123456);
    });

    it('localStorage 与后端状态按 updated_at 合并 / 同步', () => {
        const local = {
            ...freshOnboardingState(200),
            steps: { sample: true, backtest: false, ai: false },
        };
        const remote = {
            ...freshOnboardingState(100),
            skipped: true,
        };
        expect(mergeOnboardingStates(local, remote).updated_at).toBe(200);
        expect(mergeOnboardingStates(local, remote).skipped).toBe(false);
        expect(mergeOnboardingStates(remote, local).updated_at).toBe(200);
        expect(parseOnboardingState(null)).toBeNull();
        expect(parseOnboardingState({})).toBeNull();
        expect(normalizeOnboardingState({ skipped: true }).skipped).toBe(true);
        expect(resetOnboardingState(50).reset_at).toBe(50);
        expect(onboardingVisible(local)).toBe(true);
        expect(onboardingVisible({
            ...local, completed: true,
        })).toBe(false);

        const { card, persisted } = makeCard();
        // 本地更新更晚 → 保留本地并推给后端
        storage().setItem(ONBOARDING_STORAGE_KEY, JSON.stringify(local));
        card.syncFromBackend(remote);
        expect(card.snapshot.steps.sample).toBe(true);
        expect(persisted.length).toBeGreaterThan(0);
        // 后端更新更晚 → 采用后端
        const newer = {
            ...freshOnboardingState(300),
            skipped: true,
        };
        card.syncFromBackend(newer);
        expect(card.snapshot.skipped).toBe(true);
        expect(card.visible).toBe(false);
    });
});

describe('设置页重新显示任务卡入口', () => {
    it('点击「重新显示任务卡」写入 onboarding 重置状态', async () => {
        const { SettingsPage } = await import('../src/desk/settings-page');
        const picked: Array<[string, any]> = [];
        const toasts: Array<[string, string]> = [];
        const page = new SettingsPage({
            theme: 'dark', values: {},
            onSetting: (key, value) => picked.push([key, value]),
            onCommand: () => undefined,
            onToast: (level, text) => toasts.push([level, text]),
        });
        const body = (page as any).body as StubElement;
        const row = body.querySelectorAll('.desk-settings-row').find(
            (node) => node.textContent.includes('首次进入 3 步任务卡'));
        expect(row).toBeTruthy();
        const button = row!.querySelector('.desk-settings-btn');
        expect(button).toBeTruthy();
        button!.click();
        expect(picked).toHaveLength(1);
        expect(picked[0][0]).toBe('onboarding');
        expect(picked[0][1].skipped).toBe(false);
        expect(picked[0][1].completed).toBe(false);
        expect(picked[0][1].steps).toEqual({
            sample: false, backtest: false, ai: false,
        });
        expect(typeof picked[0][1].reset_at).toBe('number');
        expect(toasts.at(-1)?.[0]).toBe('success');
        expect(toasts.at(-1)?.[1]).toContain('重新显示');
    });
});
