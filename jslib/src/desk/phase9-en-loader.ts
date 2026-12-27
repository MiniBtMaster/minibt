/** Lazy loader for the Phase 9 English dictionary chunk (`desk-phase9-en.js`). */
import { getAppLanguage } from './app-language';
import { loadPageBundle } from './lazy-page';

export interface Phase9EnBundle {
    PHASE9_EN: Record<string, string>;
    PHASE10_EN?: Record<string, string>;
}

let enDictionary: Promise<Phase9EnBundle | null> | null = null;

/**
 * Loads the backend-message dictionary only in English mode and caches the
 * promise. Chinese mode resolves `null` immediately (no extra request).
 */
export function ensurePhase9EnDict(): Promise<Phase9EnBundle | null> {
    if (getAppLanguage() !== 'en') return Promise.resolve(null);
    if (!enDictionary) {
        enDictionary = loadPageBundle<Phase9EnBundle>(
            'phase9-en', 'desk-phase9-en.js', 'DeskPhase9En')
            .catch((error) => {
                enDictionary = null;
                console.warn('[desk] Phase 9 English dictionary failed to load', error);
                return null;
            });
    }
    return enDictionary;
}

/** Test helper: clear cached load promise (not used at runtime). */
export function resetPhase9EnDictLoader(): void {
    enDictionary = null;
}