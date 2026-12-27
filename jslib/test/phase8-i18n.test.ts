/**
 * Phase 8：资讯中心 / 标的资讯 / 日志 / 工作台 / PI 助手 UI 中英双语
 * 词典完整性、DOM 模板翻译、数据隔离（SKIP）、原生弹窗接线、懒加载词典 ✓
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { isI18nSkipped, translateUiText } from '../src/desk/ui-i18n';
import { PHASE8_EN, setPhase8EnDict } from '../src/desk/i18n/phase8-dict';
import { p8T } from '../src/desk/i18n/phase8-i18n';
import { ensurePhase8EnDict } from '../src/desk/phase8-en-loader';

const CJK = /[\u4e00-\u9fff]/;
const SRC = resolve(__dirname, '..', 'src');

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(rel: string): string {
    return readFileSync(resolve(SRC, rel), 'utf8');
}

const INFO = readSource('desk/info-page.ts');
const SYMBOL = readSource('desk/symbol-info.ts');
const PI_CHAT = readSource('desk/pi-chat.ts');
const PI_PANEL = readSource('desk/pi-panel.ts');
const PI_SKILLS = readSource('desk/pi-skills.ts');
const PI_MODELS = readSource('desk/pi-models.ts');
const PI_LOADER = readSource('desk/pi-chat-loader.ts');
const OVERLAYS_LOADER = readSource('desk/overlays-loader.ts');
const APP = readSource('desk/app.ts');
const UI_I18N = readSource('desk/ui-i18n.ts');
const EN_BUNDLE = readSource('desk/phase8-en-bundle.ts');

function scripts(): any[] {
    return ((document.head as any).children as any[])
        .filter((node: any) => node.tagName === 'script');
}

beforeEach(() => {
    setPhase8EnDict({});
});

afterEach(() => {
    setAppLanguage('zh');
    setPhase8EnDict({});
});

describe('Phase 8：PHASE8_EN 词典完整性 ✓', () => {
    it('词条非空、无中文残留、占位符与 key 一致', () => {
        const keys = Object.keys(PHASE8_EN);
        expect(keys.length).toBeGreaterThan(700);
        const issues: string[] = [];
        for (const [key, value] of Object.entries(PHASE8_EN)) {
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

    it('资讯 / 标的 / 日志 / 工作台 / PI / 分享报告核心文案与复合模板均有英文', () => {
        const samples = [
            '快讯', '要闻', '日历',
            '（预期 {v1}）', '（前值 {v1}）', '最新：{v1}',
            '刷新失败：{v1}', '可以先用已缓存的内容，或稍后再点「刷新」。',
            '公告 / 财报 / 公司行动加载中…', '正文暂时取不到：{v1}',
            '清空全部 PI 用量统计？', '修改后重新发送：', '会话名称',
            '删除会话「{v1}」？（不会删磁盘上的其他东西）',
            '技能文件夹路径（含 SKILL.md）', '删除技能「{v1}」？',
            '正在加载 PI 对话…', 'PI 对话加载失败：{v1}',
            '{v1} 个模型', '· 已配置',
            '在输入框打 `/` 会浮出命令窗（↑↓ 选 / Enter 执行 / Esc 关闭）。',
            '用简单的话讲清楚。', '从 skills.sh 搜索（git clone 安装）',
            '撤销上次批量编辑{v1}', '显示 {v1} / {v2}',
            '还没有标的：先在图表里打开一个合约 / 本地数据集，再从右键「资讯 / 财务…」进来 ✓',
            '本地图表可以多开：一个页面放一个策略， 页面依次叫「本地图表1」「本地图表2」…',
            '{v1} · 双击看大图', '（未配置 Key）',
        ];
        for (const s of samples) {
            expect(Object.prototype.hasOwnProperty.call(PHASE8_EN, s), s).toBe(true);
        }
    });
});

describe('Phase 8：DOM 翻译层 / p8T 与数据隔离 ✓', () => {
    it('注册后翻译静态词条、模板与复合拼接句子；zh 原样输出', () => {
        registerUiEnBundle(PHASE8_EN);
        setPhase8EnDict(PHASE8_EN);
        setAppLanguage('en');
        expect(translateUiText('快讯')).toBe('Flash');
        expect(translateUiText('最新：2026-12-25')).toBe('Latest: 2026-12-25');
        expect(translateUiText('（预期 3.2%）')).toBe('(forecast 3.2%)');
        expect(translateUiText('3 个模型')).toBe('3 models');
        expect(translateUiText('删除技能「my-skill」？')).toBe('Delete skill “my-skill”?');
        setAppLanguage('zh');
        expect(translateUiText('快讯')).toBe('快讯');
        expect(translateUiText('3 个模型')).toBe('3 个模型');
    });

    it('p8T 走共享翻译钩子、支持 {vN} 参数；中文模式安全回退原文', () => {
        registerUiEnBundle(PHASE8_EN);
        setAppLanguage('en');
        expect(p8T('正在加载 PI 对话…')).toBe('Loading PI chat…');
        expect(p8T('（预期 {v1}）', { v1: '3.2%' })).toBe('(forecast 3.2%)');
        expect(p8T('PI 对话加载失败：{v1}', { v1: 'timeout' }))
            .toBe('Failed to load PI chat: timeout');
        setAppLanguage('zh');
        expect(p8T('正在加载 PI 对话…')).toBe('正在加载 PI 对话…');
        expect(p8T('（预期 {v1}）', { v1: '3.2%' })).toBe('（预期 3.2%）');
    });

    it('SKIP 守卫：PI 正文 / 工具输出 / 新闻 / 日历 / 外部数据不译；代码块复制按钮例外可译', () => {
        setAppLanguage('en');
        registerUiEnBundle(PHASE8_EN);
        // Minimal Element 替身：按 closest(selector) 的语义匹配 SKIP 列表
        const el = (classes: string[], attrs: Record<string, string> = {}) => ({
            closest(sel: string): unknown {
                if (attrs['data-i18n-translate'] === '1'
                    && sel.includes('data-i18n-translate')) return {};
                if (attrs['data-i18n-skip'] === '1'
                    && sel.includes('data-i18n-skip')) return {};
                if (classes.some((c) => sel.includes(`.${c}`))) return {};
                return null;
            },
        }) as unknown as Element;
        expect(isI18nSkipped(el(['desk-pi-msg-body']))).toBe(true);
        expect(isI18nSkipped(el(['desk-pi-fold-body']))).toBe(true);
        expect(isI18nSkipped(el(['desk-pi-fold-preview']))).toBe(true);
        expect(isI18nSkipped(el(['desk-pi-fold-head']))).toBe(false);
        expect(isI18nSkipped(el(['desk-info-row']))).toBe(true);
        expect(isI18nSkipped(el(['desk-info-macro'], { 'data-i18n-skip': '1' }))).toBe(true);
        expect(isI18nSkipped(el(['event-text']))).toBe(true);
        expect(isI18nSkipped(el(['pylc-text']))).toBe(true);
        expect(isI18nSkipped(el(['desk-pi-msg-body'],
            { 'data-i18n-translate': '1' }))).toBe(false);
        expect(UI_I18N).toContain("'.desk-pi-msg-body'");
        expect(UI_I18N).toContain("'.desk-info-row'");
        expect(UI_I18N).toContain("'.pylc-text'");
        expect(UI_I18N).toContain('[data-i18n-translate="1"]');
        expect(UI_I18N).toContain('.desk-info-row');
    });
});

describe('Phase 8：页面接线与原生弹窗护栏 ✓', () => {
    it('PI 原生弹窗全部经 p8T() 包装；帮助文本 / 模型卡 / 数据容器按预期接入', () => {
        const files: Array<[string, string]> = [
            ['pi-chat', PI_CHAT], ['pi-panel', PI_PANEL], ['pi-skills', PI_SKILLS],
        ];
        for (const [name, src] of files) {
            const calls = [...src.matchAll(/window\.(alert|confirm|prompt)\s*\(\s*([^\n]{0,16})/g)];
            expect(calls.length, name).toBeGreaterThan(0);
            const unwrapped = calls.filter((m) => !m[2].startsWith('p8T('));
            expect(unwrapped.map((m) => m[0]), name).toEqual([]);
            expect(src, name).toContain("import { p8T } from './i18n/phase8-i18n';");
        }
        expect(PI_CHAT).toContain("data-pi-copy=\"1\" data-i18n-translate=\"1\"");
        expect(PI_CHAT).toContain("p8T('在输入框打 `/` 会浮出命令窗");
        expect(PI_MODELS).toContain("p8T('{v1} 个模型'");
        expect(INFO).toContain("data-i18n-skip=\"1\"");
        expect(INFO).toContain("p8T('最新：{v1}'");
        expect(INFO).toContain("p8T('（预期 {v1}）'");
        expect(SYMBOL).toContain("p8T('正文暂时取不到：{v1}'");
        // 词典不进入页面自己的 bundle
        expect(INFO).not.toContain('PHASE8_EN');
        expect(SYMBOL).not.toContain('PHASE8_EN');
        expect(PI_CHAT).not.toContain('PHASE8_EN');
    });

    it('英文词典独立 chunk + 打开相关页/浮层前先加载 + 切语言时预拉', () => {
        expect(EN_BUNDLE).toContain('setPhase8EnDict(PHASE8_EN)');
        expect(EN_BUNDLE).toContain('registerUiEnBundle(PHASE8_EN)');
        expect(OVERLAYS_LOADER).toContain('ensurePhase8EnDict().catch(() => null).then(() =>');
        expect(PI_LOADER).toContain('ensurePhase8EnDict().catch(() => null)');
        expect(PI_LOADER).toContain("p8T('正在加载 PI 对话…')");
        expect(APP).toContain("import { ensurePhase8EnDict } from './phase8-en-loader';");
        expect(APP).toContain("() => ensurePhase8EnDict(),");
        expect(APP).toContain('ensurePhase8EnDict().catch(() => null)\n            .then(() => loadPageBundle<AuxSymbolBundle>(');
        expect(APP).toContain('void ensurePhase8EnDict();');
    });
});

describe('Phase 8：phase8-en 懒加载词典行为 ✓', () => {
    it('中文界面：不插脚本、resolve null；英文界面：插 desk-phase8-en.js 并缓存', async () => {
        installDom();
        delete (window as any).DeskPhase8En;
        setAppLanguage('zh');
        await expect(ensurePhase8EnDict()).resolves.toBeNull();
        expect(scripts().length).toBe(0);

        setAppLanguage('en');
        const promise = ensurePhase8EnDict();
        const script = scripts().find((node) =>
            String(node.src || '').includes('desk-phase8-en.js'));
        expect(script).toBeTruthy();
        (window as any).DeskPhase8En = { PHASE8_EN: PHASE8_EN };
        script.onload();
        const bundle = await promise;
        expect(bundle?.PHASE8_EN?.['快讯']).toBe('Flash');
        const before = scripts().length;
        await ensurePhase8EnDict();
        expect(scripts().length).toBe(before);
    });
});