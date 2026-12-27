/**
 * 编辑器拖放三件事（用户 2026-12-19）✓
 *
 * 1. 资源管理器的文件拖进编辑器 → **落在哪个 pane 就在哪个 pane 打开**
 *    （已经开着 → 跳到那个文件 / 挪到这个 pane 显示）
 * 2. 分屏里把标签拖到另一个 pane → **原 pane 不能变成空白页**
 *    （换成它里面「最近用过的」那个标签 ✓）
 * 3. 拖到另一个 pane 的**任意位置**都算「放到这个 pane 显示」；
 *    只有 **PI 会话输入框**（`.desk-pi-composer`）例外（那是加附件）✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

let EditorPanel: any;

const SOURCE = readFileSync('src/desk/editor-panel.ts', 'utf8')
    .replace(/\r\n/g, '\n');

/** 一个带 a.py / b.py 两个标签的 panel（`a.py` 显示在 pane 0 上 ✓） */
function makePanel(): any {
    installDom();
    const panel: any = Object.create(EditorPanel.prototype);
    panel.tabPane = new Map();
    panel.open = new Map();
    panel.piTabs = new Map();
    panel.previewTabs = new Map();
    panel.panePath = ['a.py', ''];
    panel.paneSession = ['', ''];
    panel.panePreview = ['', ''];
    panel.activePane = 0;
    panel.activePath = 'a.py';
    panel.activePi = '';
    panel.splitOn = true;
    panel.splitMode = 'h';
    panel.splitRatio = 0.5;
    panel.pendingPane = -1;
    panel.draggingTab = '';
    panel.tabHistory = ['file:a.py', 'file:b.py'];
    panel.breakpoints = new Map();
    panel.fontPx = 13;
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
    panel.commands = [];
    panel.statusNotes = [];
    for (const path of ['a.py', 'b.py']) {
        const parent = new StubElement('div');
        panel.open.set(path, {
            path,
            name: path,
            text: '',
            saved: '',
            button: new StubElement('button'),
            editor: {
                options: { parent },
                handle: null,
                mount: () => Promise.resolve(),
            },
        });
    }
    panel.options = {
        onCommand: (name: string, args: unknown) =>
            panel.commands.push([name, args]),
    };
    // ★ 忠实一点的 `_activate`：改归属 + 挂 panePath + 清掉另一个 pane 的同名 ✓
    panel._activate = (path: string, pane?: number) => {
        panel.calls.push(['file', path, pane]);
        const target = panel._resolvePane(`file:${path}`, pane);
        panel.activePath = path;
        panel.activePane = target;
        panel.panePath[target] = path;
        panel.paneSession[target] = '';
        const other = target === 0 ? 1 : 0;
        if (panel.panePath[other] === path) panel.panePath[other] = '';
    };
    panel._activatePi = (id: string, pane?: number) => {
        panel.calls.push(['pi', id, pane]);
    };
    panel._renderTabs = () => undefined;
    panel._syncActivePane = () => undefined;
    panel._syncTabStrips = () => undefined;
    panel.resize = () => undefined;
    panel.touchPiLayout = () => undefined;
    panel.splitCalls = [];
    panel._setSplitMode = (mode: string) => {
        panel.splitCalls.push(mode);
        panel.splitOn = mode !== 'none';
    };
    panel._writeStatus = (text: string) => panel.statusNotes.push(text);
    return panel;
}

