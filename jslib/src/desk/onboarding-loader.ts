/** 首次进入 3 步任务卡按需加载：desk-onboarding.js ✓ */
import { loadPageBundle } from './lazy-page';

export interface OnboardingBundle {
    OnboardingCard: typeof import('./onboarding').OnboardingCard;
    ONBOARDING_EN:
        typeof import('./i18n/onboarding-dict').ONBOARDING_EN;
}

export function loadOnboardingBundle(): Promise<OnboardingBundle> {
    return loadPageBundle<OnboardingBundle>(
        'onboarding', 'desk-onboarding.js', 'DeskOnboardingBundle');
}
