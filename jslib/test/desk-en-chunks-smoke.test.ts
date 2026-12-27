/**
 * 英文界面端到端冒烟（第二十九期 #4）✓
 *
 * 直接加载构建产物 `dist/desk-*-en.js` 在隔离 vm 里执行，验证：
 *  - 四个英文词典 chunk 都已生成；
 *  - 每个 chunk 正确挂全局对象 + 注入共享词典 + 注册 UI 词典；
 *  - 关键文案（外壳 / 图表右键 / 设置页 / 行情报价）确实是英文。
 */
import { existsSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { runInNewContext } from 'node:vm';
import { describe, expect, it } from 'vitest';

const DIST = resolve(__dirname, '..', 'dist');

interface ChunkSpec {
    file: string;
    globalName: string;
    dictKey: string;
    /** 共享词典键（quote 走自己的 `__deskQuotePageEn`） */
    lazyKey?: string;
    sampleKey: string;
    sampleExpected: string;
    /** 同一 chunk 内的第二份词典（aux-en：home + workspace） */
    altLazy?: { key: string; sampleKey: string; sampleExpected: string };
}

const CHUNKS: ChunkSpec[] = [
    {
        file: 'desk-app-en.js', globalName: 'DeskAppEn', dictKey: 'APP_EN',
        lazyKey: 'app', sampleKey: '首页', sampleExpected: 'Home',
    },
    {
        file: 'desk-chart-en.js', globalName: 'DeskChartEn', dictKey: 'CHART_EN',
        lazyKey: 'chart', sampleKey: '删除分组', sampleExpected: 'Delete group',
    },
    {
        file: 'desk-settings-en.js', globalName: 'DeskSettingsEn',
        dictKey: 'SETTINGS_EN', lazyKey: 'settings',
        sampleKey: '保存', sampleExpected: 'Save',
    },
    {
        file: 'desk-quote-en.js', globalName: 'DeskQuotePageEn',
        dictKey: 'QUOTE_PAGE_EN',
        sampleKey: '关闭', sampleExpected: 'Off',
    },
    {
        file: 'desk-aux-en.js', globalName: 'DeskAuxEn', dictKey: 'HOME_EN',
        lazyKey: 'home', sampleKey: '自选行情', sampleExpected: 'Watchlist',
        altLazy: {
            key: 'workspace', sampleKey: '打开 ›', sampleExpected: 'Open ›',
        },
    },
];

function runChunk(spec: ChunkSpec): Record<string, any> {
    const code = readFileSync(resolve(DIST, spec.file), 'utf8');
    const ctx: Record<string, any> = {
        document: { documentElement: { lang: 'en' } },
        console,
    };
    ctx.window = ctx;
    ctx.globalThis = ctx;
    runInNewContext(code, ctx);
    return ctx;
}

describe('英文词典 chunk 产物冒烟（desk-*-en.js）', () => {
    it('四个 chunk 都已构建（先 npm run build）', () => {
        const missing = CHUNKS.filter((spec) =>
            !existsSync(resolve(DIST, spec.file))).map((spec) => spec.file);
        expect(missing).toEqual([]);
    });

    it('执行后挂全局对象 + 共享词典 + UI 词典，关键文案为英文', () => {
        for (const spec of CHUNKS) {
            const ctx = runChunk(spec);
            const bundle = ctx[spec.globalName];
            expect(bundle, spec.globalName).toBeTruthy();
            const dict = bundle[spec.dictKey] as Record<string, string>;
            expect(Object.keys(dict).length, `${spec.file} dict`).toBeGreaterThan(50);
            expect(dict[spec.sampleKey], `${spec.file} sample`).toBe(spec.sampleExpected);
            // 注册到 UI 词典（DOM 翻译层）
            const bundles = ctx.__deskUiEnBundles as unknown[];
            expect(Array.isArray(bundles) && bundles.length >= 1).toBe(true);
            // 写入共享词典
            if (spec.lazyKey) {
                const lazy = ctx.__deskLazyEnDicts?.[spec.lazyKey];
                expect(lazy, `${spec.file} lazy dict`).toBeTruthy();
                expect(lazy[spec.sampleKey]).toBe(spec.sampleExpected);
            } else {
                expect(ctx.__deskQuotePageEn?.[spec.sampleKey])
                    .toBe(spec.sampleExpected);
            }
            if (spec.altLazy) {
                const alt = ctx.__deskLazyEnDicts?.[spec.altLazy.key];
                expect(alt, `${spec.file} alt lazy dict`).toBeTruthy();
                expect(alt[spec.altLazy.sampleKey])
                    .toBe(spec.altLazy.sampleExpected);
            }
        }
    });
});
