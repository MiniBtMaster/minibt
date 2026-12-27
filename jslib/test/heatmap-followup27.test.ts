/**
 * 第二十七期：懒加载减重（英文词典 / 主题模式 / 对话框代理）+ 失败记录 ✓
 */
import { afterEach, describe, expect, it } from 'vitest';
import {
    clientPerfSnapshot, clientFailures, recordClientFailure,
} from '../src/desk/client-perf';
import {
    getQuotePageEnDict, quotePageT, setQuotePageEnDict,
} from '../src/desk/i18n/quote-page-dict';
import { setAppLanguage } from '../src/desk/app-language';
import { themeMode, isLightTheme, resolveTheme } from '../src/desk/theme-mode';
import { themeMode as themeModeFromTheme, isLightTheme as isLightFromTheme }
    from '../src/desk/theme';

afterEach(() => {
    setAppLanguage('zh');
    setQuotePageEnDict({});
    if (typeof window !== 'undefined') {
        delete (window as any).__deskClientFailures;
    }
});

describe('第二十七期：英文词典懒加载共享全局', () => {
    it('未注入词典时 en 界面安全回退原文；注入后翻译生效', () => {
        setQuotePageEnDict({});
        setAppLanguage('en');
        expect(quotePageT('关闭')).toBe('关闭');
        setQuotePageEnDict({ '关闭': 'Off', '{v1}规则已更新：{v2}': 'Rule updated: {v2} ({v1})' });
        expect(quotePageT('关闭')).toBe('Off');
        expect(quotePageT('{v1}规则已更新：{v2}', { v1: 'A', v2: 'B' }))
            .toBe('Rule updated: B (A)');
        expect(getQuotePageEnDict()['关闭']).toBe('Off');
        setAppLanguage('zh');
        expect(quotePageT('关闭')).toBe('关闭');
    });

    it('只对含中文的原文查词典（英文 / 模板占位符原样返回）', () => {
        setQuotePageEnDict({ 'en': 'WRONG' });
        setAppLanguage('en');
        expect(quotePageT('Already English')).toBe('Already English');
        expect(quotePageT('{v1}')).toBe('{v1}');
    });
});

describe('第二十七期：theme-mode 轻量模块', () => {
    it('themeMode 与 theme.ts 旧导出一致（含 system / 浅色主题）', () => {
        for (const theme of ['graphite', 'dark', 'light', 'nord',
            'solarized-light', 'unknown', '', 'system']) {
            expect(themeMode(theme)).toBe(themeModeFromTheme(theme));
            expect(isLightTheme(theme)).toBe(isLightFromTheme(theme));
        }
        expect(themeMode('light')).toBe('light');
        expect(themeMode('solarized-light')).toBe('light');
        expect(themeMode('graphite')).toBe('dark');
        expect(resolveTheme('bogus')).toBe('graphite');
    });
});

describe('第二十七期：客户端失败记录（诊断包）', () => {
    it('recordClientFailure 跨调用累计并限制 40 条；快照带 failures', () => {
        for (let i = 0; i < 50; i += 1) {
            recordClientFailure('chunk', `desk-${i}.js`, new Error(`boom-${i}`));
        }
        const rows = clientFailures();
        expect(rows.length).toBe(40);
        // 第二十九期：默认按时间倒序（最新在前）✓
        expect(rows[0].name).toBe('desk-49.js');
        expect(rows[0].error).toBe('boom-49');
        const snapshot = clientPerfSnapshot() as {
            failures: Array<{ kind: string; name: string }>;
        };
        expect(snapshot.failures.length).toBe(40);
        expect(snapshot.failures[0].kind).toBe('chunk');
    });

    it('非 Error 值也能记录（字符串 / undefined 不抛）', () => {
        recordClientFailure('restore:chart', '实时图表', 'raw-text');
        recordClientFailure('restore:local', '本地图表', undefined);
        expect(() => recordClientFailure('x', '', null)).not.toThrow();
        const rows = clientFailures();
        expect(rows.some((row) => row.error === 'raw-text')).toBe(true);
        expect(rows.some((row) => row.error === '')).toBe(true);
    });

    it('clientFailures：按 kind 过滤（精确 / 分组前缀）、limit 与 asc/desc 排序', () => {
        recordClientFailure('chunk', 'a.js', 'a');
        recordClientFailure('restore:chart', '实时图表', 'b');
        recordClientFailure('restore:local', '本地图表', 'c');
        const restores = clientFailures({ kind: 'restore' });
        expect(restores.length).toBeGreaterThanOrEqual(2);
        expect(restores.every((row) => row.kind.startsWith('restore:')))
            .toBe(true);
        const charts = clientFailures({ kind: 'restore:chart' });
        expect(charts.every((row) => row.kind === 'restore:chart')).toBe(true);
        expect(charts.some((row) => row.error === 'b')).toBe(true);
        const chunks = clientFailures({ kind: 'chunk' });
        expect(chunks[0].name).toBe('a.js');
        expect(clientFailures({ limit: 2 }).length).toBe(2);
        // asc：旧在前；desc：新在前
        const all = clientFailures();
        const asc = clientFailures({ order: 'asc' });
        expect(asc.length).toBe(all.length);
        expect(asc[0].at).toBeLessThanOrEqual(asc[asc.length - 1].at);
    });
});
