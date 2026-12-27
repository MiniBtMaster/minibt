/**
 * **真分屏**（用户 2026-12-18 要求）✓
 *
 * 1. 一个 pane = 标签条 + 编辑器；两个 pane 就有两套（`tabPane` 记归属）
 * 2. 标签只在它自己的 pane 里打开（`_resolvePane` 按归属）
 * 3. 分隔条可拖动改大小（`_applySplitRatio` / `_bindPaneDivider`）
 * 4. 标签可拖到另一个 pane（`_moveTabToPane` / `_bindPaneDrop`）
 * 5. 点回答里的「文件已更改」→ 左右分屏并在另一个 pane 打开
 * 6. 跟随 PI 助手 → 同样分屏在另一个 pane 追踪（只 PI 页）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

let EditorPanel: any;

const SOURCE = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');

/** 只放「分屏」相关的字段（Object.create 不跑类字段 → 手动给 ✓） */
function makePanel(): any {
    installDom();
    const panel: any = Object.create(EditorPanel.prototype);
    panel.tabPane = new Map();
    panel.previewTabs = new Map();
    panel.open = new Map();
    panel.piTabs = new Map();
    panel.panePath = ['', ''];
    panel.paneSession = ['', ''];
    panel.panePreview = ['', ''];
    panel.activePane = 0;
    panel.activePath = '';
    panel.activePi = '';
    panel.splitOn = false;
    panel.splitMode = 'none';
    panel.splitRatio = 0.5;
    panel.pendingPane = -1;
    panel.draggingTab = '';
    panel.panesWrap = new StubElement('div');
    panel.paneBoxA = new StubElement('div');
    panel.paneBoxB = new StubElement('div');
    panel.paneDivider = new StubElement('div');
    panel.tabs = new StubElement('div');
    panel.tabsB = new StubElement('div');
    panel.tabBar = new StubElement('div');
    panel.tabBarB = new StubElement('div');
    panel.host = new StubElement('div');
    panel.paneB = new StubElement('div');
    panel.status = new StubElement('div');
    panel.root = '';
    panel.calls = [];
    panel.status_notes = [];
    panel._activate = (path: string, pane?: number) => {
        panel.calls.push(['file', path, pane]);
    };
    panel._activatePi = (id: string, pane?: number) => {
        panel.calls.push(['pi', id, pane]);
    };
    panel._renderTabs = () => undefined;
    panel._syncActivePane = () => undefined;
    panel.resize = () => undefined;
    panel._writeStatus = (text: string) => panel.status_notes.push(text);
    return panel;
}

describe('真分屏：数据模型与归属', () => {
    it('标签 key / 归属读写 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        expect(panel._tabKeyOfFile('a.py')).toBe('file:a.py');
        expect(panel._tabKeyOfPi('s1')).toBe('pi:s1');
        // 默认都在 pane 0 ✓
        expect(panel._paneOfTab('file:a.py')).toBe(0);
        panel._setTabPane('file:a.py', 1);
        expect(panel._paneOfTab('file:a.py')).toBe(1);
        panel._setTabPane('file:a.py', 0);
        expect(panel._paneOfTab('file:a.py')).toBe(0);
        expect(panel.tabPane.size).toBe(0);          // pane 0 不留记录 ✓
    });

    it('_resolvePane：不指定 → 用归属（要求 2）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = true;
        panel._setTabPane('file:a.py', 1);
        expect(panel._resolvePane('file:a.py', undefined)).toBe(1);
        // 显式指定别的 pane → 归属改过去 ✓
        expect(panel._resolvePane('file:a.py', 0)).toBe(0);
        expect(panel._paneOfTab('file:a.py')).toBe(0);
    });

    it('没分屏时 → 一律 pane 0（不能放到 pane 1）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = false;
        expect(panel._resolvePane('file:a.py', 1)).toBe(0);
        expect(panel._paneOfTab('file:a.py')).toBe(0);
    });

    it('_tabStrip / _tabBarOf：两个 pane 各自的容器 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        expect(panel._tabStrip(0)).toBe(panel.tabs);
        expect(panel._tabStrip(1)).toBe(panel.tabsB);
        expect(panel._tabBarOf(0)).toBe(panel.tabBar);
        expect(panel._tabBarOf(1)).toBe(panel.tabBarB);
    });
});

