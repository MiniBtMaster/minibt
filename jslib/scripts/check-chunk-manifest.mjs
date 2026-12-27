#!/usr/bin/env node
/**
 * 懒加载 chunk 清单一致性检查（CI 构建一致性）
 *
 * 扫描 `src/` 里所有 `'desk-*.js'` 字面量引用（loader / lazy / prefetch），
 * 校验每个 chunk 都已在 `pylightcharts/js/` 中拷出，并且 `scripts/postbuild.mjs`
 * 的 steps 里已经登记（否则构建不会 copy 过去）。
 */
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = process.env.DESK_CHUNK_MANIFEST_ROOT
    ? resolve(process.env.DESK_CHUNK_MANIFEST_ROOT)
    : resolve(dirname(fileURLToPath(import.meta.url)), '..');
const REPO = process.env.DESK_CHUNK_MANIFEST_REPO
    ? resolve(process.env.DESK_CHUNK_MANIFEST_REPO)
    : resolve(ROOT, '..');
const SRC_DIRS = [join(ROOT, 'src', 'desk'), join(ROOT, 'src', 'panels')];
const JS_DIR = join(REPO, 'pylightcharts', 'js');
const DIST_DIR = join(ROOT, 'dist');
const POSTBUILD = readFileSync(join(ROOT, 'scripts', 'postbuild.mjs'), 'utf8');

const SKIP = new Set([
    'desk-xxx.js',        // 注释占位
    'desk-chart-widgets.js', // 旧版预算表遗留（实际 chunk 已拆为 dock/book/compare）
    'desk-tasks.js',      // 历史导出文件名（json 误匹配保护）
]);

function walk(dir, out = []) {
    if (!existsSync(dir)) return out;
    for (const entry of readdirSync(dir, { withFileTypes: true })) {
        const full = join(dir, entry.name);
        if (entry.isDirectory()) walk(full, out);
        else if (/\.(ts|mjs)$/.test(entry.name)) out.push(full);
    }
    return out;
}

const refs = new Map();
const pattern = /['"`](desk-[a-z0-9-]+\.js)['"`]/g;
for (const dir of SRC_DIRS) {
    for (const file of walk(dir)) {
        const source = readFileSync(file, 'utf8');
        let match;
        while ((match = pattern.exec(source))) {
            const name = match[1];
            if (SKIP.has(name)) continue;
            if (!refs.has(name)) refs.set(name, new Set());
            refs.get(name).add(file.replace(ROOT, '').replace(/\\/g, '/'));
        }
    }
}

const missingJs = [];
const missingPostbuild = [];
for (const name of [...refs.keys()].sort()) {
    if (!existsSync(join(JS_DIR, name))) missingJs.push(name);
    if (!POSTBUILD.includes(`'${name}'`) && !POSTBUILD.includes(`"${name}"`)) {
        missingPostbuild.push(name);
    }
}

console.log(`[check-chunk-manifest] 引用 chunk ${refs.size} 个`);
for (const name of [...refs.keys()].sort()) {
    const from = [...refs.get(name)].join(', ');
    console.log(`  ${name.padEnd(32)} <- ${from}`);
}

// ★ dist 与已提交产物一致性：postbuild 会把 dist 拷到 pylightcharts/js，
//   两边必须是同一份内容（字节级比对，行尾已统一 LF ✓）
const distChunks = existsSync(DIST_DIR)
    ? readdirSync(DIST_DIR).filter((name) =>
        /^desk-[a-z0-9-]+\.js$/.test(name) && !SKIP.has(name)).sort()
    : [];
const committedChunks = existsSync(JS_DIR)
    ? readdirSync(JS_DIR).filter((name) =>
        /^desk-[a-z0-9-]+\.js$/.test(name) && !SKIP.has(name)).sort()
    : [];
const outOfSync = [];
const missingDist = [];
if (!distChunks.length) {
    outOfSync.push('jslib/dist 不存在或没有构建产物（先 npm run build）');
}
for (const name of distChunks) {
    const built = join(DIST_DIR, name);
    const committed = join(JS_DIR, name);
    if (!existsSync(committed)) {
        outOfSync.push(`${name}（dist 已构建，但 pylightcharts/js 缺失）`);
        continue;
    }
    const a = readFileSync(built);
    const b = readFileSync(committed);
    if (a.length !== b.length || !a.equals(b)) {
        outOfSync.push(
            `${name}（dist ${a.length}B ≠ pylightcharts/js ${b.length}B）`);
    }
}
for (const name of committedChunks) {
    if (!distChunks.includes(name)) missingDist.push(name);
}

if (missingJs.length) {
    console.error(`✗ 缺少已提交的 chunk：${missingJs.join(', ')}`);
}
if (missingPostbuild.length) {
    console.error(`✗ postbuild steps 未登记：${missingPostbuild.join(', ')}`);
}
if (outOfSync.length) {
    console.error('✗ dist 与 pylightcharts/js 不一致：');
    for (const line of outOfSync) console.error(`  - ${line}`);
}
if (missingDist.length) {
    console.error(`✗ jslib/dist 缺少已提交的 chunk：${missingDist.join(', ')}`);
}
if (missingJs.length || missingPostbuild.length
        || outOfSync.length || missingDist.length) process.exit(1);
console.log(`✓ 所有懒加载 chunk 已就绪并登记（dist / 提交产物 ${distChunks.length} 个一致）`);
