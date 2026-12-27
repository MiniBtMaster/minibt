#!/usr/bin/env node
/**
 * 路由入口产物体积预算（P2-3 起步）
 *
 * 约束 chart / local-chart / editor 等路由入口的 gzip 体积，防止首屏不断膨胀。
 * 用法：npm run build && npm run route-budget
 */
import { gzipSync } from 'node:zlib';
import { existsSync, readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DIST = join(ROOT, 'dist');
const BUDGET_KB = {
    'desk.js': 150,
    'desk-chart.js': 90,
    'desk-chart-core.js': 160,
    'desk-chart-dialogs.js': 30,
    'desk-chart-common-extra.js': 20,
    'desk-chart-rail.js': 80,
    'desk-chart-global-browser.js': 80,
    'desk-chart-report.js': 25,
    'desk-local-chart.js': 100,
    'desk-chart-widgets.js': 16,
    'desk-editor.js': 210,
    'desk-editor-panel.js': 100,
    'desk-lab.js': 120,
    'desk-strategy.js': 35,
    'desk-suite.js': 40,
    'desk-tv.js': 20,
    'desk-info.js': 18,
    'desk-screener.js': 15,
    'desk-aux.js': 95,
    'desk-aux-symbol.js': 45,
    'desk-quote.js': 85,
    'desk-quote-heatmap.js': 20,
    'desk-quote-en.js': 25,
    'desk-phase7-en.js': 70,
    'desk-phase8-en.js': 30,
    'desk-phase9-en.js': 30,
    'desk-chart-en.js': 60,
    'desk-settings-en.js': 30,
    'desk-app-en.js': 15,
    'desk-aux-en.js': 15,
    'desk-settings.js': 105,
    'desk-settings-panels.js': 50,
    'desk-settings-pages.js': 50,
    'desk-settings-sim.js': 25,
    'desk-extras.js': 12,
    'desk-onboarding.js': 8,
    'desk-symbol-preview.js': 8,
    'desk-module-panel.js': 10,
};

const asJson = process.argv.includes('--json');
const rows = [];
// 关键懒加载 chunk 必须存在（CI 构建一致性检查；其他可选 chunk 允许跳过）
const REQUIRED = new Set([
    'desk-settings.js', 'desk-settings-panels.js', 'desk-settings-pages.js',
    'desk-settings-sim.js',
    'desk-quote.js', 'desk-quote-heatmap.js', 'desk-quote-en.js',
    'desk-chart-en.js', 'desk-phase7-en.js', 'desk-phase8-en.js',
    'desk-phase9-en.js', 'desk-settings-en.js', 'desk-app-en.js',
    'desk-aux-en.js',
    'desk-chart-core.js', 'desk-chart-dialogs.js',
    'desk-chart-rail.js',
    'desk-chart-global-browser.js', 'desk-chart-report.js',
    'desk-chart-common-extra.js', 'desk-aux-symbol.js',
]);
let failed = false;
const warnings = [];
if (!asJson) console.log('路由入口 gzip 预算：');
for (const [name, limit] of Object.entries(BUDGET_KB)) {
    const path = join(DIST, name);
    if (!existsSync(path)) {
        if (REQUIRED.has(name)) {
            failed = true;
            rows.push({ name, limit_kb: limit, size_kb: null, ok: false,
                missing: true });
            if (!asJson) console.error(`  MISS ${name}（构建产物缺失）`);
            continue;
        }
        if (!asJson) console.warn(`  [skip] ${name}（尚未构建）`);
        rows.push({ name, limit_kb: limit, size_kb: null, ok: true, missing: true });
        continue;
    }
    const kb = gzipSync(readFileSync(path), { level: 9 }).length / 1024;
    const ok = kb <= limit;
    const percent = Number((kb / limit * 100).toFixed(1));
    const warn = ok && percent >= 90;
    if (!ok) failed = true;
    if (warn) warnings.push(`${name}（${percent}%）`);
    rows.push({
        name, limit_kb: limit, size_kb: Number(kb.toFixed(2)),
        percent, ok, warn,
    });
    if (!asJson) {
        const flag = ok ? (warn ? 'WARN' : 'OK  ') : 'OVER';
        console.log(`  ${flag} ${name.padEnd(24)} `
            + `${kb.toFixed(1).padStart(6)} KB / ${limit} KB`
            + `  (${percent.toFixed(0)}%)`);
    }
}
if (asJson) {
    console.log(JSON.stringify({
        ok: !failed, warnings: warnings.length, entries: rows,
    }, null, 2));
} else if (failed) {
    console.error('✗ 路由入口体积超出预算');
} else {
    if (warnings.length) {
        console.log(`⚠ 接近预算上限（≥90%）：${warnings.join('、')}`);
        if (process.env.GITHUB_ACTIONS === 'true') {
            for (const item of warnings) {
                console.log(`::warning::路由入口接近预算：${item}`);
            }
        }
    }
    console.log('✓ 路由入口在预算内');
}
if (failed) process.exit(1);