describe('要求 2：原 pane 不能变成空白页', () => {
    it('拖走的是原 pane 正在显示的标签 → 换成它里面另一个标签 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel._moveTabToPane('file:a.py', 1);
        // 标签搬过去了 ✓
        expect(panel._paneOfTab('file:a.py')).toBe(1);
        expect(panel.panePath[1]).toBe('a.py');
        // ★ 原 pane 不再空白：显示它另一个标签 b.py ✓
        expect(panel.panePath[0]).toBe('b.py');
        const shown = panel.open.get('b.py').editor.options.parent;
        expect(panel.host.contains(shown)).toBe(true);
        // 激活态还是用户刚拖过去的那个（不被原 pane 抢走 ✗）
        expect(panel.activePath).toBe('a.py');
        expect(panel.activePane).toBe(1);
    });

    it('多个候选 → 用「最近用过的」那个（tabHistory 顺序）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        for (const path of ['c.py', 'd.py']) {
            panel.open.set(path, {
                path, name: path, text: '', saved: '',
                button: new StubElement('button'),
                editor: {
                    options: { parent: new StubElement('div') },
                    handle: null,
                    mount: () => Promise.resolve(),
                },
            });
        }
        panel.tabHistory = ['file:d.py', 'file:a.py', 'file:b.py', 'file:c.py'];
        panel._moveTabToPane('file:a.py', 1);
        expect(panel.panePath[0]).toBe('d.py');       // 最近用过的 ✓
    });

    it('原 pane 一个标签都不剩 → 清空宿主（不留半截内容 ✓）', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.open.delete('b.py');
        panel.tabHistory = ['file:a.py'];
        // 真 DOM 里 `host.textContent = ''` 就是清空宿主（stub 不真清 → 记次数 ✓）
        let cleared = 0;
        Object.defineProperty(panel.host, 'textContent', {
            configurable: true,
            get: () => '',
            set: () => { cleared += 1; },
        });
        panel._moveTabToPane('file:a.py', 1);
        expect(panel.panePath[0]).toBe('');
        expect(panel.paneSession[0]).toBe('');
        expect(cleared).toBe(1);                     // 宿主清空了 ✓
    });

    it('pane 1 空了 → 退出分屏（不留半块白页 ✓ 用户 2026-12-25）',
        async () => {
            ({ EditorPanel } = await import('../src/desk/editor-panel'));
            const panel = makePanel();
            panel.panePath = ['a.py', ''];
            panel._restorePaneView(1);          // 一个标签都没有 → 收掉
            expect(panel.splitCalls).toContain('none');
            expect(panel.splitOn).toBe(false);
        });

    it('没分屏 → _restorePaneView 不碰 pane 1 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = false;
        panel.panePath = ['a.py', ''];
        panel._restorePaneView(1);
        expect(panel.paneB.innerHTML).toBe('');
    });
});

describe('要求 1：资源管理器拖文件 → 落在哪个 pane 就在哪打开', () => {
    it('没打开过 → pendingPane + editor_open（在那个 pane 开）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel._openPathInPane('C:/proj/x.py', 1);
        expect(panel.pendingPane).toBe(1);
        expect(panel.commands).toEqual([
            ['editor_open', { path: 'C:/proj/x.py' }],
        ]);
    });

    it('已经开着（在 pane 0）→ 拖到 pane 1 就在 pane 1 显示 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel._openPathInPane('a.py', 1);
        expect(panel.calls).toEqual([['file', 'a.py', 1]]);
        expect(panel._paneOfTab('file:a.py')).toBe(1);
        expect(panel.panePath[1]).toBe('a.py');
        // 原 pane 换成 b.py（不留白 ✓）
        expect(panel.panePath[0]).toBe('b.py');
        expect(panel.commands).toEqual([]);          // 不用再去后端读文件 ✓
    });

    it('拖到自己那个 pane → 只是激活它 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.panePath = ['a.py', 'b.py'];
        panel._setTabPane('file:b.py', 1);
        panel._openPathInPane('a.py', 0);
        expect(panel.calls).toEqual([['file', 'a.py', 0]]);
        expect(panel.panePath[0]).toBe('a.py');
        expect(panel.panePath[1]).toBe('b.py');      // 另一个 pane 不受影响 ✓
    });

    it('没分屏时 pane 1 收不下（不设 pendingPane）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = false;
        panel._openPathInPane('C:/proj/x.py', 1);
        expect(panel.pendingPane).toBe(-1);
        expect(panel.commands).toEqual([]);
    });

    it('图片是浮层预览 → 不占 pendingPane（不串到下一个文件）✓', () => {
        const block = SOURCE.slice(
            SOURCE.indexOf("if (file.kind === 'image' && file.data) {"),
            SOURCE.indexOf('// ★ 打开的是文本文件'));
        expect(block).toContain('this.pendingPane = -1;');
    });
});

