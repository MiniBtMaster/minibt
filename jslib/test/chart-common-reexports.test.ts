/**
 * `DeskChartCommon`（chart-common.ts barrel）必须把 **TOOLBOX_SHARED 里的模块**
 * 的导出**全部** re-export ✓
 *
 * 用户 2026-12-24：`Uncaught TypeError: t.isPatternMetricsType is not a function`
 * —— `rollup.config.mjs` 的 `TOOLBOX_SHARED` 把 `shapes/pattern-metrics.ts`
 * 当成 external（走全局 `DeskChartCommon`），toolbox 包里就是
 * `t.isPatternMetricsType(...)`，可 barrel 里没导出它 → 运行时 undefined ✗
 *
 * 这个测试盯住这一整类问题：共享模块新加了导出、忘在 barrel 里补 → 直接红 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync, existsSync } from 'node:fs';
import { resolve } from 'node:path';

const ROOT = process.cwd();
const CONFIG = readFileSync(resolve(ROOT, 'rollup.config.mjs'), 'utf8');
const COMMON = readFileSync(resolve(ROOT, 'src/desk/chart-common.ts'), 'utf8')
    .replace(/\r\n/g, '\n');

function commonExports(): Set<string> {
    const names = new Set<string>();
    for (const block of COMMON.match(/export\s*\{([^}]*)\}/g) || []) {
        const body = block.replace(/^export\s*\{/, '').replace(/\}$/, '');
        for (const item of body.split(',')) {
            const text = item.trim();
            if (!text) continue;
            names.add(text.split(' as ').pop()!.trim());
        }
    }
    return names;
}

function sharedModules(): string[] {
    const start = CONFIG.indexOf('const TOOLBOX_SHARED = new Set([');
    const end = CONFIG.indexOf(']).map(', start);
    const block = CONFIG.slice(start, end);
    const files: string[] = [];
    for (const m of block.matchAll(/'([^']+\.ts)'/g)) files.push(m[1]);
    return files;
}

function moduleExports(rel: string): string[] {
    const path = resolve(ROOT, 'src', rel);
    if (!existsSync(path)) return [];
    const text = readFileSync(path, 'utf8').replace(/\r\n/g, '\n');
    const names: string[] = [];
    const rx = /^export\s+(?:declare\s+)?(?:async\s+)?(?:function|class|const|let|var|enum)\s+([A-Za-z_$][\w$]*)/gm;
    for (const m of text.matchAll(rx)) names.push(m[1]);
    for (const block of text.match(/^export\s*\{([^}]*)\}/gm) || []) {
        const body = block.replace(/^export\s*\{/, '').replace(/\}$/, '');
        for (const item of body.split(',')) {
            const te = item.trim();
            if (te) names.push(te.split(' as ').pop()!.trim());
        }
    }
    return names;
}

describe('DeskChartCommon barrel 要覆盖 TOOLBOX_SHARED 的导出', () => {
    const shared = sharedModules();
    const have = commonExports();

    it('TOOLBOX_SHARED 能解析出来（≥ 10 个模块）✓', () => {
        expect(shared.length).toBeGreaterThanOrEqual(10);
    });

    it('pattern-metrics 的导出都在 chart-common 里 ✓', () => {
        for (const name of ['isPatternMetricsType', 'patternMetrics',
            'formatPatternPrice', 'findSwingPivots',
            'patternValidationReport', 'PATTERN_METRIC_TYPES']) {
            expect(have.has(name), `chart-common 缺 ${name}`).toBe(true);
        }
        expect(COMMON).toContain("from '../shapes/pattern-metrics'");
    });

    it('menu 的导出都在 chart-common 里 ✓', () => {
        for (const name of ['closeMenu', 'showMenu', 'showMenuBelow',
            'showMenuRight', 'showMenuTopRight', 'menuOpen']) {
            expect(have.has(name), `chart-common 缺 ${name}`).toBe(true);
        }
    });

    it('TOOLBOX_SHARED 每个模块的导出都能在 barrel 里找到 ✓', () => {
        const missing: string[] = [];
        for (const rel of shared) {
            for (const name of moduleExports(rel)) {
                if (!have.has(name)) missing.push(`${rel} → ${name}`);
            }
        }
        expect(missing).toEqual([]);
    });
});
