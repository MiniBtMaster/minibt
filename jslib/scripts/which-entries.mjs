#!/usr/bin/env node
/**
 * 改动文件 → 受影响的 rollup 入口（BUILD_ONLY=...）
 *
 * 用法：
 *   node scripts/which-entries.mjs src/desk/indicator.ts
 *   node scripts/which-entries.mjs src/desk/chart-page.ts --json
 *
 * 只做静态相对 import 解析（不执行构建），用于减少全量 53 入口构建时间。
 */
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import configs from '../rollup.config.mjs';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const jsonOut = args.includes('--json');
const changed = args.filter((item) => !item.startsWith('--'))
    .map((item) => path.resolve(ROOT, item));

if (!changed.length) {
    console.error('usage: node scripts/which-entries.mjs <changed-file> [...] [--json]');
    process.exit(2);
}

function resolveImport(fromFile, spec) {
    if (!spec.startsWith('.')) return null;
    const base = path.resolve(path.dirname(fromFile), spec.split('?')[0]);
    const candidates = [base, `${base}.ts`, `${base}.tsx`, `${base}.js`,
        `${base}.mjs`, path.join(base, 'index.ts'), path.join(base, 'index.js')];
    for (const item of candidates) {
        try {
            if (fs.statSync(item).isFile()) return item;
        } catch { /* try next */ }
    }
    return null;
}

const cache = new Map();
function importsOf(file) {
    if (cache.has(file)) return cache.get(file);
    let text = '';
    try { text = fs.readFileSync(file, 'utf8'); } catch { cache.set(file, []); return []; }
    const out = new Set();
    const re = /(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]|import\(\s*['"]([^'"]+)['"]\s*\)/g;
    let match;
    while ((match = re.exec(text))) {
        const spec = match[1] || match[2];
        if (!spec) continue;
        const resolved = resolveImport(file, spec);
        if (resolved) out.add(resolved);
    }
    // chart-toolbox-lazy 在 rollup 中替代 toolbox-host
    if (out.has(path.join(ROOT, 'src/desk/toolbox-host.ts'))) {
        const lazy = path.join(ROOT, 'src/desk/chart-toolbox-lazy.ts');
        if (fs.existsSync(lazy)) out.add(lazy);
    }
    const list = [...out];
    cache.set(file, list);
    return list;
}

const entries = (Array.isArray(configs) ? configs : [configs]).map((config, index) => {
    const input = Array.isArray(config.input) ? config.input[0] : config.input;
    return { index, input: path.resolve(ROOT, input) };
});

const reverse = new Map();
for (const entry of entries) {
    const seen = new Set([entry.input]);
    const stack = [entry.input];
    while (stack.length) {
        const file = stack.pop();
        for (const dep of importsOf(file)) {
            if (!seen.has(dep)) {
                seen.add(dep);
                stack.push(dep);
            }
        }
    }
    for (const file of seen) {
        if (!reverse.has(file)) reverse.set(file, new Set());
        reverse.get(file).add(entry.index);
    }
}

const indexes = new Set();
for (const file of changed) {
    for (const index of (reverse.get(file) || [])) indexes.add(index);
}
const sorted = [...indexes].sort((a, b) => a - b);
if (jsonOut) {
    console.log(JSON.stringify({ changed: changed.map((f) => path.relative(ROOT, f).replace(/\\/g, '/')),
        entries: sorted }, null, 2));
} else if (!sorted.length) {
    console.log('无匹配入口（可能是测试/文档/共享外部文件；不确定时请全量构建）');
} else {
    console.log(`BUILD_ONLY=${sorted.join(',')}`);
}
