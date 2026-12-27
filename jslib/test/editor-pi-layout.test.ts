/**
 * **PI 页布局记忆**（用户 2026-12-19 要求）✓
 *
 * 关掉 PI 页（或退出程序）再打开，要跟关掉前一模一样：
 * 1. 分屏方式（左右 / 上下）+ 分屏比例
 * 2. 每个 pane 各自开了哪些标签（代码文件 / PI 会话）+ 各自正在显示哪个
 * 3. 底部终端 / REPL 是否展开、哪个页签、多高、是否放大
 *
 * 存：`piLayoutSnapshot` → `set_setting{key:'pi_layout'}`（纯前端自用 → 不回推）
 * 还原：`applyPiLayout` 拿到 `pi_layout` → `_restorePiLast` → `_restorePiLayout`
 */
import { describe, expect, it, vi } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

let EditorPanel: any;
let normalizePiLayout: any;

const SOURCE = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');

/** 只放「PI 布局」用到的字段（Object.create 不跑类字段 → 手动给 ✓） */
function makePanel(): any {
    installDom();
    const panel: any = Object.create(EditorPanel.prototype);
    panel.tabPane = new Map();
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
    panel.pendingFilePane = new Map();
    panel.consoleOn = false;
    panel.consoleTab = 'terminal';
    panel.consoleHeight = 220;
    panel.consoleMax = false;
    panel.piLayoutSeen = true;
    panel.piLayoutSaved = null;
    panel.piLayoutSent = '';
    panel.piLayoutRestoring = false;
    panel.piRestored = false;
    panel.piLastSession = '';
    panel.piLastFile = '';
    panel.piRows = [];
    panel.piInstalled = true;
    panel.mounted = true;
    panel.root = '';
    panel.calls = [];
    panel.resized = 0;
    panel.options = {
        theme: 'dark',
        piRoot: true,
        onCommand: (cmd: string, payload: unknown) =>
            panel.calls.push([cmd, payload]),
    };
    // 分屏 DOM（`_setSplitMode` 用 ✓）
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
    panel.resize = () => { panel.resized += 1; };
    panel._writeStatus = () => undefined;
    panel._syncTabStrips = () => undefined;
    panel._renderTabs = () => undefined;
    panel._syncActivePane = () => undefined;
    panel._syncWelcome = () => undefined;
    panel._openCalls = [];
    panel.openPiSession = (id: string, pane?: number) => {
        panel._openCalls.push(['pi', id, pane]);
    };
    panel._openConsoleCalls = [];
    panel.openConsole = (tab: string) => {
        panel.consoleOn = true;
        panel.consoleTab = tab;
        panel._openConsoleCalls.push(tab);
        panel.options.onCommand('terminal_open', {});
    };
    return panel;
}

/** 每个 pane 开着的标签 key（顺序无所谓）✓ */
function tabsOf(panel: any): string[][] {
    const out: string[][] = [[], []];
    for (const path of panel.open.keys()) {
        out[panel._paneOfTab('file:' + path)].push('file:' + path);
    }
    for (const id of panel.piTabs.keys()) {
        out[panel._paneOfTab('pi:' + id)].push('pi:' + id);
    }
    return out;
}

function setSettingsOf(panel: any): Array<[string, any]> {
    return panel.calls.filter((call: any[]) => call[0] === 'set_setting')
        .map((call: any[]) => [call[1].key, call[1].value]);
}

