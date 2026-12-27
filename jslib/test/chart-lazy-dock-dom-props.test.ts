/**
 * 懒加载图表控件（AccountDock）的 **DOM 属性** 也要给占位元素 ✓（用户 2026-12-26）
 *
 * 现象（验收日志）：
 *   `js: Uncaught TypeError: this.dock.editorPane.appendChild is not a function`
 *   —— 从「指标和策略」页打开指标 / 策略时，`_ensureEditor()` 同步
 *   `dock.editorPane.appendChild(editor)`，而 dock chunk 还没加载 →
 *   以前只有 `element` 给占位 <div>，`editorPane` 落进「排队函数」→ 爆红 ✗
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { installDom } from './dom';

const SOURCE = readFileSync('src/desk/chart-widgets-api.ts', 'utf8')
    .replace(/\r\n/g, '\n');

describe('lazyClass 代理：DOM 属性给占位元素', () => {
    it('★ `dock.editorPane` 是 DOM（不是排队函数）→ appendChild 可用 ✓',
        async () => {
            installDom();
            const { AccountDock } =
                await import('../src/desk/chart-widgets-api');
            const dock: any = new AccountDock(() => undefined);
            expect(typeof dock.editorPane).toBe('object');
            expect(typeof dock.editorPane.appendChild).toBe('function');
            const child = document.createElement('div');
            dock.editorPane.appendChild(child);
            expect(dock.editorPane.children.length).toBe(1);
            // 其它会被当 DOM 用的面板属性同样给占位 ✓
            expect(typeof dock.accountPane.appendChild).toBe('function');
            expect(typeof dock.logPane.appendChild).toBe('function');
            expect(typeof dock.element.appendChild).toBe('function');
        });

    it('源码：domProps 含 editorPane 等 + 就绪后把子节点搬进真实元素 ✓', () => {
        expect(SOURCE).toContain("'editorPane', 'accountPane', 'logPane'");
        expect(SOURCE).toContain('const subHolders = new Map<PropertyKey, HTMLElement>();');
        expect(SOURCE).toContain('for (const [prop, holder] of subHolders)');
        expect(SOURCE).toContain("if (domProps.has(prop)) return subHolderFor(prop);");
    });

    it('非 DOM 属性仍是「排队函数」（调用会排队等 chunk）✓', async () => {
        installDom();
        const { AccountDock } = await import('../src/desk/chart-widgets-api');
        const dock: any = new AccountDock(() => undefined);
        expect(typeof dock.setTab).toBe('function');
        expect(() => dock.setTab('code')).not.toThrow();
    });
});
