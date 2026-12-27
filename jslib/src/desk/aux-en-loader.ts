/**
 * 首页 / 工作区英文词典按需加载（`desk-aux-en.js`）✓
 *
 * 中文界面直接 resolve（零请求）；英文界面在打开 `desk-aux.js` 前 await ✓
 */
import { getAppLanguage } from './app-language';
import { cachedPageBundle, loadPageBundle } from './lazy-page';

export interface AuxEnBundle {
    HOME_EN: Record<string, string>;
    WORKSPACE_EN: Record<string, string>;
}

const GLOBAL_NAME = 'DeskAuxEn';
const FILE = 'desk-aux-en.js';

export function ensureAuxEnDict(): Promise<void> {
    if (getAppLanguage() !== 'en') return Promise.resolve();
    if (cachedPageBundle<AuxEnBundle>(GLOBAL_NAME)) return Promise.resolve();
    return loadPageBundle<AuxEnBundle>('aux-en', FILE, GLOBAL_NAME)
        .then(() => undefined)
        .catch((error) => {
            console.warn('[desk] 首页 / 工作区英文词典加载失败', error);
        });
}
