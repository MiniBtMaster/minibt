/**
 * 首页 + 工作区英文词典（懒加载 chunk `desk-aux-en.js`）✓
 *
 * `HOME_EN`（~5.5KB gzip）+ `WORKSPACE_EN`（~3KB gzip）原本内联在
 * `desk-aux.js`（HomePage / AlertCenterPage / ReplayLabPage / WorkspacePage）；
 * 中文界面用不到 → 拆出为单独的英文 chunk：
 *
 *  - 英文界面：`app.ts` 加载 `desk-aux.js` 前先 `ensureAuxEnDict()` ✓
 *  - 中文界面：永不下载（`desk-aux.js` 减重 ~8.5KB gzip ✓）
 */
import { HOME_EN } from './i18n/home-dict';
import { WORKSPACE_EN } from './i18n/workspace-dict';
import { setLazyEnDict } from './i18n/en-dict-global';
import { registerUiEnBundle } from './ui-i18n-client';

setLazyEnDict('home', HOME_EN);
setLazyEnDict('workspace', WORKSPACE_EN);
registerUiEnBundle(HOME_EN);
registerUiEnBundle(WORKSPACE_EN);

const bundle = { HOME_EN, WORKSPACE_EN };

(window as unknown as { DeskAuxEn?: typeof bundle }).DeskAuxEn = bundle;
