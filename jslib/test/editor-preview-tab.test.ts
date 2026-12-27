/**
 * 预览标签页（用户 2026-12-25）
 *
 * * 预览是标签条里的**标签**（`预览 · README.md`，可拖到另一个分屏 ✓）
 * * ★ **每条 md 各一个预览页**（`previewTabs: Map<path, PreviewTab>`）——
 *   以前全局只存一个 `previewTabPath` → 再开第二个 md 的预览就把第一个「替换」掉 ✗
 * * 预览在某个分屏显示时，**同屏其它标签还能切**（点 md 代码标签 / PI 会话都行）✓
 * * 切走时预览层必须收起（`_syncPreview()`）—— 以前 `_activatePi` 没调 →
 *   标签是会话、内容却是预览（用户 2026-12-25 截图 ✗）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const SOURCE = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const CSS = readFileSync('src/desk/desk.css', 'utf8').replace(/\r\n/g, '\n');

let EditorPanel: any;

function fileTab(path: string, text: string): any {
    return {
        path, name: path.split('/').pop(), text, saved: text, kind: 'file',
        diagCount: 0, draftTimers: new Map(),
        editor: {
            value: text, options: { parent: new StubElement('div') },
            mount: async () => undefined,
            destroy: () => undefined, focus: () => undefined, handle: null,
        },
        button: new StubElement('button'),
    };
}

function makePanel(paths: string[] = ['README.md'], texts: Record<string, string> = {}): any {
    installDom();
    const panel: any = Object.create(EditorPanel.prototype);
    panel.open = new Map(paths.map((path) => [
        path, fileTab(path, texts[path] || '# 标题\n\n正文')]));
    for (const [, tab] of panel.open) tab.button.className = 'desk-editor-tab';
    panel.piTabs = new Map();
    panel.tabPane = new Map();
    panel.tabHistory = [];
    panel.previewTabs = new Map();
    panel.activePath = paths[0] || '';
    panel.activePi = '';
    panel.activePane = 0;
    panel.panePath = ['', ''];
    panel.paneSession = ['', ''];
    panel.panePreview = ['', ''];
    panel.splitOn = false;
    panel.splitMode = 'none';
    panel.splitCalls = [];
    panel.paneBoxA = new StubElement('div');
    panel.paneBoxB = new StubElement('div');
    panel.tabs = new StubElement('div');
    panel.tabsB = new StubElement('div');
    panel.tabBar = new StubElement('div');
    panel.tabBarB = new StubElement('div');
    panel.tabBarB.hidden = false;
    panel.host = new StubElement('div');
    panel.paneB = new StubElement('div');
    panel.paneBoxA.append(panel.tabBar, panel.host);
    panel.paneBoxB.append(panel.tabBarB, panel.paneB);
    panel.previewButton = new StubElement('button');
    panel.breakpoints = new Map();
    panel.fontPx = 12.5;
    panel.checkpointDiffState = null;
    panel.piRows = [];
    panel.piOpen = false;
    panel.options = { onCommand: () => undefined, piRoot: '' };
    panel.draftTimers = new Map();
    panel._writeStatus = () => undefined;
    panel._renderTabs = () => undefined;
    panel._syncWelcome = () => undefined;
    panel._syncButtons = () => undefined;
    panel._syncActivePane = () => undefined;
    panel._syncSymbolsButton = () => undefined;
    panel._syncStrategyButtons = () => undefined;
    panel._setProblemCount = () => undefined;
    panel._refreshOutline = () => undefined;
    panel._renderTree = () => undefined;
    panel._reportDirty = () => undefined;
    panel._revealPiSession = () => undefined;
    panel._clearDraftTimer = () => undefined;
    panel.revealInExplorer = () => undefined;
    panel.touchPiLayout = () => undefined;
    panel.resize = () => undefined;
    panel._setSplitMode = (mode: string) => {
        panel.splitCalls.push(mode);
        if (mode === 'none') {
            panel.splitOn = false;
            panel.splitMode = 'none';
        } else {
            panel.splitOn = true;
            panel.splitMode = mode;
        }
    };
    return panel;
}

/** 给 panel 挂一个 PI 会话（测试「切回会话 → 预览层要收起」✓） */
function addSession(panel: any, id: string): any {
    const element = new StubElement('div');
    const tab = {
        id, name: 'PI 会话', button: new StubElement('button'),
        chat: {
            element, focus: () => undefined, scrollToBottom: () => undefined,
        },
    };
    element.className = 'desk-pi-chat';
    panel.piTabs.set(id, tab);
    return tab;
}

