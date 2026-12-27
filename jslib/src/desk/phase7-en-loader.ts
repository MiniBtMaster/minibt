/** Lazy loader for the Phase 7 English dictionary chunk (`desk-phase7-en.js`). */
import { getAppLanguage } from './app-language';
import { loadPageBundle } from './lazy-page';

export interface Phase7EnBundle {
    PHASE7_EN: Record<string, string>;
}

let enDictionary: Promise<Phase7EnBundle | null> | null = null;

/**
 * Loads the Phase 7 dictionary only in English mode and caches the promise.
 * Chinese mode resolves `null` immediately (no extra request).
 * Once loaded, `registerUiEnBundle` refreshes the DOM translation layer.
 */
export function ensurePhase7EnDict(): Promise<Phase7EnBundle | null> {
    if (getAppLanguage() !== 'en') return Promise.resolve(null);
    if (!enDictionary) {
        enDictionary = loadPageBundle<Phase7EnBundle>(
            'phase7-en', 'desk-phase7-en.js', 'DeskPhase7En')
            .catch((error) => {
                enDictionary = null;
                console.warn('[desk] Phase 7 English dictionary failed to load', error);
                return null;
            });
    }
    return enDictionary;
}