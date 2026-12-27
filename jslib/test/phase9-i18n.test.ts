/**
 * Phase 9：后端界面消息英文化（PHASE9_EN / i18nKey + params + text / 嵌套模板）
 * 词典完整性、结构化字段渲染、旧消息兜底、多段提示拆分、词典懒加载接线 ✓
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { translateUiText } from '../src/desk/ui-i18n';
import { PHASE9_EN } from '../src/desk/i18n/phase9-dict';
import { backendText, backendTitle, backendTranslateText } from '../src/desk/i18n/backend-i18n';
import { ensurePhase9EnDict } from '../src/desk/phase9-en-loader';

const CJK = /[\u4e00-\u9fff]/;
const SRC = resolve(__dirname, '..', 'src');

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(rel: string): string {
    return readFileSync(resolve(SRC, rel), 'utf8');
}

let unregister: () => void = () => { /* noop */ };

beforeEach(() => {
    unregister = registerUiEnBundle(PHASE9_EN);
});

afterEach(() => {
    unregister();
    setAppLanguage('zh');
});

describe('Phase 9：PHASE9_EN 词典完整性 ✓', () => {
    it('词条非空、英文无中文残留、占位符与 key 一致', () => {
        const entries = Object.entries(PHASE9_EN);
        expect(entries.length).toBeGreaterThan(600);
        const issues: string[] = [];
        for (const [key, value] of entries) {
            if (!value.trim()) issues.push(`empty: ${key}`);
            if (CJK.test(value)) {
                issues.push(`CJK leak: ${JSON.stringify(key)} → ${JSON.stringify(value)}`);
            }
            if (placeholders(key).join(',') !== placeholders(value).join(',')) {
                issues.push(`placeholders: ${JSON.stringify(key)} → ${JSON.stringify(value)}`);
            }
        }
        expect(issues).toEqual([]);
    });

    it('关键流程文案与模板均有英文', () => {
        const samples = [
            '下单失败：{v1}', '风控拒单：{v1}', '撤单失败：{v1}', '交易未启用',
            '天勤登录失败：{v1}（密码错误 / 账号在别处登录 / 网络 / tqsdk 是否安装 ✓）',
            '交易风控熔断：{v1}。处理完问题后执行 `risk_reset` 解除。',
            '连续拒单 {v1} 次（阈值 {v2}）：{v3}',
            '回放下单失败：{v1}', '策略已保存：{v1}', '交易日历已更新',
            '{v1} 重连失败：{v2}',
        ];
        for (const sample of samples) {
            expect(PHASE9_EN[sample], sample).toBeTruthy();
        }
    });
});

describe('Phase 9：后端补丁统一渲染 ✓', () => {
    it('英文界面优先使用 i18nKey + params，中文界面保留中文 text', () => {
        const patch = {
            text: '下单失败：timeout',
            i18nKey: '下单失败：{v1}',
            params: { v1: 'timeout' },
        };
        setAppLanguage('zh');
        expect(backendText(patch, 'text')).toBe('下单失败：timeout');
        setAppLanguage('en');
        expect(backendText(patch, 'text')).toBe('Order failed: timeout');
    });

    it('旧后端消息（只有 text）走 translateUiText 模板兜底', () => {
        setAppLanguage('en');
        expect(backendText({ text: '下单失败：timeout' }, 'text'))
            .toBe('Order failed: timeout');
        expect(backendText({ message: '连续拒单 3 次（阈值 5）', type: 'alert' }, 'message'))
            .toBe('3 consecutive rejections (threshold 5)');
    });

    it('嵌套原因参数与多段「；」提示可翻译', () => {
        setAppLanguage('en');
        expect(backendTranslateText('风控拒单：连续拒单 3 次（阈值 3）：券商拒单'))
            .toBe('Order rejected by risk control: 3 consecutive rejections (threshold 3): 券商拒单');
        expect(backendTranslateText(
            '确认 FutuOpenD 已启动并登录，端口默认 11111；网关端口要是数字 ✓'))
            .toBe('Confirm FutuOpenD is running and signed in; the default port is 11111; Gateway port must be a number ✓');
    });

    it('alert 标题与消息使用结构化字段', () => {
        setAppLanguage('en');
        const patch = {
            title: '提示',
            message: '风控拒单：连续拒单 2 次（阈值 2）',
            i18nKey: '风控拒单：{v1}',
            params: { v1: '连续拒单 2 次（阈值 2）' },
            titleI18nKey: '提示',
            titleParams: {},
        };
        expect(backendTitle(patch, '提示')).toBe('Notice');
        expect(backendText(patch, 'message'))
            .toBe('Order rejected by risk control: 2 consecutive rejections (threshold 2)');
    });
});

describe('Phase 9：词典懒加载与接线 ✓', () => {
    it('中文界面不发起 phase9 bundle 请求', async () => {
        setAppLanguage('zh');
        await expect(ensurePhase9EnDict()).resolves.toBeNull();
    });

    it('bundle / loader / 启动预加载接线完整', () => {
        const bundle = readSource('desk/phase9-en-bundle.ts');
        const loader = readSource('desk/phase9-en-loader.ts');
        const index = readSource('desk/index.ts');
        const app = readSource('desk/app.ts');
        const rollup = readFileSync(resolve(__dirname, '..', 'rollup.config.mjs'), 'utf8');
        expect(bundle).toContain('registerUiEnBundle(PHASE9_EN)');
        expect(bundle).toContain('DeskPhase9En');
        expect(loader).toContain("loadPageBundle<Phase9EnBundle>(\n            'phase9-en', 'desk-phase9-en.js', 'DeskPhase9En')");
        expect(index).toContain('ensurePhase9EnDict()');
        expect(app).toContain("from './i18n/backend-i18n';");
        expect(app).toContain("case 'toast'");
        expect(app).toContain("this._applyServerStatusPatch(this.serverStatusPatch)");
        expect(rollup).toContain("input: 'src/desk/phase9-en-bundle.ts'");
    });
});