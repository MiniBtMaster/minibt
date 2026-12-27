#!/usr/bin/env node
/**
 * 全量前构建（2026-12-24 / 2026-12-26 加固）
 *
 * 为什么不用单进程 `rollup -c`?
 *   多入口 + TypeScript 插件 + terser 在单个 Node 进程里累计内存，30 个入口
 *   全跑完会超过 4GB heap → OOM。这里每个入口用**独立子进程**构建（内存及时释放）。
 *
 * ★ 2026-12-26 加固（用户实测踩到两类坑）：
 *   1. **内存不足时并发 2 会卡死**（子进程 CPU 不再增长，构建永远不结束）→
 *      按 `os.freemem()` **自适应并发**：可用 < 3.5GB 就串行，heap 也自动降到 1600；
 *   2. 单个入口偶尔**超时挂住**（还会 `WinError 1455 页面文件太小`）→
 *      每个入口带**超时 + 重试**（超时先 SIGKILL 子进程，重试时再降一档 heap）。
 *
 * 环境变量：
 *   BUILD_JOBS        并发数（覆盖自适应；1 = 串行最稳）
 *   BUILD_HEAP_MB     子进程 heap 上限（覆盖自适应）
 *   BUILD_TIMEOUT_MS  单个入口超时（默认 240000 = 4 分钟）
 *   BUILD_RETRIES     失败/超时后重试次数（默认 1）
 *   BUILD_ONLY        只建这些下标（逗号分隔，例如 `0,6,47`）
 */
import { spawn } from 'node:child_process';
import { dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import os from 'node:os';
import configs from '../rollup.config.mjs';

const ROOT = dirname(fileURLToPath(import.meta.url)) + '/..';
const total = Array.isArray(configs) ? configs.length : 0;
if (!total) {
    console.error('[build] no rollup configs found');
    process.exit(1);
}

const freeMb = Math.floor(os.freemem() / (1024 * 1024));
const LOW_MEM_MB = 3500;
const lowMem = freeMb < LOW_MEM_MB;

const jobs = Math.max(1, Math.min(total, Math.floor(
    Number(process.env.BUILD_JOBS || 0) || (lowMem ? 1 : 2))));
const heap = String(Math.floor(
    Number(process.env.BUILD_HEAP_MB || 0) || (lowMem ? 1600 : 2560)));
const timeoutMs = Math.max(60000, Math.floor(
    Number(process.env.BUILD_TIMEOUT_MS || 0) || 240000));
const retries = Math.max(0, Math.min(3, Math.floor(
    Number(process.env.BUILD_RETRIES ?? 1) || 0)));

// ★ 2026-12-26：`BUILD_ONLY` 为空时 `''.split(',')` = `['']`、`Number('')` = 0
//   → only = [0] → **全量构建只建第 0 个入口**（`npm run build` 实际只出
//   desk.js ✗）→ 先滤掉空串再转数字 ✓
const only = String(process.env.BUILD_ONLY || '')
    .split(',').map((item) => item.trim())
    .filter((item) => item !== '')
    .map((item) => Number(item))
    .filter((item) => Number.isInteger(item) && item >= 0 && item < total);
const queue = only.length ? only : Array.from({ length: total }, (_, i) => i);

console.log(`[build] ${queue.length}/${total} 个入口 · 并发 ${jobs} · `
    + `heap ${heap}MB · 超时 ${Math.round(timeoutMs / 1000)}s · 重试 ${retries}`
    + ` · 空闲内存 ${freeMb}MB${lowMem ? '（偏低 → 已降并发）' : ''}`);

function runOnce(index, heapMb) {
    return new Promise((resolve) => {
        const started = Date.now();
        const child = spawn(
            process.execPath,
            [`--max-old-space-size=${heapMb}`,
             'scripts/build-one.mjs', String(index)],
            { cwd: ROOT, stdio: ['ignore', 'pipe', 'pipe'], env: process.env });
        let killed = false;
        const timer = setTimeout(() => {
            killed = true;
            try { child.kill('SIGKILL'); } catch { /* ignore */ }
        }, timeoutMs);
        child.stdout.on('data', (chunk) => process.stdout.write(chunk));
        child.stderr.on('data', (chunk) => process.stderr.write(chunk));
        child.on('error', () => {
            clearTimeout(timer);
            resolve({ ok: false, timedOut: killed, ms: Date.now() - started });
        });
        child.on('exit', (code) => {
            clearTimeout(timer);
            resolve({ ok: code === 0, timedOut: killed,
                ms: Date.now() - started });
        });
    });
}

async function buildOne(index) {
    let heapMb = Number(heap);
    for (let attempt = 0; attempt <= retries; attempt += 1) {
        const result = await runOnce(index, heapMb);
        if (result.ok) {
            console.log(`[build] #${index} ok (${(result.ms / 1000).toFixed(1)}s`
                + `${attempt ? ` · 第 ${attempt + 1} 次` : ''})`);
            return true;
        }
        console.warn(`[build] #${index} ${result.timedOut ? '超时' : '失败'}`
            + `（${(result.ms / 1000).toFixed(1)}s · heap ${heapMb}MB`
            + `${attempt < retries ? ' → 降一档重试' : ''}）`);
        heapMb = Math.max(1200, Math.round(heapMb * 0.75));
    }
    return false;
}

let cursor = 0;
let failed = 0;
let done = 0;
const failedIndexes = [];
const startedAll = Date.now();
async function worker() {
    while (cursor < queue.length) {
        const index = queue[cursor];
        cursor += 1;
        const ok = await buildOne(index);
        done += 1;
        if (!ok) {
            failed += 1;
            failedIndexes.push(index);
        }
        console.log(`[build] 进度 ${done}/${queue.length}`
            + `（已用 ${((Date.now() - startedAll) / 1000).toFixed(0)}s）`);
    }
}
await Promise.all(Array.from({ length: jobs }, () => worker()));
if (failed) {
    console.error(`[build] ${failed} 个入口失败：${failedIndexes.join(', ')}`
        + '（可单独重跑：BUILD_ONLY='
        + failedIndexes.join(',') + ' npm run build）');
    process.exit(1);
}
console.log(`[build] all ${queue.length} entries built`
    + `（${((Date.now() - startedAll) / 1000).toFixed(0)}s）`);
