/**
 * 关掉一个标签 → 回到**上一次打开的**标签（文件 / PI 会话都算）✓
 *
 * 用户 2026-12-18：PI 页里从「文件已更改」打开一个文件、再关掉它 →
 * 编辑器变成**空白页**（PI 会话标签还在，但没被激活）。
 *
 * 两个原因：
 * 1. `_closeTab()` 只回退到「最后打开的**文件**」→ 一个文件都没有时不回到
 *    PI 会话，直接把 host 清空 → 空白；
 * 2. `_activate()` 切文件时**没清 `activePi`** → `_syncWelcome()` 还
 *    `hasSession === true`，初始化页不显示，而聊天 DOM 已被清掉 → 还是空白。
 */
import { beforeEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const SOURCE = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');

let EditorPanel: any;

/** 只有 MRU 逻辑需要的字段（Object.create 不跑类字段 → 手动给 ✓） */
function makePanel(files: string[], sessions: string[], history: string[]): any {
    const panel: any = Object.create(EditorPanel.prototype);
    panel.open = new Map(files.map((path) => [path, { path, name: path, text: 'a',
        saved: 'a', button: new StubElement('button'), editor: null }]));
    panel.piTabs = new Map(sessions.map((id) => [id, { id, name: id,
        button: new StubElement('button'), chat: {} }]));
    panel.tabHistory = history.slice();
    panel.activePath = '';
    panel.activePi = '';
    panel.calls = [];
    panel._activate = (path: string) => { panel.calls.push(`file:${path}`); };
    panel._activatePi = (id: string) => { panel.calls.push(`pi:${id}`); };
    return panel;
}

beforeEach(() => { installDom(); });

describe('编辑器标签 MRU：关掉后回到上一次用的', () => {
    it('先开会话 → 开文件 → 关文件 → 回到那个会话（不是空白）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['_g.py'], ['s1'], ['file:_g.py', 'pi:s1']);
        // 关掉当前激活的文件
        panel.activePath = '_g.py';
        panel.open.delete('_g.py');
        panel._forgetTab('file:_g.py');
        panel.host = new StubElement('div');
        panel._writeStatus = () => undefined;
        panel._renderTabs = () => undefined;
        panel._syncWelcome = () => undefined;
        expect(panel._activateMostRecent()).toBe(true);
        expect(panel.calls).toEqual(['pi:s1']);
        expect(panel.tabHistory).toEqual(['pi:s1']);
    });

    it('历史里挑**最近**的那个（不是最后开的）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        // 打开顺序 a → b，但最近用的是 a
        const panel = makePanel(['a.ts', 'b.ts'], [], ['file:a.ts', 'file:b.ts']);
        expect(panel._activateMostRecent()).toBe(true);
        expect(panel.calls).toEqual(['file:a.ts']);
    });

    it('历史里的标签已经关掉 → 跳过它，取下一个 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['b.ts'], [], ['file:gone.ts', 'pi:s9',
            'file:b.ts']);
        expect(panel._activateMostRecent()).toBe(true);
        expect(panel.calls).toEqual(['file:b.ts']);
        // 死掉的键会顺手从历史里清掉 ✓
        expect(panel.tabHistory).not.toContain('file:gone.ts');
        expect(panel.tabHistory).not.toContain('pi:s9');
    });

    it('一个标签都没有 → 返回 false（调用方显示初始化页 / 提示）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel([], [], []);
        expect(panel._activateMostRecent()).toBe(false);
        expect(panel.calls).toEqual([]);
    });

    it('历史是空的（刚恢复的标签）→ 退回「最后打开的文件 → 会话」✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.ts', 'b.ts'], ['s1'], []);
        expect(panel._activateMostRecent()).toBe(true);
        expect(panel.calls).toEqual(['file:b.ts']);
        const only = makePanel([], ['s1', 's2'], []);
        expect(only._activateMostRecent()).toBe(true);
        expect(only.calls).toEqual(['pi:s2']);
    });

    it('_noteTab：最新放最前、重复的移到最前（不重复记）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel([], [], []);
        panel._noteTab('file:a.ts');
        panel._noteTab('pi:s1');
        panel._noteTab('file:a.ts');
        expect(panel.tabHistory).toEqual(['file:a.ts', 'pi:s1']);
        expect(new Set(panel.tabHistory).size).toBe(2);
    });

    it('_forgetTab 只删自己；_tabAlive 按开着与否判断 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel(['a.ts'], ['s1'], ['file:a.ts', 'pi:s1']);
        expect(panel._tabAlive('file:a.ts')).toBe(true);
        expect(panel._tabAlive('file:gone.ts')).toBe(false);
        expect(panel._tabAlive('pi:s1')).toBe(true);
        expect(panel._tabAlive('pi:gone')).toBe(false);
        panel._forgetTab('pi:s1');
        expect(panel.tabHistory).toEqual(['file:a.ts']);
    });
});

