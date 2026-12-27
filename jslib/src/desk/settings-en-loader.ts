/**
 * 设置页英文词典按需加载（`desk-settings-en.js`）✓
 *
 * 中文界面立即 resolve（零请求）；英文界面在打开设置页前 await，
 * 避免设置页首帧（及已加载过的设置页在切换语言后）文案还是中文 ✓
 */
import { getAppLanguage } from './app-language';
import { cachedPageBundle, loadPageBundle } from './lazy-page';

export interface SettingsEnBundle {
    SETTINGS_EN: Record<string, string>;
}

const GLOBAL_NAME = 'DeskSettingsEn';
const FILE = 'desk-settings-en.js';

export function ensureSettingsEnDict(): Promise<void> {
    if (getAppLanguage() !== 'en') return Promise.resolve();
    if (cachedPageBundle<SettingsEnBundle>(GLOBAL_NAME)) {
        return Promise.resolve();
    }
    return loadPageBundle<SettingsEnBundle>(
        'settings-en', FILE, GLOBAL_NAME)
        .then(() => undefined)
        .catch((error) => {
            console.warn('[desk] 设置页英文词典加载失败', error);
        });
}