const previewOf = (panel: any, path: string) => panel.previewTabs.get(path);

describe('预览标签页：打开 / 并存 / 同屏切换', () => {
    it('md 文件 → 预览按钮一直可用（没开预览也能点）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel._syncPreview();
        expect(panel.previewButton.style.display).toBe('');
        expect(panel.previewButton.disabled).toBe(false);
    });

    it('非 md 文件 → 按钮隐藏 + 置灰 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.py'], { 'a.py': 'print(1)' });
        panel._syncPreview();
        expect(panel.previewButton.style.display).toBe('none');
        expect(panel.previewButton.disabled).toBe(true);
    });

    it('打开预览：没分屏 → 先左右分屏，预览开在**右边（pane 1）**✓',
        async () => {
            ({ EditorPanel } = await import('../src/desk/editor-panel'));
            const panel = makePanel();
            panel.panePath[0] = 'README.md';
            panel._onPreviewButton();
            expect(panel.splitCalls).toEqual(['h']);        // 默认左右分屏 ✓
            expect(panel.panePreview[1]).toBe('README.md');
            expect(panel.panePreview[0]).toBe('');
            const preview = previewOf(panel, 'README.md');
            expect(preview).toBeTruthy();
            expect(preview.view.parentNode).toBe(panel.paneBoxB);
            expect(preview.view.style.display).toBe('');
            expect(preview.view.innerHTML).toContain('标题');
            // 右边那格的编辑器被预览盖住，左边照常显示 ✓
            expect(panel.paneB.style.display).toBe('none');
            expect(panel.host.style.display).toBe('');
        });

    it('已经分屏（上下）→ 不再切分屏，预览开在**下边（pane 1）**✓',
        async () => {
            ({ EditorPanel } = await import('../src/desk/editor-panel'));
            const panel = makePanel();
            panel.splitOn = true;
            panel.splitMode = 'v';
            panel._onPreviewButton();
            expect(panel.splitCalls).toEqual([]);
            expect(panel.panePreview[1]).toBe('README.md');
        });

    it('★ 两条 md → **各一个预览标签，互不替换**（用户 2026-12-25 要求）',
        async () => {
            ({ EditorPanel } = await import('../src/desk/editor-panel'));
            const panel = makePanel(['README.md', 'notes.md'],
                { 'notes.md': '# 第二篇\n\n内容' });
            panel.panePath[0] = 'README.md';
            panel._onPreviewButton();
            panel.activePath = 'notes.md';
            panel._onPreviewButton();
            // 两个预览页都还在 ✓
            expect([...panel.previewTabs.keys()].sort())
                .toEqual(['README.md', 'notes.md']);
            expect(previewOf(panel, 'README.md').button)
                .not.toBe(previewOf(panel, 'notes.md').button);
            expect(previewOf(panel, 'README.md').view)
                .not.toBe(previewOf(panel, 'notes.md').view);
            // 两个标签按钮都在右侧那格的标签条里（同屏切换 ✓）
            panel._syncPreviewTabs();
            expect(previewOf(panel, 'README.md')
                .button.parentNode).toBe(panel.tabsB);
            expect(previewOf(panel, 'notes.md')
                .button.parentNode).toBe(panel.tabsB);
            // 同一时刻那一格显示一个（后开的那个）✓
            expect(panel.panePreview[1]).toBe('notes.md');
            const first = previewOf(panel, 'README.md');
            expect(first.view.style.display).toBe('none');
            // 点回第一个预览标签 → 切过去，第二个收起 ✓
            panel._activatePreviewTab('README.md');
            expect(panel.panePreview[1]).toBe('README.md');
            expect(previewOf(panel, 'README.md').view.style.display).toBe('');
            expect(previewOf(panel, 'notes.md').view.style.display)
                .toBe('none');
        });

    it('同屏其它标签能切（点 md 代码标签 → 回到代码页）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['README.md', 'notes.md']);
        panel.panePath[0] = 'README.md';
        panel._onPreviewButton();
        expect(panel.panePreview[1]).toBe('README.md');
        panel._activate('README.md', 1);
        expect(panel.panePreview[1]).toBe('');
        expect(panel.paneB.style.display).toBe('');      // 编辑器回来 ✓
        expect(previewOf(panel, 'README.md').view.style.display).toBe('none');
        // 切到同屏的另一个文件也一样 ✓
        panel._activate('notes.md', 1);
        expect(panel.panePreview[1]).toBe('');
        expect(panel.panePath[1]).toBe('notes.md');
    });

    it('★ 切到 PI 会话 → 预览层必须收起（用户 2026-12-25 截图 bug）',
        async () => {
            ({ EditorPanel } = await import('../src/desk/editor-panel'));
            const panel = makePanel();
            const session = addSession(panel, 's1');
            panel.panePath[0] = 'README.md';
            // 预览开在**左边**（pane 0）—— 截图里那种情况
            panel.splitOn = true;
            panel.panePreview[0] = 'README.md';
            panel._ensurePreviewTab('README.md');
            panel._syncPreview();
            expect(previewOf(panel, 'README.md').view.style.display).toBe('');
            expect(panel.host.style.display).toBe('none');
            // 点会话标签（同一格）
            panel._activatePi('s1');
            expect(panel.panePreview[0]).toBe('');
            expect(previewOf(panel, 'README.md').view.style.display)
                .toBe('none');
            expect(panel.host.style.display).toBe('');    // 会话页露出来 ✓
            expect(session.chat.element.parentNode).toBe(panel.host);
        });

    it('预览标签能**拖到另一个分屏**（pane 1 → pane 0）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.panePath[0] = 'README.md';
        panel._onPreviewButton();
        expect(panel.panePreview[1]).toBe('README.md');
        panel._moveTabToPane('preview:README.md', 0);
        expect(panel.panePreview[0]).toBe('README.md');
        expect(panel.panePreview[1]).toBe('');
        expect(previewOf(panel, 'README.md').view.parentNode)
            .toBe(panel.paneBoxA);
        expect(panel.host.style.display).toBe('none');
        expect(panel.paneB.style.display).toBe('');
    });

    it('`Ctrl+Shift+V`：开 → 收起（那个分屏换回代码页）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.panePath[0] = 'README.md';
        panel._togglePreview();
        expect(panel.panePreview[1]).toBe('README.md');
        panel._togglePreview();
        expect(panel.panePreview[1]).toBe('');
        // 预览页收起了（内容不再显示 ✓）
        expect(previewOf(panel, 'README.md').view.style.display).toBe('none');
        // 右格只有预览页 → 空了就退出分屏（不留半块白页 ✓）
        expect(panel.splitOn).toBe(false);
        // 预览标签页**还在**（再点「预览」能切回来 ✓）
        expect(panel.previewTabs.has('README.md')).toBe(true);
    });

    it('关掉 md 文件 → 它的预览页一起没（别的预览不动 ✓）', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['README.md', 'notes.md'],
            { 'notes.md': '# 第二篇' });
        panel.panePath[0] = 'README.md';
        panel._onPreviewButton();
        panel.activePath = 'notes.md';
        panel._onPreviewButton();
        expect(panel.previewTabs.size).toBe(2);
        panel._closeTab('notes.md', true);
        expect([...panel.previewTabs.keys()]).toEqual(['README.md']);
        expect(panel.panePreview[1]).toBe('README.md');   // 另一个预览还显示着 ✓
        // 再把 README 也关掉 → 右边那格空了 → **退出分屏**（不留半块白页 ✓）
        panel._closeTab('README.md', true);
        expect(panel.previewTabs.size).toBe(0);
        expect(panel.panePreview).toEqual(['', '']);
        expect(panel.splitOn).toBe(false);
        expect(panel.splitCalls).toContain('none');
    });

    it('预览标签的 × → 关掉预览，那一格换回 md 代码页 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.panePath[0] = 'README.md';
        panel._onPreviewButton();
        panel._closePreviewTab('README.md');
        expect(panel.previewTabs.size).toBe(0);
        expect(panel.panePreview).toEqual(['', '']);
        expect(previewOf(panel, 'README.md')).toBeUndefined();
        expect(panel.splitOn).toBe(false);      // 右格空了 → 退出分屏 ✓
    });

    it('预览内容跟着编辑器改（`_onChange` 刷新它自己那个预览页）✓',
        async () => {
            ({ EditorPanel } = await import('../src/desk/editor-panel'));
            const panel = makePanel();
            panel.panePath[0] = 'README.md';
            panel._onPreviewButton();
            const preview = previewOf(panel, 'README.md');
            panel._onChange('README.md', '# 改过了');
            await new Promise((resolve) => setTimeout(resolve, 260));
            expect(preview.view.innerHTML).toContain('改过了');
            expect(preview.html).toBe('# 改过了');
        });
});