describe('normalizePiLayout：存下来的快照收干净（坏数据别炸 ✓）', () => {
    it('不是对象 → null ✓', async () => {
        ({ normalizePiLayout } = await import('../src/desk/editor-panel'));
        expect(normalizePiLayout(null)).toBeNull();
        expect(normalizePiLayout('x')).toBeNull();
        expect(normalizePiLayout(3)).toBeNull();
    });

    it('两个 pane 的标签 + 当前标签 + 分屏 + 终端 ✓', async () => {
        ({ normalizePiLayout } = await import('../src/desk/editor-panel'));
        const snap = normalizePiLayout({
            split: 'v',
            ratio: 0.4,
            activePane: 1,
            panes: [
                { tabs: ['file:C:/a.py', 'pi:s1'], active: 'file:C:/a.py' },
                { tabs: ['file:C:/b.py'], active: 'pi:gone' },
            ],
            console: { on: true, tab: 'repl', height: 300, max: true },
        });
        expect(snap.split).toBe('v');
        expect(snap.ratio).toBe(0.4);
        expect(snap.activePane).toBe(1);
        expect(snap.panes[0].tabs).toEqual(['file:C:/a.py', 'pi:s1']);
        expect(snap.panes[0].active).toBe('file:C:/a.py');
        expect(snap.panes[1].tabs).toEqual(['file:C:/b.py']);
        // 当前标签不在 tabs 里（会话被删 / 数据脏）→ 清空 ✓
        expect(snap.panes[1].active).toBe('');
        expect(snap.console).toEqual(
            { on: true, tab: 'repl', height: 300, max: true });
    });

    it('脏数据：非法 key 被丢掉、ratio 夹到 0.15~0.85、坏 split → none ✓', async () => {
        ({ normalizePiLayout } = await import('../src/desk/editor-panel'));
        const snap = normalizePiLayout({
            split: 'x', ratio: 9, activePane: 7,
            panes: [{ tabs: ['乱写', 'file:', 'pi:', 'file:a.py'] }],
            console: { height: 5 },
        });
        expect(snap.split).toBe('none');
        expect(snap.ratio).toBe(0.85);
        expect(snap.activePane).toBe(0);
        expect(snap.panes[0].tabs).toEqual(['file:a.py']);
        expect(snap.panes[1].tabs).toEqual([]);
        expect(snap.console).toEqual(
            { on: false, tab: 'terminal', height: 220, max: false });
    });
});

describe('存：布局变了立刻写 `pi_layout`（不用等退出 ✓）', () => {
    it('分屏 + 每个 pane 的标签 + 终端 → 快照对 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = true;
        panel.splitMode = 'h';
        panel.splitRatio = 0.35;
        panel.open.set('C:/a.py', {});
        panel.open.set('C:/b.py', {});
        panel._setTabPane('file:C:/b.py', 1);       // b.py 在右边 pane ✓
        panel.piTabs.set('s1', { id: 's1' });
        panel.activePane = 1;
        panel.panePath = ['C:/a.py', 'C:/b.py'];
        panel.paneSession = ['', ''];
        panel.panePreview = ['', ''];
        panel.consoleOn = true;
        panel.consoleTab = 'repl';
        panel.consoleHeight = 260;
        panel.consoleMax = true;
        const snap = panel.piLayoutSnapshot();
        expect(snap.split).toBe('h');
        expect(snap.ratio).toBe(0.35);
        expect(snap.activePane).toBe(1);
        expect(snap.panes[0].tabs).toEqual(['file:C:/a.py', 'pi:s1']);
        expect(snap.panes[0].active).toBe('file:C:/a.py');
        expect(snap.panes[1].tabs).toEqual(['file:C:/b.py']);
        expect(snap.panes[1].active).toBe('file:C:/b.py');
        expect(snap.console).toEqual(
            { on: true, tab: 'repl', height: 260, max: true });
    });

    it('快照变了才发 `set_setting`（一样的内容不重复发 ✓）', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.open.set('C:/a.py', {});
        panel.panePath = ['C:/a.py', ''];
        panel.touchPiLayout();
        panel.touchPiLayout();
        const sent = setSettingsOf(panel);
        expect(sent.length).toBe(1);
        expect(sent[0][0]).toBe('pi_layout');
        expect(sent[0][1].panes[0].tabs).toEqual(['file:C:/a.py']);
        // 布局真变了 → 再发一次 ✓
        panel._setTabPane('pi:s9', 1);
        panel.piTabs.set('s9', { id: 's9' });
        panel.touchPiLayout();
        const after = setSettingsOf(panel);
        expect(after.length).toBe(2);
        expect(after[1][1].panes[1].tabs).toEqual(['pi:s9']);
    });

    it('不是 PI 页 / 设置还没到 → 不发 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.open.set('C:/a.py', {});
        panel.piLayoutSeen = false;
        panel.touchPiLayout();
        expect(setSettingsOf(panel)).toEqual([]);
        panel.piLayoutSeen = true;
        panel.options.piRoot = false;
        panel.touchPiLayout();
        expect(setSettingsOf(panel)).toEqual([]);
    });

    it('关分屏 / 打开终端 / 放大终端 / 关终端 / 关标签 都会存 ✓', () => {
        expect(SOURCE).toContain('this.touchPiLayout();');
        const split = SOURCE.slice(SOURCE.indexOf('private _setSplitMode('),
            SOURCE.indexOf('private _applySplitRatio('));
        expect(split).toContain('this.touchPiLayout();');
        const consoleBlock = SOURCE.slice(
            SOURCE.indexOf('openConsole(tab:'),
            SOURCE.indexOf('get consoleVisible'));
        expect(consoleBlock).toContain('this.touchPiLayout();');
        expect(SOURCE).toContain('this.savePiPageState();\n        if (' +
            'this.piSideWidth >= 160');
    });
});

