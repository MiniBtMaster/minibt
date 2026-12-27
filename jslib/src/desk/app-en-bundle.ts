/**
 * 应用外壳英文词典（懒加载 chunk `desk-app-en.js`）✓
 *
 * `APP_EN`（顶栏 / 菜单 / 命令面板 / toast 等 ~200 条，gzip ~8.6KB）是最后
 * 一块留在首屏 `desk.js` 的大词典；中文界面用不到 → 拆出：
 *
 *  - 英文界面：`index.ts` 启动时预拉（`ensureAppEnDict`）✓
 *  - 中文界面：永不下载 ✓
 *  - 运行中切到英文：`app.ts` 调 `ensureAppEnDict()` ✓
 */
import { APP_EN } from './i18n/app-dict';
import { setLazyEnDict } from './i18n/en-dict-global';
import { registerUiEnBundle } from './ui-i18n-client';

setLazyEnDict('app', APP_EN);
registerUiEnBundle(APP_EN);

const bundle = { APP_EN };

(window as unknown as { DeskAppEn?: typeof bundle }).DeskAppEn = bundle;
