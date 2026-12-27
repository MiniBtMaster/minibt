/**
 * 「排队中」消息列表（用户 2026-12-19）
 *
 * 以前：排队 / 追加 / 立即发送的消息**在界面上看不到** ✗
 * 现在：`queue` 事件（后端每队列变化推一次）→ 输出区下面、输入框上面
 *      画出「排队中 N 条」+ 每条一行（序号 / 立即·追加·排队 / 文字 / 📎数）✓
 *      队列空了自动隐藏 ✓
 */
import { describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

let PiChat: any;

function makeChat(): any {
    installDom();
    const chat: any = Object.create(PiChat.prototype);
    chat.log = new StubElement('div');
    chat.jump = new StubElement('div');
    chat.status = new StubElement('div');
    chat.meter = new StubElement('div');
    chat.queueBar = new StubElement('div');
    chat.queueItems = [];
    chat.messages = [];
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
    chat.streaming = false;
    chat.follow = true;
    chat.sessionId = 's1';
    chat.model = 'test-model';
    chat.notices = [];
    chat.options = { onCommand: () => undefined, onToast: () => undefined };
    chat.renderMeter = () => undefined;
    chat.buildChips = () => undefined;
    chat._syncSendButton = () => undefined;
    chat.scrollToEnd = () => undefined;
    chat._updateScrollbar = () => undefined;
    chat.scheduleNav = () => undefined;
    chat.checkContextWarn = () => undefined;
    return chat;
}

function rows(chat: any): StubElement[] {
    return chat.queueBar.querySelectorAll('.desk-pi-queue-item');
}

describe('排队中列表', () => {
    it('`queue` 事件 → 画出「排队中 N 条」+ 每条一行 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.queueBar.style.display = 'none';
        chat.event({ id: 's1', event: 'queue', items: [
            { text: '第一条排队', mode: 'queue', attachments: [] },
            { text: '第二条追加', mode: 'append',
              attachments: [{ name: 'a.png', kind: 'image' }] },
            { text: '马上发', mode: 'now', attachments: [] },
        ] });
        expect(chat.queueBar.style.display).toBe('');
        expect(chat.queueBar.querySelector('.desk-pi-queue-head')
            ?.textContent).toContain('排队中 3 条');
        const items = rows(chat);
        expect(items).toHaveLength(3);
        expect(items[0].className).toContain('next');
        expect(items[0].querySelector('.desk-pi-queue-tag')?.textContent)
            .toBe('排队');
        expect(items[1].querySelector('.desk-pi-queue-tag')?.textContent)
            .toBe('追加');
        expect(items[2].querySelector('.desk-pi-queue-tag')?.textContent)
            .toBe('立即');
        expect(items[1].querySelector('.desk-pi-queue-files')?.textContent)
            .toContain('1');
        expect(items[0].querySelector('.desk-pi-queue-order')?.textContent)
            .toBe('1');
    });

    it('队列空了 → 自动隐藏（不占位置）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'queue', items: [
            { text: 'A', mode: 'queue', attachments: [] },
        ] });
        expect(chat.queueBar.style.display).toBe('');
        chat.event({ id: 's1', event: 'queue', items: [] });
        expect(chat.queueBar.style.display).toBe('none');
        expect(rows(chat)).toHaveLength(0);
        expect(chat.queueBar.textContent).toBe('');
    });

    it('太长的文字裁到 120 字（不让队列把界面撑爆）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'queue', items: [
            { text: 'x'.repeat(500), mode: 'queue', attachments: [] },
        ] });
        const text = rows(chat)[0].querySelector('.desk-pi-queue-text')
            ?.textContent || '';
        expect(text.length).toBeLessThanOrEqual(121);
        expect(text.endsWith('…')).toBe(true);
    });

    it('只有附件没有文字 → 显示「（请看附件）」✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'queue', items: [
            { text: '', mode: 'queue',
              attachments: [{ name: 'a.png', kind: 'image' }] },
        ] });
        expect(rows(chat)[0].querySelector('.desk-pi-queue-text')?.textContent)
            .toBe('（请看附件）');
    });

    it('`bind(session)`（重开 / 切会话）→ 恢复排队列表 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.setQueue = chat.setQueue.bind(chat);
        chat.renderQueueBar = chat.renderQueueBar.bind(chat);
        chat.queueItems = [{ text: '恢复', mode: 'queue', attachments: [] }];
        chat.renderQueueBar();
        expect(rows(chat)).toHaveLength(1);
        expect(chat.queueBar.style.display).toBe('');
    });

    it('可收起 / 展开排队列表 + 全部清除按钮 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.commands = [];
        chat.options.onCommand = (cmd: string, payload: any) => {
            chat.commands.push([cmd, payload]);
        };
        chat.event({ id: 's1', event: 'queue', items: [
            { text: 'A', mode: 'queue', attachments: [] },
        ] });
        chat.queueBar.querySelector('.desk-pi-queue-toggle')?.click();
        expect(rows(chat)).toHaveLength(0);
        chat.queueBar.querySelector('.desk-pi-queue-toggle')?.click();
        expect(rows(chat)).toHaveLength(1);
        chat.queueBar.querySelector('.desk-pi-queue-clear')?.click();
        expect(chat.commands).toContainEqual(['pi_queue_op', {
            id: 's1', action: 'clear' }]);
    });

    it('编辑图标 → 内联 textarea，Enter 保存发给后端 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.commands = [];
        chat.options.onCommand = (cmd: string, payload: any) => {
            chat.commands.push([cmd, payload]);
        };
        chat.event({ id: 's1', event: 'queue', items: [
            { text: '旧文本', mode: 'queue', attachments: [] },
        ] });
        const row = rows(chat)[0];
        row.querySelector('.desk-pi-queue-icon')?.click();
        const input = rows(chat)[0].querySelector('.desk-pi-queue-edit');
        expect(input).toBeTruthy();
        if (input) {
            input.value = '新文本';
            input.dispatch('keydown', { key: 'Enter', shiftKey: false });
        }
        expect(chat.commands).toContainEqual(['pi_queue_op', {
            id: 's1', action: 'edit', index: 0, text: '新文本' }]);
    });

    it('删除 / 立即发送按钮分别发 remove / now 操作 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.commands = [];
        chat.options.onCommand = (cmd: string, payload: any) => {
            chat.commands.push([cmd, payload]);
        };
        chat.event({ id: 's1', event: 'queue', items: [
            { text: 'A', mode: 'queue', attachments: [] },
        ] });
        const row = rows(chat)[0];
        row.querySelector('.desk-pi-queue-icon.danger')?.click();
        row.querySelector('.desk-pi-queue-now')?.click();
        expect(chat.commands).toContainEqual(['pi_queue_op', {
            id: 's1', action: 'remove', index: 0 }]);
        expect(chat.commands).toContainEqual(['pi_queue_op', {
            id: 's1', action: 'now', index: 0 }]);
    });
});