describe('还原：分屏 + 每个 pane 的标签 + 终端（关掉前一模一样 ✓）', () => {
    it('先分屏 → 再开标签；**当前显示的那边放最后** ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        const order: string[] = [];
        panel._setSplitMode = (mode: string) => {
            order.push('split:' + mode);
            panel.splitOn = mode !== 'none';
            panel.splitMode = mode;
        };
        panel.openPiSession = (id: string, pane?: number) => {
            order.push(`pi:${id}@${pane}`);
        };
        panel.options.onCommand = (cmd: string, payload: unknown) => {
            order.push(`${cmd}:${String((payload as any)?.path || '')}`);
        };
        panel._restorePiLayout({
            v: 1, split: 'h', ratio: 0.3, activePane: 0,
            panes: [
                { tabs: ['file:C:/a.py', 'pi:s1'], active: 'pi:s1' },
                { tabs: ['file:C:/b.py'], active: 'file:C:/b.py' },
            ],
            console: { on: true, tab: 'terminal', height: 300, max: false },
        });
        expect(panel.splitRatio).toBe(0.3);
        expect(order).toEqual([
            'split:h',
            'editor_restore:C:/b.py',      // 不显示的那边（pane 1）先 ✓
            'editor_restore:C:/a.py',
            'pi:s1@0',                     // 当前显示的那边最后 ✓
            'terminal_open:',              // 终端 → 打开 ✓
        ]);
        expect(panel.consoleHeight).toBe(300);
        expect(panel.consoleOn).toBe(true);
        // 每个文件都记着「上次在哪个 pane」✓
        expect(panel.pendingFilePane.get('C:/a.py')).toBe(0);
        expect(panel.pendingFilePane.get('C:/b.py')).toBe(1);
    });

    it('上次在右边（activePane=1）→ pane 0 的标签先开 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel._setSplitMode = () => { panel.splitOn = true; };
        const order: string[] = [];
        panel._openCalls = [];
        panel.openPiSession = (id: string, pane?: number) => {
            order.push(`pi:${id}@${pane}`);
        };
        panel.options.onCommand = (cmd: string, payload: unknown) => {
            order.push(`${cmd}:${String((payload as any)?.path || '')}`);
        };
        panel._restorePiLayout({
            v: 1, split: 'v', ratio: 0.5, activePane: 1,
            panes: [
                { tabs: ['file:C:/a.py'], active: 'file:C:/a.py' },
                { tabs: ['pi:s1'], active: 'pi:s1' },
            ],
            console: { on: false, tab: 'terminal', height: 220, max: false },
        });
        expect(order).toEqual(['editor_restore:C:/a.py', 'pi:s1@1']);
        expect(panel.consoleOn).toBe(false);            // 上次没开 → 不开 ✓
    });

    it('会话被删掉了 → 跳过（别开空标签）；pi 没装 → 只恢复文件 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel._setSplitMode = () => undefined;
        panel.piRows = [{ id: 's1' }];
        const opened: string[] = [];
        panel.openPiSession = (id: string) => opened.push(id);
        panel._restorePiTab('pi:gone', 0);
        panel._restorePiTab('pi:s1', 0);
        expect(opened).toEqual(['s1']);
        panel.piInstalled = false;
        panel._restorePiTab('pi:s1', 0);
        expect(opened).toEqual(['s1']);                  // 没装 pi → 不开 ✓
    });

    it('`setFile` 会把「上次在哪个 pane」用掉（用完就删 ✓）', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.pendingFilePane.set('C:/b.py', 1);
        // 还原时：splitOn 才真的放到 pane 1 ✓
        panel.splitOn = true;
        const src = SOURCE.slice(SOURCE.indexOf('let targetPane = this.pendingPane'),
            SOURCE.indexOf('this._setTabPane(this._tabKeyOfFile(path)'));
        expect(src).toContain('this.pendingFilePane.get(path)');
        expect(src).toContain('this.pendingFilePane.delete(path)');
        expect(SOURCE).toContain('this._activate(path, openForced, !follow);');
    });
});

