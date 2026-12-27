/**
 * ① 交互中 Enter 弹「排队 / 立即 / 追加发送」菜单 → **再按一次 Enter = 排队发送**
 *    （用户 2026-12-24）
 * ② 保存布局后「布局管理」里要能看到（布局列表补丁广播给所有同类页 ✓）
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const CHAT = readFileSync('src/desk/pi-chat.ts', 'utf8').replace(/\r\n/g, '\n');
const APP = readFileSync('src/desk/app.ts', 'utf8').replace(/\r\n/g, '\n');
const CHART = readFileSync('src/desk/chart-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const LOCAL = readFileSync('src/desk/local-chart-page.ts', 'utf8')
    .replace(/\r\n/g, '\n');

let PiChat: any;

function makeChat(): any {
    installDom();
    const chat: any = Object.create(PiChat.prototype);
    chat.log = new StubElement('div');
    chat.jump = new StubElement('div');
    chat.status = new StubElement('div');
    chat.meter = new StubElement('div');
    chat.input = new StubElement('input');
    chat.sendButton = new StubElement('button');
    chat.attachBar = null;
    chat.messages = [];
    chat.attachments = [];
    chat.refs = new Set();
    chat.imageCache = new Map();
    chat.rowNodes = new WeakMap();
    chat.toolNodes = new WeakMap();
    chat.navRows = [];
    chat.navMeta = [];
    chat.navButtonOf = new WeakMap();
    chat.navKeyOf = new WeakMap();
    chat.live = null;
    chat.liveEl = null;
    chat.liveTool = null;
    chat.liveBodyContent = '';
    chat.roundClosed = true;
    chat.streaming = true;
    chat.follow = true;
    chat.sessionId = 's1';
    chat.model = 'test-model';
    chat.maxUiMessages = 600;
    chat.pruneUiMessages = 590;
    chat.streamPaintMs = 80;
    chat.history = [];
    chat.historyAt = -1;
    chat.historyLimit = 100;
    chat.usage = {};
    chat.notices = [];
    chat.sendModeMenu = false;
    chat.commands = [];
    chat.options = {
        onCommand: (cmd: string, payload: any) => {
            chat.commands.push([cmd, payload]);
        },
        onToast: () => undefined,
    };
    chat.renderMeter = () => undefined;
    chat.buildChips = () => undefined;
    chat._syncSendButton = () => undefined;
    chat.scrollToEnd = () => undefined;
    chat._updateScrollbar = () => undefined;
    chat.scheduleNav = () => undefined;
    chat.scheduleDraft = () => undefined;
    chat.checkContextWarn = () => undefined;
    chat._stopToolTimer = () => undefined;
    chat._syncToolTimer = () => undefined;
    chat._finishLiveRow = () => undefined;
    chat._removeStreamingArtifacts = () => undefined;
    return chat;
}

describe('交互中 Enter → 再按一次 = 排队发送', () => {
    it('第一次 Enter 只是弹菜单（不发消息）✓', async () => {
        installDom();
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const { menuOpen } = await import('../src/desk/menu');
        const chat = makeChat();
        chat.input.value = '下一句';
        chat._onEnterKey();
        expect(menuOpen()).toBe(true);
        expect(chat.commands.filter(([cmd]: any[]) =>
            cmd === 'pi_send')).toHaveLength(0);
    });

    it('菜单开着时再按 Enter → 直接「排队发送」（send_mode=queue）✓',
        async () => {
            installDom();
            ({ PiChat } = await import('../src/desk/pi-chat'));
            const { menuOpen } = await import('../src/desk/menu');
            const chat = makeChat();
            chat.input.value = '下一句';
            chat._onEnterKey();                 // 弹菜单
            expect(chat.sendModeMenu).toBe(true);
            chat._onEnterKey();                 // 再按一次 → 排队发送
            expect(menuOpen()).toBe(false);
            expect(chat.sendModeMenu).toBe(false);
            const sends = chat.commands.filter(([cmd]: any[]) =>
                cmd === 'pi_send');
            expect(sends).toHaveLength(1);
            expect(sends[0][1].send_mode).toBe('queue');
        });

    it('菜单被点别处关掉后 → Enter 又是重新弹菜单（不会误发）✓',
        async () => {
            installDom();
            ({ PiChat } = await import('../src/desk/pi-chat'));
            const { closeMenu, menuOpen } = await import('../src/desk/menu');
            const chat = makeChat();
            chat.input.value = '下一句';
            chat._onEnterKey();
            expect(menuOpen()).toBe(true);
            closeMenu();                        // 用户点了别处 → 菜单关了
            chat._onEnterKey();
            expect(chat.commands.filter(([cmd]: any[]) =>
                cmd === 'pi_send')).toHaveLength(0);
            expect(menuOpen()).toBe(true);
        });

    it('空闲（不在交互中）→ Enter 还是直接发送 ✓', async () => {
        installDom();
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.streaming = false;
        chat.input.value = '你好';
        chat._onEnterKey();
        const sends = chat.commands.filter(([cmd]: any[]) =>
            cmd === 'pi_send');
        expect(sends).toHaveLength(1);
        expect(sends[0][1].send_mode).toBe('');
    });

    it('源码：Enter 走 `_onEnterKey`，菜单开着就 `_submit(\'queue\')` ✓', () => {
        expect(CHAT).toContain('this._onEnterKey();');
        expect(CHAT).toContain("private _onEnterKey(): void {");
        expect(CHAT).toContain("this._submit('queue');");
        expect(CHAT).toContain('private _sendModeMenuVisible(): boolean {');
    });
});

describe('保存布局后「布局管理」要能看到', () => {
    it('`layouts` 补丁广播给所有同类页面（不再只看激活页）✓', () => {
        const start = APP.indexOf("case 'layouts': {");
        expect(start).toBeGreaterThan(-1);
        const block = APP.slice(start, APP.indexOf("case 'replay':", start));
        expect(block).toContain('for (const item of this.pages.values())');
        expect(block).toContain('item instanceof LocalChartPage');
        expect(block).toContain('item instanceof ChartPage');
        expect(block).not.toContain('this._activeChartPage();');
        expect(block).not.toContain('this._activeLocalPage();');
    });

    it('打开布局管理前先把手上的列表喂给弹窗 ✓', () => {
        for (const [name, src] of [['chart-page', CHART],
            ['local-chart-page', LOCAL]] as Array<[string, string]>) {
            const start = src.indexOf('openLayoutManager(): void {');
            expect(start, name).toBeGreaterThan(-1);
            const block = src.slice(start, start + 2600);
            expect(block, name)
                .toContain('this.layoutManager.setRows(this.layouts');
            expect(block.indexOf('setRows(this.layouts'), name)
                .toBeLessThan(block.indexOf('this.layoutManager.open()'));
        }
    });
});