describe('走真 _closeTab()：PI 页「开会话 → 开文件 → 关文件」✓', () => {
    it('关掉文件后回到 PI 会话（不是空白）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const host = new StubElement('div');
        const button = new StubElement('button');
        const panel: any = Object.create(EditorPanel.prototype);
        panel.open = new Map([['_g.py', {
            path: '_g.py', name: '_g.py', text: 'same', saved: 'same',
            button, editor: { destroy: () => undefined },
        }]]);
        panel.piTabs = new Map([['s1', {
            id: 's1', name: 'minibt-desk-002',
            button: new StubElement('button'),
            chat: { element: new StubElement('div') },
        }]]);
        panel.tabHistory = ['file:_g.py', 'pi:s1'];   // 先开会话，后开文件 ✓
        panel.activePath = '_g.py';
        panel.activePi = '';
        panel.host = host;
        panel.checkpointDiffState = null;
        panel._renderTabs = () => undefined;
        panel._syncWelcome = () => undefined;
        panel._writeStatus = () => undefined;
        panel.calls = [];
        // ★ 真分屏（用户 2026-12-18）：`_closeTab` 还要清归属 / 清 pane ✓
        panel.tabPane = new Map();
        panel.previewTabs = new Map();
        panel.panePath = ['', ''];
        panel.paneSession = ['', ''];
        panel.panePreview = ['', ''];
        panel.splitOn = false;
        panel.paneB = null;
        panel._activate = (path: string) => { panel.calls.push(`file:${path}`); };
        panel._activatePi = (id: string) => { panel.calls.push(`pi:${id}`); };
        panel._closeTab('_g.py');
        // 文件标签没了、host 先被清 -> 然后回到那个 PI 会话 ✓
        expect(panel.open.has('_g.py')).toBe(false);
        expect(panel.activePath).toBe('');
        expect(panel.calls).toEqual(['pi:s1']);
        expect(panel.tabHistory).toEqual(['pi:s1']);
    });

    it('关掉最后一个标签（没有其它标签）→ 走「初始化页」分支 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel: any = Object.create(EditorPanel.prototype);
        panel.open = new Map([['only.py', {
            path: 'only.py', name: 'only.py', text: 'x', saved: 'x',
            button: new StubElement('button'),
            editor: { destroy: () => undefined },
        }]]);
        panel.piTabs = new Map();
        panel.tabHistory = ['file:only.py'];
        panel.activePath = 'only.py';
        panel.activePi = '';
        panel.host = new StubElement('div');
        panel.checkpointDiffState = null;
        panel._renderTabs = () => undefined;
        panel._syncWelcome = () => undefined;
        const notes: string[] = [];
        panel._writeStatus = (text: string) => notes.push(text);
        panel.calls = [];
        panel.tabPane = new Map();
        panel.previewTabs = new Map();
        panel.panePath = ['', ''];
        panel.paneSession = ['', ''];
        panel.panePreview = ['', ''];
        panel.splitOn = false;
        panel.paneB = null;
        panel._activate = () => undefined;
        panel._activatePi = () => undefined;
        panel._closeTab('only.py');
        expect(panel.calls).toEqual([]);
        expect(notes.join('')).toContain('选择左侧文件开始编辑');
    });
});

describe('接线：_activate 清 activePi / _closeTab 走 MRU ✓', () => {
    it('_activate 切到文件时清掉 activePi + 记历史 ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _activate(path: string'),
            SOURCE.indexOf('private _closeTab('));
        expect(block).toContain("this.activePi = '';");
        expect(block).toContain('this._noteTab(`file:${path}`);');
    });

    it('_activatePi 也记历史 ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _activatePi('),
            SOURCE.indexOf('private _revealPiSession('));
        expect(block).toContain('this._noteTab(`pi:${tab.id}`);');
    });

    it('_closeTab：从历史删掉自己 + 走 _activateMostRecent ✓', () => {
        // ⚠ `_requestCheckpointList` 有调用点在前 → 必须用**定义**定位 ✓
        const block = SOURCE.slice(SOURCE.indexOf('private _closeTab('),
            SOURCE.indexOf('private _requestCheckpointList'));
        expect(block).toContain('this._forgetTab(`file:${path}`);');
        expect(block).toContain('if (!this._activateMostRecent()) {');
        // 旧的「只挑最后一个文件」回退已经没有了 ✓
        expect(block).not.toContain('const next = [...this.open.keys()].pop();');
    });

    it('closePiSession：同样走 MRU ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('closePiSession(id: string)'),
            SOURCE.indexOf('get piActive'));
        expect(block).toContain('this._forgetTab(`pi:${String(id)}`);');
        expect(block).toContain('if (!this._activateMostRecent()) {');
    });

    it('_syncWelcome 的自愈也走 MRU ✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _syncWelcome(): void {'),
            SOURCE.indexOf('private _sendFromWelcome'));
        expect(block).toContain('if (this._activateMostRecent()) return;');
        expect(block).not.toContain('const lastPi = [...this.piTabs.keys()].pop();');
    });
});
