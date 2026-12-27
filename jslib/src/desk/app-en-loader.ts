/**
 * 应用外壳英文词典按需加载（`desk-app-en.js`）✓
 *
 * 中文界面直接 resolve（零请求）；英文界面在 `index.ts` 启动时 await，
 * 保证外壳首帧（顶栏 / 菜单 / toast）文案正确 ✓
 */
import { getAppLanguage } from './app-language';
import { cachedPageBundle, loadPageBundle } from './lazy-page';

export interface AppEnBundle {
    APP_EN: Record<string, string>;
}

const GLOBAL_NAME = 'DeskAppEn';
const FILE = 'desk-app-en.js';

export function ensureAppEnDict(): Promise<void> {
    if (getAppLanguage() !== 'en') return Promise.resolve();
    if (cachedPageBundle<AppEnBundle>(GLOBAL_NAME)) return Promise.resolve();
    return loadPageBundle<AppEnBundle>('app-en', FILE, GLOBAL_NAME)
        .then(() => undefined)
        .catch((error) => {
            console.warn('[desk] 外壳英文词典加载失败', error);
        });
}
