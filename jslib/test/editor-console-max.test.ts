/**
 * 终端工具栏（用户 2026-12-19）✓
 *
 * 1. 控制台页签条（终端 / REPL + 清屏 … ×）**只要刚好装下按钮那么高**
 *    → CSS 定死 24px（按钮 20px），不再被撑成一整条
 * 2. × **左边**多一个「放大 / 恢复」按钮：
 *    放大 = 编辑区（终端 ~ 上方工具栏之间那块）隐藏、终端占满；
 *    再点一次 = 编辑区回来 + 高度回到之前拖好的那个值
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const PANEL = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const CSS = (readFileSync('src/desk/desk.css', 'utf8')
    + readFileSync('src/desk/desk-pages.css', 'utf8'))
    .replace(/\r\n/g, '\n');

let EditorPanel: any;

/** 只建「控制台放大」要用的那几个字段（不跑整个构造函数 ✓） */
function makePanel(): any {
    installDom();
    const panel: any = Object.create(EditorPanel.prototype);
    panel.consoleOn = true;
    panel.consoleMax = false;
    panel.consoleHeight = 220;
    panel.consoleTab = 'terminal';
    panel.consolePane = new StubElement('div');
    panel.consolePane.className = 'desk-editor-repl desk-editor-console';
    panel.consolePane.style.height = '220px';
    panel.editorBody = new StubElement('div');
    panel.editorBody.className = 'desk-editor-body';
    panel.consoleMaxButton = new StubElement('button');
    panel.consoleMaxButton.className = 'desk-editor-btn desk-editor-console-max';
    panel.consoleMaxButton.textContent = '⤢';
    panel.xtermView = null;
    panel.options = { onCommand: () => undefined };
    return panel;
}

describe('要求 1：控制台页签条刚好装下按钮', () => {
    it('head 定死 24px，按钮 20px（不再是「一整行空着」✓）', () => {
        const head = /\.desk-editor-console-head\s*\{[^}]*\}/.exec(CSS);
        expect(head).toBeTruthy();
        expect(head![0]).toMatch(/height:\s*24px/);
        expect(head![0]).toMatch(/min-height:\s*24px/);
        expect(head![0]).toMatch(/max-height:\s*24px/);
        // 以前是 `padding: 3px 8px 0`（下面留空）→ 现在上下不留空
        expect(head![0]).not.toMatch(/padding:\s*3px/);
        expect(head![0]).toMatch(/padding:\s*0 8px/);
        const btn = /\.desk-editor-console-head\s*>\s*button\s*\{[^}]*\}/.exec(CSS);
        expect(btn).toBeTruthy();
        expect(btn![0]).toMatch(/height:\s*20px/);
        // 动作组里的按钮也统一 20px（和页签一样高 ✓）
        expect(CSS).toMatch(/\.desk-editor-console-actions\s*>\s*button\s*\{[^}]*height:\s*20px/);
    });
});

describe('要求 2：× 左边的「放大 / 恢复」按钮', () => {
    it('按钮就在关闭按钮左边（append 顺序 ✓）', () => {
        expect(PANEL).toContain(
            'consoleHead.append(consoleActions, expandBtn, consoleClose);');
        expect(PANEL).toContain("expandBtn.classList.add('desk-editor-console-max')");
        // 放大按钮创建在 consoleClose 之后（同一个作用域里 ✓）
        expect(PANEL.indexOf('const expandBtn'))
            .toBeGreaterThan(PANEL.indexOf('const consoleClose'));
        expect(PANEL.indexOf('const expandBtn'))
            .toBeLessThan(PANEL.indexOf('consoleHead.append(consoleActions, expandBtn'));
    });

    it('点一下放大：编辑区隐藏 + 终端占满 + 按钮变「恢复」✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel._toggleConsoleMax();
        expect(panel.consoleMaxed).toBe(true);
        // 终端交给 flex 撑满（写死高度清掉 ✓）
        expect(panel.consolePane.classList.contains('desk-editor-console-maxed'))
            .toBe(true);
        expect(panel.consolePane.style.height).toBe('');
        // 编辑区（终端 ~ 上方工具栏那块）藏起来 ✓
        expect(panel.editorBody.style.display).toBe('none');
        // 按钮显示成「恢复」✓
        expect(panel.consoleMaxButton.textContent).toBe('⤡');
        expect(panel.consoleMaxButton.classList.contains('on')).toBe(true);
        expect(panel.consoleMaxButton.title).toContain('恢复');
    });

    it('再点一下恢复：编辑区回来 + 高度回到 drag 好的那个值 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.consoleHeight = 340;           // 用户拖到 340px
        panel._toggleConsoleMax();
        panel._toggleConsoleMax();
        expect(panel.consoleMaxed).toBe(false);
        expect(panel.consolePane.classList.contains('desk-editor-console-maxed'))
            .toBe(false);
        expect(panel.consolePane.style.height).toBe('340px');
        expect(panel.editorBody.style.display).toBe('');
        expect(panel.consoleMaxButton.textContent).toBe('⤢');
        expect(panel.consoleMaxButton.classList.contains('on')).toBe(false);
    });

    it('放大的 CSS：占满（flex:1）+ 拖动条隐藏 ✓', () => {
        expect(CSS).toMatch(/\.desk-editor-console-maxed\s*\{[^}]*flex:\s*1 1 auto/);
        expect(CSS).toMatch(/\.desk-editor-console-maxed\s*\{[^}]*max-height:\s*none/);
        expect(CSS)
            .toMatch(/\.desk-editor-console-maxed \.desk-editor-console-resize\s*\{[^}]*display:\s*none/);
    });
});
