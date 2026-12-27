#!/usr/bin/env node
/**
 * 按入口 watch 单个（或几个）bundle（本地迭代用 ✓ 2026-12-24）
 *
 * 用法：
 *   npm run watch:one -- editor-bundle
 *   npm run watch:one -- editor-bundle editor-panel-bundle
 *
 * 说明：每个入口在独立子进程里跑 rollup.watch（避免单进程全量 watch 内存
 * 累积 OOM）；修改文件后自动重建对应入口。
 */
import { spawn } from 'node:child_process';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import configs from '../rollup.config.mjs';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const targets = process.argv.slice(2).filter((item) => !item.startsWith('--'));
if (!targets.length) {
    console.error('用法: npm run watch:one -- <entry 关键字> [...]');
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
    for (const match of matches) {
        if (!indexes.includes(match.index)) indexes.push(match.index);
    }
}
if (!indexes.length) {
    console.error('未找到匹配入口');
    process.exit(1);
}
const children = [];
for (const index of indexes) {
    const cfg = configs[index];
    console.log(`[watch] ${cfg.input} -> ${cfg.output?.file}`);
    const child = spawn(
        process.execPath,
        ['--max-old-space-size=2560', 'scripts/watch-one-child.mjs', String(index)],
        { cwd: ROOT, stdio: 'inherit', env: process.env });
    children.push(child);
}
const shutdown = () => {
    for (const child of children) {
        try { child.kill(); } catch { /* ignore */ }
    }
    process.exit(0);
};
process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
