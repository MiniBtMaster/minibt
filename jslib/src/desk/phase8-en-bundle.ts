/**
 * Phase 8 English dictionary (lazy chunk `desk-phase8-en.js`) ✓
 *
 * Covers the news center (`info-page.ts`), symbol info (`symbol-info.ts`),
 * run logs (`log-page.ts`), workspace / alerts (`workspace-pages.ts`),
 * command palette (`command-palette.ts`), PI assistant UI (`pi-*.ts`) and
 * share report (`share-report.ts`). Only loaded when the app language is
 * English and one of those pages/overlays is opened (or when the user switches
 * to English at runtime); registering triggers a DOM re-scan.
 */
import { PHASE8_EN, setPhase8EnDict } from './i18n/phase8-dict';
import { registerUiEnBundle } from './ui-i18n-client';

setPhase8EnDict(PHASE8_EN);
registerUiEnBundle(PHASE8_EN);

const bundle = { PHASE8_EN };

(window as unknown as { DeskPhase8En?: typeof bundle }).DeskPhase8En = bundle;