describe('要求 1：一个 pane = 标签条 + 编辑器', () => {
    it('DOM：paneBoxA = tabBar + host，paneBoxB = tabBarB + paneB ✓', () => {
        expect(SOURCE).toContain(
            'this.paneBoxA.append(this.tabBar, this.host);');
        expect(SOURCE).toContain(
            'this.paneBoxB.append(this.tabBarB, this.paneB);');
        // 分隔条夹在两个 pane 中间 ✓
        expect(SOURCE).toContain(
            'paneWrap.append(this.paneBoxA, this.paneDivider, this.paneBoxB);');
    });

    it('CSS：每个 pane 是一列（标签条 + 编辑器），h 行 / v 列 ✓', () => {
        expect(SOURCE).toContain('.desk-editor-pane { flex: 1 1 0;');
        expect(SOURCE).toContain('.desk-editor-panes[data-split="v"]');
        expect(SOURCE).toContain('flex-direction: column; }');
        expect(SOURCE).toContain('.desk-editor-pane > .desk-editor-host');
    });

    it('_syncTabStrips：把标签按钮放进它所属 pane 的标签条 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        const buttonA = new StubElement('button');
        const buttonB = new StubElement('button');
        const piButton = new StubElement('button');
        panel.open.set('a.py', { button: buttonA });
        panel.open.set('b.py', { button: buttonB });
        panel.piTabs.set('s1', { button: piButton });
        panel._setTabPane('file:b.py', 1);
        panel._setTabPane('pi:s1', 1);
        panel._syncTabStrips();
        expect(buttonA.parentElement).toBe(panel.tabs);
        expect(buttonB.parentElement).toBe(panel.tabsB);
        expect(piButton.parentElement).toBe(panel.tabsB);
    });
});

describe('要求 2：标签只在自己的 pane 里打开', () => {
    it('_activate 不传 pane → 按归属（不会跑到别的 pane）✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _activate(path: string'),
            SOURCE.indexOf('private _noteTab('));
        expect(block).toContain(
            'pane = this._resolvePane(this._tabKeyOfFile(path), pane);');
    });

    it('_activatePi 用会话标签的归属 ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _activatePi('),
            SOURCE.indexOf('private _revealPiSession('));
        expect(block).toContain('const target = this._resolvePane(');
        expect(block).toContain('this._tabKeyOfPi(tab.id)');
    });

    it('_targetPane 也按归属 ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _targetPane('),
            SOURCE.indexOf('private _syncActivePane('));
        expect(block).toContain('this._paneOfTab(this._tabKeyOfPi(id))');
    });
});

describe('要求 3：拖动分隔条改大小', () => {
    it('_applySplitRatio：pane 0 拿 flex-basis，pane 1 自适应 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = true;
        panel.splitRatio = 0.4;
        panel._applySplitRatio();
        expect(panel.paneBoxA.style.flex).toBe('0 0 40.00%');
        expect(panel.paneBoxB.style.flex).toBe('1 1 auto');
    });

    it('比例被夹在 0.15 ~ 0.85 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = true;
        panel.splitRatio = 0.02;
        panel._applySplitRatio();
        expect(panel.splitRatio).toBe(0.15);
        panel.splitRatio = 9;
        panel._applySplitRatio();
        expect(panel.splitRatio).toBe(0.85);
    });

    it('分隔条 pointerdown → 拖动改比例（上下分屏拖高度）✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _bindPaneDivider('),
            SOURCE.indexOf('private _insertSnippet('));
        expect(block).toContain('pointerdown');
        expect(block).toContain("const vertical = this.splitMode === 'v';");
        expect(block).toContain('this.splitRatio = Math.min(0.85,');
        expect(block).toContain('this._applySplitRatio();');
        expect(block).toContain('desk-resizing-split-h');
        expect(SOURCE).toContain('this._bindPaneDivider(this.paneDivider);');
    });
});

