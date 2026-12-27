/** Lazy loader for the Phase 8 English dictionary chunk (`desk-phase8-en.js`). */
import { getAppLanguage } from './app-language';
import { loadPageBundle } from './lazy-page';

export interface Phase8EnBundle {
    PHASE8_EN: Record<string, string>;
}

let enDictionary: Promise<Phase8EnBundle | null> | null = null;

/**
 * Loads the Phase 8 dictionary only in English mode and caches the promise.
 * Chinese mode resolves `null` immediately (no extra request).
 * Once loaded, `registerUiEnBundle` refreshes the DOM translation layer.
 */
export function ensurePhase8EnDict(): Promise<Phase8EnBundle | null> {
    if (getAppLanguage() !== 'en') return Promise.resolve(null);
    if (!enDictionary) {
        enDictionary = loadPageBundle<Phase8EnBundle>(
            'phase8-en', 'desk-phase8-en.js', 'DeskPhase8En')
            .catch((error) => {
                enDictionary = null;
                console.warn('[desk] Phase 8 English dictionary failed to load', error);
                return null;
            });
    }
    return enDictionary;
}