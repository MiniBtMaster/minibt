#!/usr/bin/env node
/**
 * 按入口名快速重建单个 bundle（本地迭代用 ✓ 2026-12-24）
 *
 * 用法：
 *   npm run build:one -- editor-bundle
 *   npm run build:one -- settings-bundle --copy
 *   npm run build:one -- src/desk/index.ts
 *
 * 说明：`--copy` 会额外执行 postbuild.mjs 同步到 pylightcharts/js/。
 */
import { spawnSync } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import configs from '../rollup.config.mjs';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const copy = args.includes('--copy');
const targets = args.filter((item) => !item.startsWith('--'));
if (!targets.length) {
    console.error('用法: npm run build:one -- <entry 关键字> [--copy]');
    console.error('可用入口：');
    for (const cfg of configs) console.error('  -', cfg.input, '->', cfg.output?.file);
    process.exit(1);
}
const indexes = [];
for (const target of targets) {
    let matches = configs
        .map((cfg, index) => ({ cfg, index }))
        .filter(({ cfg }) => cfg.input === target
            || (cfg.output?.file || '') === `dist/${target}`
            || (cfg.output?.file || '') === target);
    if (!matches.length) {
        matches = configs
            .map((cfg, index) => ({ cfg, index }))
            .filter(({ cfg }) => cfg.input.includes(target)
                || (cfg.output?.file || '').includes(target));
    }
    if (!matches.length) {
        console.error(`未找到匹配入口: ${target}`);
        process.exit(1);
    }
    for (const match of matches) {
        if (!indexes.includes(match.index)) indexes.push(match.index);
    }
}
let failed = 0;
for (const index of indexes) {
    const result = spawnSync(
        process.execPath,
        ['--max-old-space-size=2560', 'scripts/build-one.mjs', String(index)],
        { cwd: ROOT, stdio: 'inherit' });
    if (result.status !== 0) failed += 1;
}
if (failed) process.exit(1);
if (copy) {
    const result = spawnSync(process.execPath,
        ['scripts/postbuild.mjs'], { cwd: ROOT, stdio: 'inherit' });
    process.exit(result.status || 0);
}
