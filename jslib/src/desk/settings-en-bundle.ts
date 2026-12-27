/**
 * 设置页英文词典（懒加载 chunk `desk-settings-en.js`）✓
 *
 * `SETTINGS_EN` ~800 条（gzip ~22KB）：中文界面用不到，却一直跟着
 * `desk-settings.js` / `desk-settings-pages.js` / `desk-settings-panels.js`
 * 三个 chunk 各复制一份 ✓ 现在拆成本 chunk：
 *
 *  - 英文界面：打开设置页前由 `app.ts`（`ensureSettingsEnDict`）加载 ✓
 *  - 中文界面：永不下载 ✓
 */
import { SETTINGS_EN } from './i18n/settings-dict';
import { setLazyEnDict } from './i18n/en-dict-global';
import { registerUiEnBundle } from './ui-i18n-client';

setLazyEnDict('settings', SETTINGS_EN);
registerUiEnBundle(SETTINGS_EN);

const bundle = { SETTINGS_EN };

(window as unknown as { DeskSettingsEn?: typeof bundle }).DeskSettingsEn =
    bundle;