describe('恢复时机：设置 + 会话列表到了才恢复（只恢复一次 ✓）', () => {
    it('布局里有 PI 会话、会话列表还没到 → 等（别白开空标签 ✓）', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        let restored = 0;
        panel._restorePiLayout = () => { restored += 1; };
        panel.piRows = [];
        panel.piLayoutSaved = {
            v: 1, split: 'none', ratio: 0.5, activePane: 0,
            panes: [{ tabs: ['pi:s1'], active: 'pi:s1' }, { tabs: [] }],
            console: { on: false, tab: 'terminal', height: 220, max: false },
        };
        panel._restorePiLast();
        expect(restored).toBe(0);
        expect(panel.piRestored).toBe(false);        // 还要再来一次 ✓
        panel.piRows = [{ id: 's1' }];
        panel._restorePiLast();
        expect(restored).toBe(1);
        expect(panel.piRestored).toBe(true);
        panel._restorePiLast();                      // 只恢复一次 ✓
        expect(restored).toBe(1);
    });

    it('布局里只有文件 → 不用等会话列表 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        let restored = 0;
        panel._restorePiLayout = () => { restored += 1; };
        panel.piRows = [];
        panel.piLayoutSaved = {
            v: 1, split: 'none', ratio: 0.5, activePane: 0,
            panes: [{ tabs: ['file:C:/a.py'], active: 'file:C:/a.py' }, {}],
            console: { on: true, tab: 'terminal', height: 220, max: false },
        };
        panel._restorePiLast();
        expect(restored).toBe(1);
    });

    it('已经开着标签 / 设置还没到 → 不抢用户 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        let restored = 0;
        panel._restorePiLayout = () => { restored += 1; };
        panel.piLayoutSaved = {
            v: 1, split: 'none', ratio: 0.5, activePane: 0,
            panes: [{ tabs: ['file:C:/a.py'], active: '' }, {}],
            console: { on: false, tab: 'terminal', height: 220, max: false },
        };
        panel.open.set('C:/x.py', {});
        panel._restorePiLast();
        expect(restored).toBe(0);
        expect(panel.piRestored).toBe(true);

        const panel2 = makePanel();
        panel2._restorePiLayout = () => { restored += 1; };
        panel2.piLayoutSaved = panel.piLayoutSaved;
        panel2.piLayoutSeen = false;
        panel2._restorePiLast();
        expect(restored).toBe(0);
    });

    it('`applyPiLayout` 收到 `pi_layout` → 存进 piLayoutSaved + 触发恢复 ✓', async () => {
        vi.resetModules();
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.piLayoutSeen = false;
        let restored = 0;
        panel._restorePiLast = () => { restored += 1; };
        panel.applyPiLayout({
            pi_side_width: 300,
            pi_layout: {
                split: 'h', ratio: 0.4, activePane: 1,
                panes: [{ tabs: ['file:C:/a.py'], active: 'file:C:/a.py' },
                        { tabs: ['file:C:/b.py'], active: 'file:C:/b.py' }],
                console: { on: true, tab: 'repl', height: 260, max: false },
            },
        });
        expect(panel.piLayoutSeen).toBe(true);
        expect(panel.piLayoutSaved).not.toBeNull();
        expect(panel.piLayoutSaved.split).toBe('h');
        expect(panel.piLayoutSaved.panes[1].active).toBe('file:C:/b.py');
        expect(restored).toBe(1);
    });
});

describe('后端：`pi_layout` 落盘但不回推（前端共享缓存 ✓）', () => {
    it('白名单里有 pi_layout ✓', () => {
        const prefs = readFileSync('../minibt/desk/user_prefs.py', 'utf8');
        expect(prefs).toContain("    'pi_layout',");
        expect(prefs.indexOf("'pi_last_file'"))
            .toBeLessThan(prefs.indexOf("'pi_layout'"));
    });

    it('`set_setting` 不回推整份 settings ✓', () => {
        const app = (readFileSync('../minibt/desk/app.py', 'utf8')
            + readFileSync('../minibt/desk/commands_misc.py', 'utf8'))
            .replace(/\r\n/g, '\n');
        const block = app.slice(app.indexOf("if key in ('pi_drafts'"),
            app.indexOf("if key == 'chart_defaults'"));
        expect(block).toContain("'pi_layout'");
        expect(block).toContain('return');
    });
});
