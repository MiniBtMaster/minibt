// 热力图后续 5 项（二十五期）：charts 低频公共 chunk / 规则撤销栈与命中排序 /
// 设置页骨架屏 + 预取命中率 + 路由预算 90% 预警 / 审计导出文件缺失闭环 /
// Python F821 静态检查 + conftest 偏好隔离 + chunk 清单负向自测
import { spawnSync } from 'node:child_process';
import {
    mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync,
} from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

const read = (p: string): string => readFileSync(p, 'utf8');
const quote = read('src/desk/quote-page.ts');
const sideRail = read('src/desk/chart-side-rail.ts');
const exportHistory = read('src/desk/export-history.ts');
const settingsPage = read('src/desk/settings-page.ts');
const clientPerf = read('src/desk/client-perf.ts');
const lazyPage = read('src/desk/lazy-page.ts');
const chartLoader = read('src/desk/chart-loader.ts');
const localLoader = read('src/desk/local-chart-loader.ts');
const extraBundle = read('src/desk/chart-common-extra-bundle.ts');
const rollup = read('rollup.config.mjs');
const postbuild = read('scripts/postbuild.mjs');
const routeBudget = read('scripts/check-route-budget.mjs');
const chunkScript = read('scripts/check-chunk-manifest.mjs');
const ci = readFileSync('../.github/workflows/ci.yml', 'utf8');
const conftest = readFileSync('../tests/conftest.py', 'utf8');
const deskTest = readFileSync('../tests/test_minibt_desk.py', 'utf8');

describe('热力图后续 5 项（二十五期）', () => {
    it('图表低频公共 chunk：画线同步 / 回放交易控件共享，页面体积下降', () => {
        expect(extraBundle).toContain("from './drawings-sync'");
        expect(extraBundle).toContain("from './replay-ticket'");
        expect(rollup).toContain('chart-common-extra-bundle.ts');
        expect(rollup).toContain('DeskChartCommonExtra');
        expect(rollup).toContain('externalChartCommonExtra');
        expect(lazyPage).toContain('ensureChartCommonExtra');
        expect(lazyPage).toContain('desk-chart-common-extra.js');
        for (const source of [chartLoader, localLoader]) {
            expect(source).toContain("file: 'desk-chart-common-extra.js'");
            expect(source).toContain("globalName: 'DeskChartCommonExtra'");
            expect(source).toContain('ensureChartCommonExtra');
        }
        expect(postbuild).toContain("'desk-chart-common-extra.js'");
        expect(routeBudget).toContain("'desk-chart-common-extra.js'");
    });

    it('规则管理：导入策略记忆 / 3 步撤销栈持久化 / 命中排序与一键复制', () => {
        expect(quote).toContain('deltaRulesUndoStack');
        expect(quote).toContain('deltaRuleImportStrategy');
        expect(quote).toContain('heatmapRuleSort');
        expect(quote).toContain('_recordRemovedDeltaRules');
        expect(quote).toContain('_undoRemovedDeltaRules');
        expect(quote).toContain('slice(0, 3)');
        expect(quote).toContain('deltaRulesUndo:');
        expect(quote).toContain('deltaRuleImportStrategy:');
        expect(quote).toContain('ruleSort:');
        expect(quote).toContain('撤销历史');
        expect(quote).toContain('按命中数（降序）');
        expect(quote).toContain('复制规则命中列表');
        expect(quote).toContain('_copyDeltaRuleMetaList');
        expect(quote).toContain("this.deltaRuleImportStrategy = strategy");
    });

    it('懒加载体验：设置页骨架屏 / 预取命中率 / 路由预算 90% 预警', () => {
        expect(settingsPage).toContain('_lazySkeleton');
        expect(settingsPage).toContain('desk-settings-skeleton');
        expect(settingsPage).toContain('desk-skeleton-shimmer');
        expect(settingsPage).toContain("settingsT('正在加载设置子页…')");
        expect(clientPerf).toContain('notePrefetchRequest');
        expect(clientPerf).toContain('notePrefetchLoad');
        expect(clientPerf).toContain('prefetchStats');
        expect(clientPerf).toContain('hit_rate');
        expect(lazyPage).toContain('notePrefetchRequest');
        expect(lazyPage).toContain('notePrefetchLoad');
        expect(lazyPage).toContain('prefetched.has(file)');
        expect(routeBudget).toContain('percent >= 90');
        expect(routeBudget).toContain('warnings.push');
        expect(routeBudget).toContain("'WARN'");
        expect(routeBudget).toContain('percent, ok, warn');
    });

    it('审计导出闭环：缺失状态在报价页与侧栏一致，并内联重新导出', () => {
        expect(exportHistory).toContain('exists?: boolean');
        expect(exportHistory).toContain('size?: number');
        expect(exportHistory).toContain('文件缺失');
        expect(exportHistory).toContain('exportSizeText');
        expect(sideRail).toContain('文件缺失 · 立即重新导出');
        expect(sideRail).toContain('_reExportAuditHistory');
    });

    it('Python 静态检查 / conftest 偏好隔离 / chunk 清单负向自测', () => {
        expect(ci).toContain('ruff check --select F811,F821,F841 minibt/desk');
        expect(ci).toContain('lint:');
        expect(conftest).toContain('def isolate_desk_prefs');
        expect(deskTest).toContain('isolate_desk_prefs');
        expect(chunkScript).toContain('DESK_CHUNK_MANIFEST_ROOT');
        expect(chunkScript).toContain('DESK_CHUNK_MANIFEST_REPO');

        const script = resolve(
            __dirname, '..', 'scripts', 'check-chunk-manifest.mjs');
        const make = (distText: string, jsText: string): {
            root: string; repo: string;
        } => {
            const root = mkdtempSync(join(tmpdir(), 'minibt-chunk-'));
            const repo = join(root, 'repo');
            mkdirSync(join(root, 'src', 'desk'), { recursive: true });
            mkdirSync(join(root, 'scripts'), { recursive: true });
            mkdirSync(join(root, 'dist'), { recursive: true });
            mkdirSync(join(repo, 'pylightcharts', 'js'), { recursive: true });
            writeFileSync(join(root, 'src', 'desk', 'loader.ts'),
                "export const FILE = 'desk-demo.js';\n");
            writeFileSync(join(root, 'scripts', 'postbuild.mjs'),
                "export const steps = [['desk-demo.js', 'dist/desk-demo.js']];\n");
            writeFileSync(join(root, 'dist', 'desk-demo.js'), distText);
            writeFileSync(join(repo, 'pylightcharts', 'js', 'desk-demo.js'),
                jsText);
            return { root, repo };
        };
        const run = (root: string, repo: string) => spawnSync(
            process.execPath, [script], {
                encoding: 'utf8',
                env: {
                    ...process.env,
                    DESK_CHUNK_MANIFEST_ROOT: root,
                    DESK_CHUNK_MANIFEST_REPO: repo,
                },
            });

        const bad = make('aaa\n', 'bbb\n');
        try {
            const result = run(bad.root, bad.repo);
            expect(result.status).toBe(1);
            expect(result.stderr).toContain('dist 与 pylightcharts/js 不一致');
            expect(result.stderr).toContain('desk-demo.js');
        } finally {
            rmSync(bad.root, { recursive: true, force: true });
        }
        const good = make('same\n', 'same\n');
        try {
            const result = run(good.root, good.repo);
            expect(result.status).toBe(0);
            expect(result.stdout).toContain('一致');
        } finally {
            rmSync(good.root, { recursive: true, force: true });
        }
    });
});
