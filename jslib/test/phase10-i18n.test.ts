/**
 * Phase 10：复核补漏词典完整性、关键新界面文案翻译与接线 ✓
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { translateUiText } from '../src/desk/ui-i18n';
import { PHASE10_EN } from '../src/desk/i18n/phase10-dict';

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
    unregister = registerUiEnBundle(PHASE10_EN);
    setAppLanguage('en');
});

afterEach(() => {
    unregister();
    setAppLanguage('zh');
});

describe('Phase 10：PHASE10_EN 词典完整性 ✓', () => {
    it('词条非空、英文无中文残留、占位符与 key 一致', () => {
        const entries = Object.entries(PHASE10_EN);
        expect(entries.length).toBeGreaterThan(400);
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

    it('Phase 10 新页面 / 新功能关键文案均有英文', () => {
        const samples = [
            '空仓', '多仓', '已触发', '预警', '手',
            '最近：{v1}（{v2} 条）', '命中标的数', '放量倍数',
            '正在加载编辑器…', '重试恢复', '在系统终端打开',
        ];
        for (const sample of samples) {
            expect(PHASE10_EN[sample], sample).toBeTruthy();
        }
    });
});

describe('Phase 10：新界面文案运行时翻译 ✓', () => {
    it('模板与精确词条均可按英文渲染', () => {
        expect(translateUiText('已触发')).toBe('Triggered');
        expect(translateUiText('空仓')).toBe('Short position');
        expect(translateUiText('命中标的数')).toBe('Matching symbols');
        expect(translateUiText('最近：Rollback（2 条）'))
            .toBe('Latest: Rollback (2 rules)');
        expect(translateUiText('正在加载…')).toBe('Loading…');
        expect(translateUiText('正在加载编辑器…')).toBe('Loading editor…');
    });
});

describe('Phase 10：接线检查 ✓', () => {
    it('bundle 注册 Phase 10 词典；布局面板 / 图表画布 / 报价表已接线', () => {
        const bundle = readSource('desk/phase9-en-bundle.ts');
        expect(bundle).toContain('registerUiEnBundle(PHASE10_EN)');
        expect(bundle).toContain('PHASE10_EN');
        const home = readSource('desk/home-page.ts');
        expect(home).toContain('Double-click to open layout:');
        expect(home).toContain("'Local chart'");
        expect(home).toContain("'Real-time chart'");
        for (const file of ['desk/chart-page.ts', 'desk/local-chart-page.ts']) {
            const src = readSource(file);
            expect(src).toContain("ct(isClose ? '平仓' : '挂单')");
            expect(src).toContain("ct(fired ? '已触发' : '预警')");
            expect(src).toContain("ct(short ? '空仓' : '多仓')");
        }
        const quote = readSource('desk/quote-page.ts');
        expect(quote).toContain("quotePageT('最近：{v1}（{v2} 条）'");
        expect(quote).toContain("quotePageT('命中标的数')");
    });
});