describe('要求 3：另一个 pane 的任意位置都能放', () => {
    /** 假 dataTransfer ✓ */
    const dt = (types: string[], data: Record<string, string> = {}) => ({
        types,
        effectAllowed: 'copy',
        dropEffect: '',
        getData: (name: string) => data[name] || '',
    });

    it('拖标签到另一个 pane → dragover 拦住 + 高亮，drop 就搬过去 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        const moved: Array<[string, number]> = [];
        panel._moveTabToPane = (key: string, pane: number) => {
            moved.push([key, pane]);
        };
        panel._bindPaneDrop(panel.paneBoxB, 1);
        panel.draggingTab = 'file:a.py';
        let prevented = 0;
        panel.paneBoxB.dispatch('dragover', {
            dataTransfer: dt(['text/plain']),
            preventDefault: () => { prevented += 1; },
        });
        expect(prevented).toBe(1);
        expect(panel.paneBoxB.classList.contains('drop-target')).toBe(true);
        panel.paneBoxB.dispatch('drop', {
            dataTransfer: dt(['text/plain'], { 'text/plain': 'file:a.py' }),
        });
        expect(moved).toEqual([['file:a.py', 1]]);
        expect(panel.paneBoxB.classList.contains('drop-target')).toBe(false);
    });

    it('拖回自己那个 pane → 拦住但不搬（也不让编辑器吃文字）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        const moved: Array<[string, number]> = [];
        panel._moveTabToPane = (key: string, pane: number) => {
            moved.push([key, pane]);
        };
        panel._bindPaneDrop(panel.paneBoxA, 0);
        panel.draggingTab = 'file:a.py';
        let prevented = 0;
        panel.paneBoxA.dispatch('dragover', {
            dataTransfer: dt(['text/plain']),
            preventDefault: () => { prevented += 1; },
        });
        panel.paneBoxA.dispatch('drop', {
            dataTransfer: dt(['text/plain'], { 'text/plain': 'file:a.py' }),
        });
        expect(prevented).toBe(1);                   // 拦住了 → CodeMirror 收不到 ✓
        expect(panel.paneBoxA.classList.contains('drop-target')).toBe(false);
        expect(moved).toEqual([]);
    });

    it('资源管理器拖文件 → 打开在这个 pane（用 PATH_MIME）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        const opened: Array<[string, number]> = [];
        panel._openPathInPane = (path: string, pane: number) => {
            opened.push([path, pane]);
        };
        panel._bindPaneDrop(panel.paneBoxB, 1);
        let prevented = 0;
        panel.paneBoxB.dispatch('dragover', {
            dataTransfer: dt(['application/x-minibt-path', 'text/plain']),
            preventDefault: () => { prevented += 1; },
        });
        expect(prevented).toBe(1);
        panel.paneBoxB.dispatch('drop', {
            dataTransfer: dt(['application/x-minibt-path'], {
                'application/x-minibt-path': 'C:/proj/z.py',
            }),
        });
        expect(opened).toEqual([['C:/proj/z.py', 1]]);
    });

    it('落在 PI 会话输入框里 → 不拦（那是加附件）✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        const opened: Array<[string, number]> = [];
        panel._openPathInPane = (path: string, pane: number) => {
            opened.push([path, pane]);
        };
        panel._bindPaneDrop(panel.paneBoxA, 0);
        const composer = {
            closest: (selector: string) =>
                selector === '.desk-pi-composer' ? {} : null,
        };
        let prevented = 0;
        panel.paneBoxA.dispatch('dragover', {
            target: composer,
            dataTransfer: dt(['application/x-minibt-path']),
            preventDefault: () => { prevented += 1; },
        });
        panel.paneBoxA.dispatch('drop', {
            target: composer,
            dataTransfer: dt(['application/x-minibt-path'], {
                'application/x-minibt-path': 'C:/proj/z.py',
            }),
            preventDefault: () => { prevented += 1; },
        });
        expect(prevented).toBe(0);                   // 不拦 → 输入框自己收附件 ✓
        expect(opened).toEqual([]);
    });

    it('别的东西（编辑器里的文字拖拽）→ 不拦 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        let prevented = 0;
        panel._bindPaneDrop(panel.paneBoxA, 0);
        panel.paneBoxA.dispatch('dragover', {
            dataTransfer: dt(['text/plain']),
            preventDefault: () => { prevented += 1; },
        });
        expect(prevented).toBe(0);
    });

    it('监听是**捕获阶段**（抢在 CodeMirror 之前）✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _bindPaneDrop('),
            SOURCE.indexOf('private _bindTabDrag('));
        expect(block).toContain("box.addEventListener('dragover'");
        expect(block).toContain("box.addEventListener('drop'");
        expect(block).toContain('}, true);');        // capture = true ✓
        expect(block).toContain('ev.stopPropagation();');
        expect(block).toContain("node.closest('.desk-pi-composer')");
    });

    it('没分屏时 pane 1 不接拖放 ✓', async () => {
        ({ EditorPanel } = await import('../src/desk/editor-panel'));
        const panel = makePanel();
        panel.splitOn = false;
        const opened: Array<[string, number]> = [];
        panel._openPathInPane = (path: string, pane: number) => {
            opened.push([path, pane]);
        };
        panel._bindPaneDrop(panel.paneBoxB, 1);
        let prevented = 0;
        panel.paneBoxB.dispatch('dragover', {
            dataTransfer: dt(['application/x-minibt-path']),
            preventDefault: () => { prevented += 1; },
        });
        expect(prevented).toBe(0);
    });
});
