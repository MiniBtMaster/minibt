/**
 * xterm.js（**真终端**渲染器）—— 单独一个 IIFE，点名才加载 ✓
 *
 * 用户 2026-12-17：编辑器里的终端要跑**真的 PowerShell / CMD**。
 *
 * 结构同 `editor-bundle.ts`（CodeMirror）：`desk.js` 是 IIFE，没法在内部做
 * 代码分割 → 这里单独打成 `desk-xterm.js`（约 500KB），
 * 第一次点开「终端」页签时由 `terminal-view.ts` 插 `<script>` 懒加载 →
 * 首屏 `desk.js` 体积不变 ✓
 *
 * 挂到 `window.DeskXterm` = `{ Terminal, FitAddon, WebLinksAddon }`
 */
import { Terminal } from '@xterm/xterm';
import { FitAddon } from '@xterm/addon-fit';
import { WebLinksAddon } from '@xterm/addon-web-links';

const api = { Terminal, FitAddon, WebLinksAddon };

(window as unknown as { DeskXterm?: typeof api }).DeskXterm = api;

export default api;
