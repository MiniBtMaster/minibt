#!/usr/bin/env node
/**
 * 校验文档里的 ```mermaid 图**能不能被 Mermaid 解析** ✓
 *
 * 为什么需要：mkdocs 只把代码块换成 `<pre class="mermaid">`，**不校验语法**；
 * 图是在浏览器里才渲染的 —— 语法错了页面上就是一颗炸弹 +
 * "Syntax error in text"（真机踩过 ✗）。这个脚本用 Mermaid 自己的 parser 提前查。
 *
 * 用法（依赖只装一次）：
 *   cd /tmp && mkdir mmd && cd mmd && npm i mermaid@11 jsdom
 *   node <repo>/scripts/check_mermaid.mjs <docs 目录> [--node_modules=<上面那个目录>]
 *
 * 退出码：0 = 全部通过；1 = 有语法错；2 = 缺依赖
 */
import fs from 'node:fs';
import path from 'node:path';
import { createRequire } from 'node:module';
import { pathToFileURL } from 'node:url';

const args = process.argv.slice(2);
const target = args.find((item) => !item.startsWith('--')) || 'minibt_docs/docs';
const modulesArg = (args.find((item) => item.startsWith('--node_modules=')) || '')
  .split('=')[1] || '';

const require = createRequire(import.meta.url);

function resolveDependency(name) {
  const roots = modulesArg ? [modulesArg] : ['.', process.cwd()];
  for (const root of roots) {
    const found = path.join(root, 'node_modules', name);
    if (fs.existsSync(found)) return found;
  }
  return '';
}

const jsdomPath = resolveDependency('jsdom');
const mermaidPath = resolveDependency('mermaid');
if (!jsdomPath || !mermaidPath) {
  console.error('缺少依赖：`npm i mermaid@11 jsdom`，或用 --node_modules=<dir> 指定');
  process.exit(2);
}

// ① 先准备好 DOM（**必须在 import mermaid 之前**：mermaid 依赖的 DOMPurify
//    加载时就会读 window，晚了会报 `DOMPurify.addHook is not a function` ✗）
const { JSDOM } = require(jsdomPath);
const dom = new JSDOM('<!doctype html><html><body></body></html>',
                      { pretendToBeVisual: true });
globalThis.window = dom.window;
globalThis.document = dom.window.document;
globalThis.SVGElement = dom.window.SVGElement;
globalThis.Element = dom.window.Element;
globalThis.HTMLElement = dom.window.HTMLElement;
globalThis.Node = dom.window.Node;
globalThis.DOMParser = dom.window.DOMParser;
globalThis.MutationObserver = dom.window.MutationObserver;
try {
  Object.defineProperty(globalThis, 'navigator',
                        { value: dom.window.navigator, configurable: true });
} catch { /* 新版 Node 的 navigator 只读，忽略 */ }

// ② mermaid 是 **ESM-only**（`"type": "module"`）→ 必须 `import(file://…)`
const mermaidModule = await import(pathToFileURL(
  path.join(mermaidPath, 'dist', 'mermaid.core.mjs')).href);
const mermaid = mermaidModule.default;
mermaid.initialize({ startOnLoad: false, securityLevel: 'strict' });

// ③ 递归找所有 md，逐个 mermaid 块 parse
function walk(dir, out = []) {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (entry.name.endsWith('.md')) out.push(full);
  }
  return out;
}

let total = 0;
let failed = 0;
for (const file of walk(target).sort()) {
  const text = fs.readFileSync(file, 'utf8').replace(/\r\n/g, '\n');
  const blocks = [...text.matchAll(/```mermaid\n([\s\S]*?)```/g)].map((m) => m[1]);
  for (let index = 0; index < blocks.length; index += 1) {
    total += 1;
    const source = blocks[index];
    const first = source.trim().split('\n')[0];
    try {
      await mermaid.parse(source);
      console.log(`OK   ${path.relative(target, file)} #${index + 1} (${first})`);
    } catch (error) {
      failed += 1;
      const message = String(error && error.message ? error.message : error)
        .split('\n').slice(0, 8).join('\n     ');
      console.log(`FAIL ${path.relative(target, file)} #${index + 1} (${first})`);
      console.log(`     ${message}`);
    }
  }
}

console.log(`\n合计 ${total} 块，失败 ${failed} 块`);
process.exit(failed ? 1 : 0);