describe('预览标签页：源码层面（实现方式）', () => {
    it('★ 每条 md 一个预览页（`previewTabs` 是 Map，不是单个 path）✓', () => {
        expect(SOURCE).toContain(
            'private readonly previewTabs = new Map<string, PreviewTab>();');
        expect(SOURCE).not.toContain('private previewTabPath =');
        expect(SOURCE).not.toContain('private previewTabBtn');
        expect(SOURCE).not.toContain('private previewPane');
    });

    it('`_syncPreview` 按**每条 md** 显示 / 收起自己的预览页 ✓', () => {
        const at = SOURCE.indexOf('private _syncPreview(): void {');
        expect(at).toBeGreaterThan(-1);
        const block = SOURCE.slice(at, at + 2600);
        expect(block).toContain('for (const [path, preview] of this.previewTabs)');
        expect(block).toContain('preview.view.style.display = \'none\';');
        expect(block).toContain('preview.view.style.display = \'\';');
    });

    it('★ 切标签（`_activate` / `_activatePi` / quiet 切换）都会 `_syncPreview()` ✓',
        () => {
            const at = SOURCE.indexOf('private _activatePi(');
            const piBlock = SOURCE.slice(at, at + 2400);
            expect(piBlock).toContain('this.panePreview[target] = \'\';');
            expect(piBlock).toContain('this._syncPreview();');
            const atFile = SOURCE.indexOf(
                'private _activate(path: string, pane?: number,');
            const fileBlock = SOURCE.slice(atFile, atFile + 3400);
            expect(fileBlock).toContain('this._syncPreview();');
            const atQuiet = SOURCE.indexOf('private _showTabInPaneQuiet(');
            const quietBlock = SOURCE.slice(atQuiet, atQuiet + 2200);
            expect(quietBlock.match(/this\._syncPreview\(\);/g)?.length)
                .toBeGreaterThanOrEqual(3);
        });

    it('预览标签可拖动（绑定 `preview:<path>` 键）✓', () => {
        expect(SOURCE).toContain(
            'this._bindTabDrag(button, this._previewKey(file));');
        const at = SOURCE.indexOf('private _moveTabToPane(');
        const block = SOURCE.slice(at, at + 2600);
        expect(block).toContain("text.startsWith('preview:')");
    });

    it('空分屏自动收起（一个标签都没有了 → 退出分屏）✓', () => {
        const at = SOURCE.indexOf('private _restorePaneView(');
        const block = SOURCE.slice(at, at + 1200);
        expect(block).toContain("this._setSplitMode('none')");
    });

    it('CSS：`.solo` 铺满整格（不再占右半 46%）✓', () => {
        expect(CSS).toContain('.desk-editor-preview.solo {');
        expect(CSS).toContain('flex: 1 1 auto;');
        expect(CSS).toContain('.desk-editor-btn:disabled');
    });
});
