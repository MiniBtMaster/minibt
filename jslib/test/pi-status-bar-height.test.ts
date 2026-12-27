/**
 * PI 输入框下方状态行：**固定高度**（用户 2026-12-26）
 *
 * 现象：「正在读取剪贴板…」这类状态文字一来一去 → 有信息就撑高、没信息就收起
 * → 输入框上下跳。改成 CSS 定高（没信息也占位）+ 超长省略号 + title 全文 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';

const PAGES_CSS = readFileSync('src/desk/desk-pages.css', 'utf8')
    .replace(/\r\n/g, '\n');
const CHAT = readFileSync('src/desk/pi-chat.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('PI 状态行固定高度', () => {
    it('`.desk-pi-status` 定高 + 单行 + 省略号（没信息也占位）✓', () => {
        const at = PAGES_CSS.indexOf('.desk-pi-status {');
        expect(at).toBeGreaterThan(-1);
        const block = PAGES_CSS.slice(at, at + 420);
        expect(block).toContain('height: 16px;');
        expect(block).toContain('line-height: 16px;');
        expect(block).toContain('flex: none;');
        expect(block).toContain('overflow: hidden;');
        expect(block).toContain('white-space: nowrap;');
        expect(block).toContain('text-overflow: ellipsis;');
        // 以前只有 font-size / color / margin → 空的时候高度 0（会跳）✗
        expect(block).not.toContain('height: auto');
    });

    it('JS 里不要再去改状态行的 display / height（会破坏固定高度）✓', () => {
        expect(CHAT).not.toContain('status.style.display');
        expect(CHAT).not.toContain('status.style.height');
        expect(CHAT).not.toContain('status.hidden');
    });

    it('超长文字被省略号截断 → `title` 里有全文 ✓', () => {
        const at = CHAT.indexOf("this.status.className = 'desk-pi-status';");
        const block = CHAT.slice(at, at + 900);
        expect(block).toContain('MutationObserver');
        expect(block).toContain('this.status.title = String(this.status.textContent');
    });

    it('状态行仍在 composer 里（row 之后、fileInput 之前）✓', () => {
        expect(CHAT).toContain(
            'composer.append(this.attachBar, this.input, row, this.status,');
    });
});
