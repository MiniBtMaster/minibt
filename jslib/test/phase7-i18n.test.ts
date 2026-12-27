/**
 * Phase 7：策略实验室 / 回测优化页 / 扩展功能页中英双语
 * 词典完整性、DOM 模板翻译、原生弹窗接线、懒加载词典与时序护栏 ✓
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { translateUiText } from '../src/desk/ui-i18n';
import { PHASE7_EN, setPhase7EnDict } from '../src/desk/i18n/phase7-dict';
import { p7T } from '../src/desk/i18n/phase7-i18n';
import { ensurePhase7EnDict } from '../src/desk/phase7-en-loader';

const CJK = /[\u4e00-\u9fff]/;
const SRC = resolve(__dirname, '..', 'src');

function placeholders(text: string): string[] {
    return [...text.matchAll(/\{(\w+)\}/g)].map((m) => m[1]).sort();
}

function readSource(rel: string): string {
    return readFileSync(resolve(SRC, rel), 'utf8');
}

const LAB = readSource('desk/lab-page.ts');
const STRATEGY = readSource('desk/strategy-lab-page.ts');
const SUITE = readSource('desk/suite-pages.ts');
const APP = readSource('desk/app.ts');
const LAB_LOADER = readSource('desk/lab-loader.ts');
const EN_BUNDLE = readSource('desk/phase7-en-bundle.ts');

function scripts(): any[] {
    return ((document.head as any).children as any[])
        .filter((node: any) => node.tagName === 'script');
}

beforeEach(() => {
    setPhase7EnDict({});
});

afterEach(() => {
    setAppLanguage('zh');
    setPhase7EnDict({});
});

describe('Phase 7：PHASE7_EN 词典完整性 ✓', () => {
    it('词条非空、无中文残留、占位符与 key 一致', () => {
        const keys = Object.keys(PHASE7_EN);
        expect(keys.length).toBeGreaterThan(1800);
        const issues: string[] = [];
        for (const [key, value] of Object.entries(PHASE7_EN)) {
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

    it('三大页面核心标签 / 模板 / 复合句子均有英文', () => {
        const samples = [
            '因子评估', '过拟合检验', '参数扫描', '稳健性（WF）',
            '资产配置', '实验与发布', '一键发布', '实验台账',
            '策略研究平台', '统一数据管理：Library 行情库 / Sources 数据源与治理 / Get data 取数估算与后台任务状态。',
            '服务状态', '指标计算 / 实例缓存', '收益指标', '参数优化结果（前 {v1} 组）',
            '退出参数优化', '正在生成 MiniQT 图表…',
            '共 {v1} 条 今天 {v2} 条 严重 {v3} / 重要 {v4} / 一般 {v5}',
            '完成：年化 {v1} · 回撤 {v2}',
            '这个工具不需要参数，直接 {"tool":"{v1}","args":{}} 就行',
            // 回放条 / 指标菜单 / 回测指标里由三元表达式和模板拼出的短文案
            '回放中', '已暂停', '交易次数', '盈利次数', '当前图表暂不支持截图',
            '从 {v1}% 处开始', '{v1} 参数', 'IC>0 占比', '点击打开这个合约的图表',
            '{v1} 根', '未运行', '预设名称', '缺口 {v1}', '跳过：{v1}',
        ];
        for (const s of samples) {
            expect(Object.prototype.hasOwnProperty.call(PHASE7_EN, s), s).toBe(true);
        }
    });
});

describe('Phase 7：DOM 翻译层 / p7T 中英切换 ✓', () => {
    it('注册后翻译静态词条、计数模板与复合拼接句子；zh 原样输出', () => {
        registerUiEnBundle(PHASE7_EN);
        setPhase7EnDict(PHASE7_EN);
        setAppLanguage('en');
        expect(translateUiText('因子评估')).toBe('Factor Evaluation');
        expect(translateUiText('一键发布')).toBe('One-click publish');
        expect(translateUiText('退出参数优化')).toBe('Exit Optimization');
        expect(translateUiText('因子值不足，算不出相关性。'))
            .toBe('Insufficient factor values; correlation cannot be computed.');
        expect(translateUiText('共 5 条 今天 2 条 严重 1 / 重要 1 / 一般 1'))
            .toBe('5 total Today 2 Critical 1 / Important 1 / Info 1');
        expect(translateUiText('3：共 7 条（严重 2 / 重要 3 / 一般 2）'))
            .toBe('3: 7 total (Critical 2 / Important 3 / Info 2)');
        expect(translateUiText('完成：年化 12.3% · 回撤 -4.5%'))
            .toBe('Done: annualized 12.3% · Drawdown -4.5%');
        expect(translateUiText('这个工具不需要参数，直接 {"tool":"lab_run","args":{}} 就行'))
            .toBe('This tool needs no arguments; just use {"tool":"lab_run","args":{}}');
        setAppLanguage('zh');
        expect(translateUiText('因子评估')).toBe('因子评估');
    });

    it('p7T 走共享翻译钩子；未加载词典 / 中文模式安全回退原文', () => {
        registerUiEnBundle(PHASE7_EN);
        setAppLanguage('en');
        expect(p7T('先填扫描结果 CSV')).toBe('Fill in scan results CSV first');
        expect(p7T('删除 GPG 密钥 gpgtmp?')).toBe('删除 GPG 密钥 gpgtmp?');
        setAppLanguage('zh');
        expect(p7T('先填扫描结果 CSV')).toBe('先填扫描结果 CSV');
    });
});

describe('Phase 7：三页原生弹窗与动态文案接线护栏 ✓', () => {
    it('lab-page / suite-pages 的 alert / confirm / prompt 全部经 p7T() 包装', () => {
        for (const [name, src] of [['lab-page', LAB], ['suite-pages', SUITE]] as const) {
            const calls = [...src.matchAll(/window\.(alert|confirm|prompt)\s*\(\s*([^\n]{0,12})/g)];
            expect(calls.length, name).toBeGreaterThan(0);
            const unwrapped = calls.filter((m) => !m[2].startsWith('p7T('));
            expect(unwrapped.map((m) => m[0]), name).toEqual([]);
        }
        expect(LAB).toContain("import { p7T } from './i18n/phase7-i18n';");
        expect(SUITE).toContain("import { p7T } from './i18n/phase7-i18n';");
        // strategy 占位 iframe 的 srcdoc 不在主 DOM 内，直接经 p7T 输出
        expect(STRATEGY).toContain("${p7T('正在生成 MiniQT 图表…')}");
    });

    it('英文词典独立 chunk + 三页打开前先加载 + 切语言时预拉', () => {
        expect(EN_BUNDLE).toContain('setPhase7EnDict(PHASE7_EN)');
        expect(EN_BUNDLE).toContain('registerUiEnBundle(PHASE7_EN)');
        expect(LAB_LOADER).toContain('ensurePhase7EnDict().catch(() => null).then(() => loadLabBundleCore())');
        expect(APP).toContain("import { ensurePhase7EnDict } from './phase7-en-loader';");
        // suite 六处打开入口 + strategy 加载前均先等待词典
        expect((APP.match(/\(\) => ensurePhase7EnDict\(\),/g) || []).length).toBe(6);
        expect(APP).toContain("ensurePhase7EnDict().catch(() => null)\n            .then(() => loadPageBundle<StrategyBundle>(");
        expect(APP).toContain('void ensurePhase7EnDict();');
        // 词典不进入三个页面自己的 bundle
        expect(LAB).not.toContain('PHASE7_EN');
        expect(STRATEGY).not.toContain('PHASE7_EN');
        expect(SUITE).not.toContain('PHASE7_EN');
    });
});

describe('Phase 7：phase7-en 懒加载词典行为 ✓', () => {
    it('中文界面：不插脚本、resolve null；英文界面：插 desk-phase7-en.js 并缓存', async () => {
        installDom();
        delete (window as any).DeskPhase7En;
        setAppLanguage('zh');
        await expect(ensurePhase7EnDict()).resolves.toBeNull();
        expect(scripts().length).toBe(0);

        setAppLanguage('en');
        const promise = ensurePhase7EnDict();
        const script = scripts().find((node) =>
            String(node.src || '').includes('desk-phase7-en.js'));
        expect(script).toBeTruthy();
        (window as any).DeskPhase7En = { PHASE7_EN: PHASE7_EN };
        script.onload();
        const bundle = await promise;
        expect(bundle?.PHASE7_EN?.['因子评估']).toBe('Factor Evaluation');
        const before = scripts().length;
        await ensurePhase7EnDict();
        expect(scripts().length).toBe(before);
    });
});