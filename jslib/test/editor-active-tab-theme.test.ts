/**
 * 当前标签（文件 / 会话）用**主题色半透明底**，每个分屏各一个（用户 2026-12-25）
 *
 * 以前：`on` 只给全局 `activePath` 那个文件（分屏时另一个分屏没底色），
 *       PI 会话标签**从来没打过 `on`** ✗
 * 现在：`_paneActiveKeys()` 算出每个分屏当前显示的标签 → 文件 / 会话都给 `on`；
 *       切走后自动去掉 `on`（恢复灰底）✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const SRC = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');

let EditorPanel: any;

function btn(): any {
    const node = new StubElement('button');
    return node;
}

function makePanel(files: string[], sessions: string[]): any {
    installDom();
    const panel: any = Object.create(EditorPanel.prototype);
    panel.open = new Map(files.map((path) => [path, {
        path, name: path, text: 'a', saved: 'a', button: btn(), editor: null,
    }]));
    panel.piTabs = new Map(sessions.map((id) => [id, {
        id, name: id, button: btn(), chat: {},
    }]));
    panel.panePath = ['', ''];
    panel.paneSession = ['', ''];
    panel.panePreview = ['', ''];
    panel.activePath = '';
    panel.activePi = '';
    panel.activePane = 0;
    panel.splitOn = false;
    panel.previewTabs = new Map();
    panel.root = null;
    panel._syncTabStrips = () => undefined;
    panel._syncTabBar = () => undefined;
    panel._syncPreviewTabs = () => undefined;
    panel._revealTab = () => undefined;
    panel._syncButtons = () => undefined;
    panel._reportDirty = () => undefined;
    return panel;
}

function isOn(panel: any, key: string): boolean {
    const node = panel.open.get(key) || panel.piTabs.get(key);
    return !!node && node.button.classList.contains('on');
}

describe('当前标签：主题色底（每个分屏各一个）', () => {
    it('单屏：当前文件的标签 `on`，其它不是 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.md', 'b.ts'], []);
        panel.panePath[0] = 'a.md';
        panel.activePath = 'a.md';
        panel._renderTabs();
        expect(isOn(panel, 'a.md')).toBe(true);
        expect(isOn(panel, 'b.ts')).toBe(false);
    });

    it('切到另一个标签 → 前一个恢复（不再 `on`）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.md', 'b.ts'], []);
        panel.panePath[0] = 'a.md';
        panel._renderTabs();
        expect(isOn(panel, 'a.md')).toBe(true);
        panel.panePath[0] = 'b.ts';
        panel._renderTabs();
        expect(isOn(panel, 'a.md')).toBe(false);
        expect(isOn(panel, 'b.ts')).toBe(true);
    });

    it('PI 会话标签也吃这一套（以前从没 `on` ✗）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.md'], ['s1', 's2']);
        panel.paneSession[0] = 's1';
        panel._renderTabs();
        expect(isOn(panel, 's1')).toBe(true);
        expect(isOn(panel, 's2')).toBe(false);
        expect(isOn(panel, 'a.md')).toBe(false);
    });

    it('分屏：两个分屏各自的当前标签都是 `on` ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.md', 'b.ts', 'c.py'], []);
        panel.splitOn = true;
        panel.panePath[0] = 'a.md';
        panel.panePath[1] = 'b.ts';
        panel._renderTabs();
        expect(isOn(panel, 'a.md')).toBe(true);
        expect(isOn(panel, 'b.ts')).toBe(true);
        expect(isOn(panel, 'c.py')).toBe(false);
    });

    it('分屏：一格是会话、一格是文件 → 两个都 `on` ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.md'], ['s1']);
        panel.splitOn = true;
        panel.panePath[0] = 'a.md';
        panel.paneSession[1] = 's1';
        panel._renderTabs();
        expect(isOn(panel, 'a.md')).toBe(true);
        expect(isOn(panel, 's1')).toBe(true);
    });

    it('预览标签正显示 → pane 0 高亮的是预览（不是代码标签）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.md'], []);
        panel.panePath[0] = 'a.md';
        panel.previewTabPath = 'a.md';
        // 预览正在 pane 0 显示（panePath 让位给 panePreview ✓）
        panel.panePreview[0] = 'a.md';
        expect([...panel._paneActiveKeys()]).toEqual(['preview:a.md']);
        panel.panePreview[0] = '';
        expect([...panel._paneActiveKeys()]).toEqual(['file:a.md']);
    });

    it('CSS：`.desk-editor-tab.on` 用主题色 + 透明度（color-mix + transparent）✓',
        () => {
            const at = SRC.indexOf('.desk-editor-tab.on {');
            expect(at).toBeGreaterThan(-1);
            const block = SRC.slice(at, at + 320);
            expect(block).toContain('color-mix(in srgb, var(--desk-accent)');
            expect(block).toContain('transparent');
        });
});
