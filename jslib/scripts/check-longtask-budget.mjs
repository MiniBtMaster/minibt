#!/usr/bin/env node
/**
 * 桌面客户端长任务 / chart open 预算（P3-3）
 * 默认读取 benchmarks/desk_client_perf.json；缺失时跳过（不阻塞未采集环境）。
 */
import { existsSync, readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..', '..');
const args = process.argv.slice(2);
const asJson = args.includes('--json');
const fileIndex = args.indexOf('--file');
const file = fileIndex >= 0 && args[fileIndex + 1]
    ? args[fileIndex + 1]
    : join(ROOT, 'benchmarks', 'desk_client_perf.json');
if (!existsSync(file)) {
    if (asJson) {
        console.log(JSON.stringify({ ok: true, skipped: true, file }, null, 2));
    } else {
        console.log(`[skip] 未找到客户端性能产物：${file}`);
    }
    process.exit(0);
}
const data = JSON.parse(readFileSync(file, 'utf-8'));
const BUDGETS = {
    longtask_p99_ms: 50,
    chart_open_ms: 500,
    source_to_screen_p99_ms: 100,
};
const entries = Array.isArray(data.metrics) ? data.metrics : [data];
const rows = [];
let failed = false;
for (const item of entries) {
    const name = item.name || item.tab || 'desk';
    for (const [key, limit] of Object.entries(BUDGETS)) {
        const raw = item[key] ?? item.metrics?.[key];
        if (raw === undefined || raw === null) continue;
        const value = Number(raw);
        const ok = Number.isFinite(value) && value <= limit;
        if (!ok) failed = true;
        rows.push({ name, metric: key, value, limit_ms: limit, ok });
        if (!asJson) console.log(`  ${ok ? 'OK  ' : 'OVER'} ${name} ${key}=${value} / ${limit} ms`);
    }
}
if (asJson) {
    console.log(JSON.stringify({ ok: !failed, file, checks: rows }, null, 2));
} else if (failed) {
    console.error('✗ 客户端长任务 / 首屏预算超限');
} else {
    console.log('✓ 客户端长任务 / 首屏预算通过');
}
if (failed) process.exit(1);
