#!/usr/bin/env node
/**
 * 编辑器性能基线采集（2026-12-24）
 *
 * 在 Node 里用真实 @codemirror/state + lang-python 测量：
 *   - 1k / 10k / 50k 行 Python 文件的状态创建耗时
 *   - 单次插入事务延迟 p50 / p95（输入延迟的纯模型基线）
 *   - 进程内存增量
 *   - 编辑器 chunk gzip 体积（读取 dist）
 *
 * 用法：npm run baseline
 * 说明：Node 里没有 DOM 渲染 / 输入法 / WebView 调度，数值用于**回归对比**
 * （同一环境前后对比），不是终端用户端到端延迟。
 */
import { gzipSync } from 'node:zlib';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { EditorState } from '@codemirror/state';
import { python } from '@codemirror/lang-python';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const DIST = join(ROOT, 'dist');
const CHUNK_RE = /^desk-editor(?:-langs|-lsp|-merge|-panel|-vim)?\.js$/;

function makePython(lines) {
    const rows = [];
    for (let i = 0; i < lines; i += 1) {
        if (i % 20 === 0) rows.push(`def fn_${i}(x, y=1):`);
        else if (i % 20 === 19) rows.push('    return x + y');
        else rows.push(`    value_${i} = fn_${Math.max(0, i - i % 20)}(x, ${i})`);
    }
    return rows.join('\n');
}

function percentile(values, p) {
    const sorted = [...values].sort((a, b) => a - b);
    const index = Math.min(sorted.length - 1,
        Math.max(0, Math.ceil((p / 100) * sorted.length) - 1));
    return sorted[index];
}

function measure(lines, samples = 50) {
    const doc = makePython(lines);
    const memBefore = process.memoryUsage().heapUsed;
    const t0 = performance.now();
    let state = EditorState.create({ doc, extensions: [python()] });
    const createMs = performance.now() - t0;
    const timings = [];
    // 预热
    for (let i = 0; i < 5; i += 1) {
        state = state.update({
            changes: { from: Math.floor(state.doc.length / 2), insert: 'x' },
        }).state;
    }
    for (let i = 0; i < samples; i += 1) {
        const at = Math.floor(state.doc.length * ((i % 10) + 1) / 11);
        const start = performance.now();
        state = state.update({
            changes: { from: at, insert: 'x' },
        }).state;
        timings.push(performance.now() - start);
    }
    const memAfter = process.memoryUsage().heapUsed;
    return {
        lines,
        bytes: doc.length,
        createMs: Number(createMs.toFixed(2)),
        p50Ms: Number(percentile(timings, 50).toFixed(3)),
        p95Ms: Number(percentile(timings, 95).toFixed(3)),
        maxMs: Number(Math.max(...timings).toFixed(3)),
        heapDeltaMb: Number(((memAfter - memBefore) / 1024 / 1024).toFixed(1)),
    };
}

console.log('## 编辑器性能基线（Node / CodeMirror State，无 DOM）\n');
console.log('| 文件行数 | 文档字节 | 创建状态 ms | 插入 p50 ms | 插入 p95 ms | 最大 ms | 堆增量 MB |');
console.log('|---:|---:|---:|---:|---:|---:|---:|');
for (const lines of [1000, 10000, 50000]) {
    const row = measure(lines);
    console.log(`| ${row.lines} | ${row.bytes} | ${row.createMs} | ${row.p50Ms} | ${row.p95Ms} | ${row.maxMs} | ${row.heapDeltaMb} |`);
}

console.log('\n## 编辑器产物 gzip 体积\n');
console.log('| 文件 | gzip KB | 默认加载 |');
console.log('|---|---:|---|');
let total = 0;
if (existsSync(DIST)) {
    for (const name of readdirSync(DIST).filter((n) => CHUNK_RE.test(n)).sort()) {
        const kb = gzipSync(readFileSync(join(DIST, name)), { level: 9 }).length / 1024;
        const optional = name === 'desk-editor-vim.js';
        if (!optional) total += kb;
        console.log(`| ${name} | ${kb.toFixed(1)} | ${optional ? '否（可选懒加载）' : '按需懒加载'} |`);
    }
}
console.log(`\n- 编辑器默认按需 chunk gzip 合计：**${total.toFixed(1)} KB**（预算 400 KB）`);
console.log(`- 生成时间：${new Date().toISOString()}`);
