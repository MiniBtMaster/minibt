/**
 * Phase 9 English dictionary (lazy chunk `desk-phase9-en.js`) ✓
 *
 * Backend message translations (toast / status / alert / login / rows loading /
 * menu + key trading / risk / login / strategy / lab / export flows).
 * Loaded only when the app language is English; registers into the shared UI
 * bundle registry so `translateUiText` and `backend-i18n.ts` can resolve both
 * structured `i18nKey + params` messages and legacy plain-text patches.
 */
import { PHASE9_EN } from './i18n/phase9-dict';
import { PHASE10_EN } from './i18n/phase10-dict';
import { registerUiEnBundle } from './ui-i18n-client';

registerUiEnBundle(PHASE9_EN);
registerUiEnBundle(PHASE10_EN);

const bundle = { PHASE9_EN, PHASE10_EN };

(window as unknown as { DeskPhase9En?: typeof bundle }).DeskPhase9En = bundle;