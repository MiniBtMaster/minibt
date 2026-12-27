/**
 * Phase 2：应用外壳 / 工作台 / 引导 / 分享报告 / 登录框 / 首页中英双语覆盖 ✓
 *
 * 覆盖：
 *  - 新增词典（APP / HOME / LOGIN / WORKSPACE / ONBOARDING）无中文残留、占位符一致；
 *  - 通过 `translateUiText` 走真实 DOM 翻译层，en 全部产出英文，zh 保持中文；
 *  - 源码接线：原生 window.confirm 已替换为 uiConfirm、各模块注册词典、
 *    分享报告跟随应用语言、首页布局名用 data-i18n-skip 保护用户数据。
 */
import { beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { setAppLanguage } from '../src/desk/app-language';
import { registerI18nBundle, translateUiText } from '../src/desk/ui-i18n';
import { APP_EN, appT } from '../src/desk/i18n/app-dict';
import { setLazyEnDict } from '../src/desk/i18n/en-dict-global';
import { HOME_EN, homeT } from '../src/desk/i18n/home-dict';
import { LOGIN_EN, loginT } from '../src/desk/i18n/login-dict';
import { WORKSPACE_EN } from '../src/desk/i18n/workspace-dict';
import { ONBOARDING_EN } from '../src/desk/i18n/onboarding-dict';

const CJK = /[\u4e00-\u9fff]/;
const ROOT = resolve(__dirname, '..', 'src', 'desk');

const DICTS: Array<{ name: string; dict: Record<string, string> }> = [
    { name: 'APP_EN', dict: APP_EN },
    { name: 'HOME_EN', dict: HOME_EN },
    { name: 'LOGIN_EN', dict: LOGIN_EN },
    { name: 'WORKSPACE_EN', dict: WORKSPACE_EN },
    { name: 'ONBOARDING_EN', dict: ONBOARDING_EN },
];

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(name: string): string {
    return readFileSync(resolve(ROOT, name), 'utf8');
}

describe('Phase 2：词典完整性与英文质量 ✓', () => {
    it('所有新增词典 en 值非空、无中文残留、占位符与 key 一致', () => {
        const issues: string[] = [];
        for (const { name, dict } of DICTS) {
            for (const [key, value] of Object.entries(dict)) {
                if (!value.trim()) issues.push(`${name} empty: ${key}`);
                if (CJK.test(value)) {
                    issues.push(`${name} CJK leak: ${JSON.stringify(key)} → ${JSON.stringify(value)}`);
                }
                const a = placeholders(key).join(',');
                const b = placeholders(value).join(',');
                if (a !== b) {
                    issues.push(`${name} placeholders: ${JSON.stringify(key)} [${a}] → [${b}]`);
                }
            }
        }
        expect(issues).toEqual([]);
    });

    it('en：经 translateUiText 后词典中的静态文案全部变为英文，zh 保持中文', () => {
        registerI18nBundle(APP_EN);
        registerI18nBundle(HOME_EN);
        registerI18nBundle(LOGIN_EN);
        registerI18nBundle(WORKSPACE_EN);
        registerI18nBundle(ONBOARDING_EN);
        setAppLanguage('en');
        const untranslated: string[] = [];
        for (const { name, dict } of DICTS) {
            for (const key of Object.keys(dict)) {
                if (key.includes('{')) continue;
                const out = translateUiText(key);
                if (out === key || CJK.test(out)) {
                    untranslated.push(`${name}: ${JSON.stringify(key)} → ${JSON.stringify(out)}`);
                }
            }
        }
        expect(untranslated).toEqual([]);
        setAppLanguage('zh');
        expect(translateUiText('布局')).toBe('布局');
        expect(translateUiText('本地图表')).toBe('本地图表');
        expect(translateUiText('还没有本地图表布局')).toBe('还没有本地图表布局');
    });

    it('辅助函数：appT / homeT / loginT 按当前语言填充占位符', () => {
        // 外壳 / 首页词典改为懒加载 chunk 注入共享全局 → 测试里手工注入 ✓
        setLazyEnDict('app', APP_EN);
        setLazyEnDict('home', HOME_EN);
        setAppLanguage('en');
        expect(appT('模块命令「{label}」不在安全白名单，确定执行？', { label: 'demo' }))
            .toContain('demo');
        expect(appT('模块命令「{label}」不在安全白名单，确定执行？', { label: 'demo' }))
            .not.toMatch(CJK);
        expect(homeT('已删除分组「{name}」', { name: 'demo' }))
            .toBe('Deleted group "demo"');
        expect(loginT('还缺：')).not.toMatch(CJK);
        setAppLanguage('zh');
        expect(appT('模块命令「{label}」不在安全白名单，确定执行？', { label: 'demo' }))
            .toBe('模块命令「demo」不在安全白名单，确定执行？');
        expect(homeT('已删除分组「{name}」', { name: '测试' }))
            .toBe('已删除分组「测试」');
        expect(loginT('还缺：')).toBe('还缺：');
        setLazyEnDict('app', {});
        setLazyEnDict('home', {});
    });
});

describe('Phase 2：页面与模块接线 ✓', () => {
    let previousLang: string | undefined;
    beforeEach(() => {
        previousLang = (globalThis as any).__deskI18nState?.lang;
    });

    it('app.ts：原生 confirm 全部替换为 uiConfirm，并注册 APP_EN', () => {
        const app = readSource('app.ts');
        expect(app).not.toMatch(/window\.confirm\(/);
        expect(app).toContain('uiConfirm(');
        // ★ APP_EN 注册已拆到懒加载包 `desk-app-en.js`（仅英文界面启动时预拉）
        const enBundle = readSource('app-en-bundle.ts');
        expect(enBundle).toContain('registerUiEnBundle(APP_EN)');
        expect(enBundle).toContain("setLazyEnDict('app', APP_EN)");
        expect(app).toContain("from './app-en-loader'");
        expect(app).toContain('ensureAppEnDict');
        // 保留既有 Python 源码断言的 token
        for (const token of [
            '有未保存的工作区修改', '还没有保存到工作区',
            '将断开当前账户并重新订阅，确认？', '_executeAlertOrder',
        ]) {
            expect(app).toContain(token);
        }
    });

    it('登录框 / 首页 / 工作台 / 引导 均注册词典并清理原生 confirm', () => {
        const login = readSource('login-dialog.ts');
        expect(login).toContain('registerUiEnBundle(LOGIN_EN)');
        expect(login).toContain('loginT(');
        expect(login).not.toMatch(/window\.confirm\(/);

        const home = readSource('home-page.ts');
        // ★ 首页 / 工作区词典已拆到懒加载包 `desk-aux-en.js` ✓
        const auxEn = readSource('aux-en-bundle.ts');
        expect(auxEn).toContain('registerUiEnBundle(HOME_EN)');
        expect(auxEn).toContain("setLazyEnDict('home', HOME_EN)");
        expect(auxEn).toContain('registerUiEnBundle(WORKSPACE_EN)');
        expect(auxEn).toContain("setLazyEnDict('workspace', WORKSPACE_EN)");
        expect(home).not.toContain('registerUiEnBundle(HOME_EN)');
        expect(home).toContain('homeT(');
        expect(home).toContain('data-i18n-skip="1"');
        expect(home).toContain('refreshForLanguage()');
        expect(readSource('app.ts')).toContain('this.home?.refreshForLanguage?.()');
        expect(home).not.toMatch(/window\.confirm\(/);

        const workspace = readSource('workspace-pages.ts');
        expect(workspace).not.toContain('registerUiEnBundle(WORKSPACE_EN)');
        expect(workspace).toContain("getLazyEnDict('workspace')");
        expect(workspace).toContain('workspaceText(');

        const onboarding = readSource('onboarding.ts');
        expect(onboarding).toContain('export class OnboardingCard');
        // 18 期：ONBOARDING_EN 随懒加载 chunk 一起注册（app.ts 加载后登记） ✓
        expect(readSource('onboarding-bundle.ts')).toContain('ONBOARDING_EN');
        expect(readSource('app.ts'))
            .toContain('registerI18nBundle(bundle.ONBOARDING_EN)');

        const share = readSource('share-report.ts');
        expect(share).toContain('getAppLanguage()');

        const dialogs = readSource('ui-dialogs.ts');
        expect(dialogs).toContain('translateUiText(');
        const i18n = readSource('ui-i18n.ts');
        expect(i18n).toContain("core.replace(/\\s+/g, ' ')");
    });

    it('共享脚本相互隔离：各 bundle 入口不会被词典强塞进核心', () => {
        // 词典只在对应页面模块加载时注册；app.ts 仅带 APP_EN，
        // 首页 / 登录 / 工作台词典仍留在各自 bundle（aux / overlays）内。
        const app = readSource('app.ts');
        expect(app).not.toContain('HOME_EN');
        expect(app).not.toContain('LOGIN_EN');
        expect(app).not.toContain('WORKSPACE_EN');
        const home = readSource('home-page.ts');
        expect(home).not.toContain('LOGIN_EN');
    });
});