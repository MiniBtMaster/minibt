#!/usr/bin/env node
/**
 * 编辑器产物体积预算（CI / 本地构建后跑 ✓ 2026-12-24）
 *
 * 预算（gzip 后总量）：
 *   - 硬上限 400 KB（MINIBT_DESK_EDITOR_EVALUATION_AND_PLAN.md §4.4）
 *   - 超过上限时退出码 1；`--warn-only` 只打印不失败
 *
 * 用法：npm run build && npm run budget
 */
import { gzipSync } from 'node:zlib';
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DIST = join(ROOT, 'dist');
const BUDGET_BYTES = 400 * 1024;
/** 每 chunk 细分预算（KB；防止单个 chunk 悄悄膨胀 ✓ 2026-12-24） */
const PER_CHUNK_KB = {
    'desk-editor.js': 200,
    'desk-editor-panel.js': 95,
    'desk-editor-langs.js': 85,
    'desk-editor-lsp.js': 60,
    'desk-editor-merge.js': 15,
    'desk-editor-vim.js': 60,
};
const overChunks = [];
const EDITOR_CHUNK = /^desk-editor(?:-langs|-lsp|-merge|-panel)?\.js$/;
const OPTIONAL_CHUNKS = /^desk-editor-vim\.js$/;

const allNames = existsSync(DIST) ? readdirSync(DIST) : [];
const files = allNames.filter((name) => EDITOR_CHUNK.test(name));

if (!files.length) {
    console.error('未找到编辑器构建产物，请先在 jslib 下执行 npm run build');
    process.exit(1);
}

let total = 0;
console.log('编辑器产物体积（gzip）：');
for (const name of files.sort()) {
    const raw = readFileSync(join(DIST, name));
    const gz = gzipSync(raw, { level: 9 }).length;
    total += gz;
    const kb = Number((gz / 1024).toFixed(1));
    const limit = PER_CHUNK_KB[name];
    const flag = limit && kb > limit ? `  ⚠ 超出单 chunk 预算 ${limit} KB` : '';
    if (flag) overChunks.push(`${name} ${kb}KB > ${limit}KB`);
    console.log(`  ${name.padEnd(28)} ${String(gz).padStart(8)} B  (${kb.toFixed(1)} KB)${
        limit && !flag ? ` / ${limit} KB` : ''}${flag}`);
}
const budgetKb = (BUDGET_BYTES / 1024).toFixed(0);
console.log(`  ${'合计'.padEnd(26)} ${String(total).padStart(8)} B  (${(total / 1024).toFixed(1)} KB) / 预算 ${budgetKb} KB`);
for (const name of allNames.filter((n) => OPTIONAL_CHUNKS.test(n)).sort()) {
    const gz = gzipSync(readFileSync(join(DIST, name)), { level: 9 }).length;
    const kb = Number((gz / 1024).toFixed(1));
    const limit = PER_CHUNK_KB[name];
    const flag = limit && kb > limit ? `  ⚠ 超出单 chunk 预算 ${limit} KB` : '';
    if (flag) overChunks.push(`${name} ${kb}KB > ${limit}KB`);
    console.log(`  [可选，不占首屏/默认加载] ${name} ${kb.toFixed(1)} KB${
        limit && !flag ? ` / ${limit} KB` : ''}${flag}`);
}
const ok = total <= BUDGET_BYTES && !overChunks.length;
if (!ok) {
    const message = overChunks.length
        ? `单 chunk 预算超限：${overChunks.join('; ')}`
        : `编辑器 chunk gzip 总量 ${(total / 1024).toFixed(1)} KB 超出预算 ${budgetKb} KB`;
    if (process.argv.includes('--warn-only')) console.warn(`⚠ ${message}`);
    else {
        console.error(`✗ ${message}`);
        process.exit(1);
    }
} else {
    console.log('✓ 在预算内');
}
