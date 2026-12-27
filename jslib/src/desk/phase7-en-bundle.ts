/**
 * Phase 7 English dictionary (lazy chunk `desk-phase7-en.js`) ✓
 *
 * Covers Strategy Lab (`lab-page.ts`), strategy backtest/optimization page
 * (`strategy-lab-page.ts`) and suite pages (`suite-pages.ts`). Only loaded when
 * the app language is English and one of those pages is opened (or when the
 * user switches to English at runtime); registering triggers a DOM re-scan.
 */
import { PHASE7_EN, setPhase7EnDict } from './i18n/phase7-dict';
import { registerUiEnBundle } from './ui-i18n-client';

setPhase7EnDict(PHASE7_EN);
registerUiEnBundle(PHASE7_EN);

const bundle = { PHASE7_EN };

(window as unknown as { DeskPhase7En?: typeof bundle }).DeskPhase7En = bundle;