describe('要求 4：拖标签到另一个 pane', () => {
    it('_moveTabToPane：改归属 → 同步标签条 → 在那边打开 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = true;
        panel._syncTabStrips = () => undefined;
        panel._moveTabToPane('file:a.py', 1);
        expect(panel._paneOfTab('file:a.py')).toBe(1);
        expect(panel.calls).toEqual([['file', 'a.py', 1]]);
    });

    it('会话标签也能挪 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = true;
        panel._syncTabStrips = () => undefined;
        panel._moveTabToPane('pi:s1', 1);
        expect(panel._paneOfTab('pi:s1')).toBe(1);
        expect(panel.calls).toEqual([['pi', 's1', 1]]);
    });

    it('没分屏 → 不能挪到 pane 1 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = false;
        panel._syncTabStrips = () => undefined;
        panel._moveTabToPane('file:a.py', 1);
        expect(panel._paneOfTab('file:a.py')).toBe(0);
        expect(panel.calls).toEqual([]);
    });

    it('属于同一个 pane → 什么也不做 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = true;
        panel._syncTabStrips = () => undefined;
        panel._moveTabToPane('file:a.py', 0);
        expect(panel.calls).toEqual([]);
    });

    it('标签按钮可拖（draggable + dragstart/dragend）✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _bindTabDrag('),
            SOURCE.indexOf('private _renderTabs('));
        expect(block).toContain('button.draggable = true;');
        expect(block).toContain("addEventListener('dragstart'");
        expect(block).toContain("addEventListener('dragend'");
        expect(block).toContain("setData('text/plain', key)");
        // 两个 pane 都接了 drop ✓
        expect(SOURCE).toContain('this._bindPaneDrop(this.paneBoxA, 0);');
        expect(SOURCE).toContain('this._bindPaneDrop(this.paneBoxB, 1);');
        expect(SOURCE).toContain('drop-target');
    });
});

describe('要求 5 / 6：点「文件已更改」与跟随 → 分屏 + 另一个 pane', () => {
    it('_ensureSplitForOpen：没分屏 → 左右分屏；返回另一个 pane ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        let mode = '';
        panel._setSplitMode = (next: string) => {
            mode = next;
            panel.splitOn = next !== 'none';
        };
        panel.activePane = 0;
        expect(panel._ensureSplitForOpen()).toBe(1);
        expect(mode).toBe('h');                      // 左右分屏 ✓
        panel.activePane = 1;
        expect(panel._ensureSplitForOpen()).toBe(0);  // 已经在分屏 → 另一个 ✓
        expect(mode).toBe('h');                      // 不会重复切换 ✓
    });

    it('_openAt(split=true)：先分屏 + 新标签放目标 pane + 激活在那边 ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _openAt('),
            SOURCE.indexOf('private _setCursor('));
        expect(block).toContain(
            'const targetPane = split ? this._ensureSplitForOpen() : undefined;');
        expect(block).toContain('this.pendingPane = targetPane;');
        expect(block).toContain('this._activate(target, targetPane);');
    });

    it('「文件已更改」的 onOpenFile 带 split=true ✓', () => {
        expect(SOURCE).toContain('this._openAt(path, line || 0, true)');
    });

    it('跟随（要求 6，只 PI 页）也分屏在另一个 pane ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _applyPiFollow('),
            SOURCE.indexOf('private _revealFollowLocation('));
        expect(block).toContain('const followPane = this._ensureSplitForOpen();');
        expect(block).toContain('this._activate(openPath, followPane, false);');
        expect(block).toContain('this.pendingPane = followPane;');
        // 只 PI 页 ✓
        expect(block).toContain('!this.piOnly || !this.options.piRoot');
    });
});

describe('分屏菜单（左右 / 上下 / 取消）', () => {
    it('工具栏「分屏 ▾」是菜单（三项）✓', () => {
        expect(SOURCE).toContain("this._button(t('editor.toolbar.split')");
        expect(SOURCE).toContain("label: t('editor.split.horizontal')");
        expect(SOURCE).toContain("label: t('editor.split.vertical')");
        expect(SOURCE).toContain("label: t('editor.split.off')");
    });

    it('_setSplitMode：开分屏会放下一个标签 / 取消分屏把标签搬回 pane 0 ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _setSplitMode('),
            SOURCE.indexOf('private _applySplitRatio('));
        expect(block).toContain("this.panesWrap.dataset.split = next;");
        expect(block).toContain('this._moveTabToPane(this._tabKeyOfPi(sessionTarget), 1)');
        expect(block).toContain('for (const key of back) this.tabPane.delete(key);');
        // 取消分屏要复位 pane 0 的 inline flex（不然只剩一半宽 ✗）
        expect(block).toContain("this.paneBoxA.style.flex = '';");
    });

    it('Ctrl+\\ 还是「左右分屏 ↔ 取消」✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _toggleSplit('),
            SOURCE.indexOf('private _setSplitMode('));
        expect(block).toContain("this._setSplitMode(this.splitOn ? 'none' : 'h')");
    });

    it('点哪个 pane 就激活哪个（data-active 下划线）✓', () => {
        expect(SOURCE).toContain(
            "this.paneBoxA?.addEventListener('mousedown', () => focusPane(0));");
        expect(SOURCE).toContain(
            "this.paneBoxB?.addEventListener('mousedown', () => focusPane(1));");
        expect(SOURCE).toContain('.desk-editor-pane[data-active="1"] > .desk-editor-tabbar');
    });
});
