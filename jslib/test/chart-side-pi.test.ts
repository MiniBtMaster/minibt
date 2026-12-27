/**
 * 图表右侧栏 PI 会话页（ChartSidePi）行为测试：
 * - 右侧栏 PI 图标按钮 → 鼠标落在菜单右上角（向左下展开）的 4 项菜单
 * - 「侧栏打开」= 默认会话嵌入侧栏；会话下拉可切换 / 刷新 / 新建
 * - 会话里文件链接 → 本页只读原始码预览（不打开编辑器）
 * - 输入框下方按钮：侧栏只保留模型 / 强度 / 权限 / 压缩 / 用量
 */
import { afterEach, describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';
import { closeMenu } from '../src/desk/menu';
import { setAppLanguage } from '../src/desk/app-language';
import { t } from '../src/desk/i18n';

afterEach(() => {
    closeMenu();
    setAppLanguage('zh');
});

function menuRow(dom: any, label: string): any {
    const menu = dom.body.children[0];
    return menu.children.find((child: any) => String(
        child.children[1]?.textContent
        || child.children[0]?.textContent || '') === label);
}

describe('ChartRightRail：PI 图标按钮与 4 项菜单', () => {
    it('菜单鼠标落在右上角（向左、向下展开），4 项顺序正确 ✓', async () => {
        const dom = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail: any = new ChartRightRail({});
        const buttons = rail.element.querySelectorAll('.desk-side-rail-btn');
        expect(buttons).toHaveLength(6);
        const piButton = buttons[5];
        expect(piButton.innerHTML).toContain('desk-side-pi-glyph');
        expect(piButton.innerHTML).toContain('>PI<');
        piButton.dispatch('click', { clientX: 700, clientY: 180 });
        const menu = dom.body.children[0];
        expect(menu.className).toContain('desk-menu');
        const labels = menu.children.map((row: any) => String(
            row.children.find((c: any) => String(c.className)
                .includes('desk-menu-label'))?.textContent || ''));
        expect(labels).toEqual(['侧栏打开', 'PI 助手打开', 'PI 悬浮球']);
        // 菜单宽 100（DOM stub）→ left = 700 - 100；top = 180（鼠标在右上角）
        expect(menu.style.left).toBe('600px');
        expect(menu.style.top).toBe('180px');
        closeMenu();
        rail.destroy();
    });

    it('后三项分别打开 PI 助手 / 同页编辑器 / PI 悬浮球 ✓', async () => {
        const dom = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        let assistant = 0;
        let float = 0;
        const rail: any = new ChartRightRail({
            onOpenPiAssistant: () => { assistant += 1; },
            onOpenPiFloat: () => { float += 1; },
        });
        const piButton = rail.element.querySelectorAll('.desk-side-rail-btn')[5];
        for (const [label, check] of [
            ['PI 助手打开', () => assistant],
            ['PI 悬浮球', () => float],
        ] as Array<[string, () => number]>) {
            piButton.dispatch('click', { clientX: 700, clientY: 180 });
            menuRow(dom, label).click();
            expect(check()).toBe(1);
            expect(dom.body.children[0]).toBeUndefined();
            assistant = 0;
            float = 0;
        }
        rail.destroy();
    });
});

describe('ChartSidePi：侧栏嵌入默认会话 / 切换 / 文件只读预览', () => {
    it('「侧栏打开」请求会话列表，默认会话落到下拉框并加载历史 ✓', async () => {
        const dom = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const calls: Array<[string, unknown]> = [];
        const rail: any = new ChartRightRail({
            onCommand: (cmd: string, payload?: unknown) => {
                calls.push([cmd, payload]);
            },
        });
        const piButton = rail.element.querySelectorAll('.desk-side-rail-btn')[5];
        piButton.dispatch('click', { clientX: 700, clientY: 180 });
        menuRow(dom, '侧栏打开').click();
        expect(rail.panelName).toBe('pi');
        expect(calls.filter(([cmd]) => cmd === 'pi_sessions').length)
            .toBeGreaterThan(0);
        rail.piOnPatch({
            type: 'pi_sessions',
            dir: 'C:/work',
            defaultSession: 's2',
            items: [
                { id: 's1', title: '第一个' },
                { id: 's2', title: '默认', default: true },
            ],
        });
        expect(calls).toContainEqual(['pi_history', { id: 's2' }]);
        const select = rail.element.querySelector('.desk-side-pi-sessions')!;
        expect(select.value).toBe('s2');
        expect(select.children.map((item: any) => item.value))
            .toEqual(['s1', 's2']);
        expect(select.children[1].textContent).toContain('◎');
        expect(rail.element.querySelectorAll('.desk-pi-chat')).toHaveLength(1);

        // 下拉切换会话 → 请求另一个会话历史 ✓
        select.value = 's1';
        select.dispatch('change');
        expect(calls).toContainEqual(['pi_history', { id: 's1' }]);
        expect(rail.element.querySelectorAll('.desk-pi-chat')).toHaveLength(2);

        // 新建会话带 PI 目录（pi_sessions.dir）✓
        rail.element.querySelector('.desk-side-pi-new')!.click();
        expect(calls).toContainEqual(['pi_new_session', {
            cwd: 'C:/work', title: '',
        }]);
        rail.destroy();
    });

    it('会话里的文件链接 → 本页只读原始码预览 + 跳编辑 / PI 助手 ✓', async () => {
        const dom = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const calls: Array<[string, unknown]> = [];
        const opened: Array<[string, string, number]> = [];
        const rail: any = new ChartRightRail({
            onCommand: (cmd: string, payload?: unknown) => {
                calls.push([cmd, payload]);
            },
            onOpenEditorPi: (path?: string, line?: number) => {
                opened.push(['editor', String(path || ''), Number(line || 0)]);
            },
            onOpenPiAssistant: (path?: string, line?: number) => {
                opened.push(['pi', String(path || ''), Number(line || 0)]);
            },
        });
        rail.setPanel('pi');
        const side = rail.sidePi;
        side.openFile('C:\\work\\demo.py', 3);
        expect(calls).toContainEqual(['editor_open', {
            path: 'C:\\work\\demo.py',
        }]);
        expect(side.previewEditorFile({
            path: 'C:\\work\\demo.py', name: 'demo.py',
            text: 'print(1)\n',
        })).toBe(true);
        // 消费一次后不再劫持下一次 editor_file ✓
        expect(side.previewEditorFile({ path: 'C:\\work\\demo.py' }))
            .toBe(false);
        const box = rail.element.querySelector('.desk-side-pi-source');
        expect(box).toBeTruthy();
        expect(box.textContent).toContain('demo.py · 原始码（只读）');
        // 预览只挂在右侧栏元素内（不是整页覆盖层）✓
        expect(rail.element.contains(box)).toBe(true);
        // 只读预览头部的「编辑」「PI」按钮 → 带着路径 / 行号跳到对应页面 ✓
        const actions = box.querySelectorAll('.desk-side-pi-source-open');
        expect(actions).toHaveLength(2);
        expect(actions[0].title).toBe('在编辑器中打开');
        expect(actions[1].title).toBe('在 PI 助手中打开');
        actions[0].click();
        actions[1].click();
        expect(opened).toEqual([
            ['editor', 'C:\\work\\demo.py', 3],
            ['pi', 'C:\\work\\demo.py', 3],
        ]);
        rail.destroy();
    });
});

describe('PiChat：输入框下方按钮可按页面配置', () => {
    it('侧栏配置：图标按钮 + tooltip 显示当前状态 ✓', async () => {
        installDom();
        setAppLanguage('zh');
        const { PiChat } = await import('../src/desk/pi-chat');
        const chat: any = Object.create(PiChat.prototype);
        chat.chips = new StubElement('div');
        chat.options = {
            chips: ['model', 'effort', 'permission', 'compress', 'usage'],
            iconChips: true,
            onCommand: () => undefined,
        };
        chat.model = 'deepseek-false';
        chat.effort = 'high';
        chat.permission = 'full';
        chat.compress = true;
        chat.compressAt = 0.9;
        chat.sessionId = 's1';
        chat.buildChips();
        const chips = chat.chips.children;
        expect(chips).toHaveLength(5);
        // 全是图标（无文字），每个都有当前状态 tooltip ✓
        for (const item of chips) {
            expect(item.className).toContain('icon');
            expect(item.innerHTML).toContain('<svg');
            expect(item.textContent).toBe('');
        }
        expect(chips.map((item: any) => item.title)).toEqual([
            'deepseek-false', 'high', '完全访问（不询问）', '自动 90%', '用量',
        ]);
        // 关闭自动压缩 → 状态 tooltip 变成「关」✓
        chat.compress = false;
        chat.buildChips();
        expect(chat.chips.children[3].title).toBe('关');
        // 发送按钮也缩成图标，tooltip 保持状态 ✓
        chat.sendButton = new StubElement('button');
        chat.options.onCommand = () => undefined;
        chat.streaming = false;
        chat._hasDraft = () => false;
        chat._syncSendButton();
        expect(chat.sendButton.textContent).toBe('→');
        expect(chat.sendButton.title).toBe('发送（Enter）');
    });

    it('不传 chips / iconChips → 保持全部旧文字按钮（含 @ / 语音）✓', async () => {
        installDom();
        setAppLanguage('zh');
        const { PiChat } = await import('../src/desk/pi-chat');
        const chat: any = Object.create(PiChat.prototype);
        chat.chips = new StubElement('div');
        chat.options = { onCommand: () => undefined };
        chat.model = 'm';
        chat.effort = 'medium';
        chat.permission = 'full';
        chat.compress = false;
        chat.compressAt = 0.9;
        chat.sessionId = 's1';
        chat.buildChips();
        expect(chat.chips.children).toHaveLength(7);
        expect(chat.chips.children[0].textContent).toBe('@');
        expect(chat.chips.children[6].textContent).toBe('🎤');
        expect(chat.chips.children[1].textContent).toContain('模型：m');
    });
});

describe('图表页共享接线：编辑器 / 文件预览 / PI 补丁目标', () => {
    it('openPiEditorDefault 只打开本页编辑器（不再切默认会话）；带 path 打开文件 ✓', async () => {
        installDom();
        const M = (await import('../src/desk/chart-page-shared'))
            .chartPageSharedMethods as any;
        const calls: Array<[string, ...unknown[]]> = [];
        const page: any = {
            openEditor: () => calls.push(['openEditor']),
            editorPanel: {
                openPiDefaultSession: () =>
                    calls.push(['openPiDefaultSession']),
                openFileAt: (path: string, line: number) =>
                    calls.push(['openFileAt', path, line]),
            },
        };
        M.openPiEditorDefault.call(page);
        expect(calls).toEqual([['openEditor']]);
        calls.length = 0;
        M.openPiEditorDefault.call(page, '/tmp/a.py', 7);
        expect(calls).toEqual([
            ['openEditor'], ['openFileAt', '/tmp/a.py', 7],
        ]);
    });

    it('previewEditorFile / chartPiTarget 转发到右侧栏 ✓', async () => {
        installDom();
        const M = (await import('../src/desk/chart-page-shared'))
            .chartPageSharedMethods as any;
        const seen: any[] = [];
        const sideRail = {
            previewEditorFile: (file: any) => {
                seen.push(file);
                return true;
            },
        };
        const page: any = { sideRail };
        expect(M.chartPiTarget.call(page)).toBe(sideRail);
        expect(M.previewEditorFile.call(page, { path: 'a.py' })).toBe(true);
        expect(seen).toEqual([{ path: 'a.py' }]);
    });

    it('EditorPanel：默认会话有列表时直接打开 / 没列表时等 pi_sessions ✓', async () => {
        installDom();
        const { EditorPanel } = await import('../src/desk/editor-panel');
        const panel: any = Object.create(EditorPanel.prototype);
        const calls: Array<[string, unknown]> = [];
        const opened: string[] = [];
        panel.options = {
            onCommand: (cmd: string, payload?: unknown) => {
                calls.push([cmd, payload]);
            },
        };
        panel.piEnabled = true;
        panel.piOpen = true;
        panel.piInstalled = null;
        panel.piRows = [{ id: 's1' }, { id: 's2' }];
        panel.piDefaultSession = 's2';
        panel.piOpenDefaultPending = false;
        panel.show = () => undefined;
        panel.openPiSession = (id: string) => { opened.push(id); };
        panel._piFlag = () => ({ pi: true });
        panel.openPiDefaultSession();
        expect(opened).toEqual(['s2']);
        expect(panel.piOpenDefaultPending).toBe(false);

        // 列表还没到 → 记住 pending 并请求会话列表，等补丁到了再开 ✓
        panel.piRows = [];
        panel.piDefaultSession = '';
        opened.length = 0;
        panel.openPiDefaultSession();
        expect(opened).toEqual([]);
        expect(panel.piOpenDefaultPending).toBe(true);
        expect(calls).toContainEqual(['pi_sessions', { pi: true }]);
    });
});

describe('EditorPanel：piEnabled=false（图表底部编辑器只做文件编辑）', () => {
    it('隐藏 PI 入口 / 忽略 PI 补丁，但文件编辑入口仍可用 ✓', async () => {
        installDom();
        const { EditorPanel } = await import('../src/desk/editor-panel');
        const panel: any = Object.create(EditorPanel.prototype);
        panel.piEnabled = false;
        panel.open = new Map();
        panel.piTabs = new Map();
        panel.piRows = [];
        panel.options = { onCommand: () => undefined };
        let shows = 0;
        let proposed = 0;
        panel.show = () => { shows += 1; };
        panel._onPiProposal = () => { proposed += 1; };
        // PI 补丁直接忽略（连 PI 提案也不弹）✓
        panel.piOnPatch({ type: 'pi_proposal', path: 'a.py' });
        expect(proposed).toBe(0);
        expect(panel.piCapable()).toBe(false);
        // 入口方法保留但 no-op ✓
        panel.openPiSession('s1');
        panel.openPiSidebar();
        panel.openPiDefaultSession();
        expect(shows).toBe(0);
        expect(panel.piTabs.size).toBe(0);
        expect(panel._aiSendMenu('file', 'a.py', 'x')).toEqual([]);
        // 文件编辑入口仍可用：openFileAt 打开编辑器并跳行 ✓
        const opened: Array<[string, number, boolean]> = [];
        panel.show = () => { shows += 1; };
        panel._openAt = (path: string, line: number, split = false) => {
            opened.push([path, line, split]);
        };
        panel.openFileAt('/tmp/a.py', 4);
        expect(shows).toBe(1);
        expect(opened).toEqual([['/tmp/a.py', 4, false]]);
    });

    it('右键菜单隐藏「发给 AI」；PI 助手实例仍显示 ✓', async () => {
        const dom = installDom();
        setAppLanguage('zh');
        const { EditorPanel } = await import('../src/desk/editor-panel');
        const panel: any = Object.create(EditorPanel.prototype);
        panel.piEnabled = false;
        panel.open = new Map([['a.py', {
            path: 'a.py', text: 'print(1)', temp: false,
            editor: { selectAll: () => undefined },
        }]]);
        panel.activePath = 'a.py';
        panel.piTabs = new Map();
        panel.piRows = [];
        panel.options = { onCommand: () => undefined };
        panel._currentSelection = () => ({ path: 'a.py', code: '' });
        panel._anchor = () => new StubElement('span');
        panel._editorMenu(10, 10);
        let labels = dom.body.querySelectorAll('.desk-menu-label')
            .map((node: any) => String(node.textContent || ''));
        expect(labels).not.toContain(t('editor.menu.sendAi'));
        closeMenu();
        panel.piEnabled = true;
        panel._editorMenu(10, 10);
        labels = dom.body.querySelectorAll('.desk-menu-label')
            .map((node: any) => String(node.textContent || ''));
        expect(labels).toContain(t('editor.menu.sendAi'));
        closeMenu();
    });
});

describe('图表编辑器实例关闭 PI 能力 / PI 助手页保留 ✓', () => {
    it('ChartPage / LocalChartPage 传 piEnabled: false；PiPage 传 true ✓', () => {
        expect(readFileSync('src/desk/chart-page.ts', 'utf8'))
            .toContain('piEnabled: false');
        expect(readFileSync('src/desk/local-chart-page.ts', 'utf8'))
            .toContain('piEnabled: false');
        expect(readFileSync('src/desk/pi-page.ts', 'utf8'))
            .toContain('piEnabled: true');
    });
});
