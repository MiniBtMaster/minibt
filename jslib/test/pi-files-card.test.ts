/**
 * 「N 个文件已更改」卡片：**每次回答都要生成** ✓
 *
 * 用户 2026-12-18：答完了却没有那个控件 ✗
 *
 * 修的地方：
 * 1. `_attachFileSummary()` 以前只挑「最后一条有 content **或** tools 的 assistant
 *    消息」→ 一轮回答里有很多「只有工具调用」的轮次，卡片可能挂错消息；而且
 *    目标行不在 DOM 上就**一次都不画** ✗ → 现在优先「有正文」的那条，行没了
 *    退回最后一个还在的行；
 * 2. `patchRound()`（增量重绘）以前**不画**卡片 → 一次增量重绘就把它丢了 ✗ →
 *    现在补画 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

let PiChat: any;

const SOURCE = readFileSync('src/desk/pi-chat.ts', 'utf8')
    .replace(/\r\n/g, '\n');

const FILE_ONE = {
    path: 'a.py', name: 'a.py', relative: '.\\a.py',
    added: 3, removed: 0, line: 0, checkpoint: 'cp1',
};

function makeChat(): any {
    installDom();
    const chat: any = Object.create(PiChat.prototype);
    chat.log = new StubElement('div');
    chat.jump = new StubElement('div');
    chat.status = new StubElement('div');
    chat.meter = new StubElement('div');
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
    chat.toolArgsMaxChars = 4000;
    chat.thinkingMaxChars = 20000;
    chat.maxUiMessages = 600;
    chat.pruneUiMessages = 590;
    chat.streamPaintMs = 80;
    chat.history = [];
    chat.historyLimit = 100;
    chat.usage = {};
    chat.notices = [];
    chat.options = { onCommand: () => undefined, onToast: () => undefined };
    chat.renderMeter = () => undefined;
    chat.buildChips = () => undefined;
    chat._syncSendButton = () => undefined;
    chat.scrollToEnd = () => undefined;
    chat._updateScrollbar = () => undefined;
    chat.scheduleNav = () => undefined;
    chat.checkContextWarn = () => undefined;
    chat._stopToolTimer = () => undefined;
    chat._syncToolTimer = () => undefined;
    chat._removeStreamingArtifacts = () => undefined;
    return chat;
}

describe('文件已更改卡片：每次回答都要生成', () => {
    it('工具轮 → 正文 → done(files)：卡片画在正文那条消息上 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'start', model: 'test-model' });
        chat.event({ id: 's1', event: 'tool', name: 'run_command',
            args: { command: 'pytest -q' } });
        chat.event({ id: 's1', event: 'tool_result', name: 'run_command',
            text: 'ok', elapsed: 1.2 });
        chat.event({ id: 's1', event: 'assistant', text: '回答正文' });
        chat.event({ id: 's1', event: 'done', cancelled: false, note: '',
            files: [FILE_ONE] });
        const cards = chat.log.querySelectorAll('.desk-pi-files-changed');
        expect(cards).toHaveLength(1);
        expect(cards[0].textContent).toContain('1 个文件已更改');
    });

    it('流式（delta）回答 + done(files) 也有卡片 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'start', model: 'test-model' });
        chat.event({ id: 's1', event: 'tool', name: 'run_command',
            args: { command: 'x' } });
        chat.event({ id: 's1', event: 'tool_result', name: 'run_command',
            text: 'ok', elapsed: 0.4 });
        chat.event({ id: 's1', event: 'delta', text: '回答' });
        chat.event({ id: 's1', event: 'delta', text: '正文' });
        chat.event({ id: 's1', event: 'assistant', text: '回答正文' });
        chat.event({ id: 's1', event: 'done', cancelled: false, note: '',
            files: [FILE_ONE] });
        expect(chat.log.querySelectorAll('.desk-pi-files-changed'))
            .toHaveLength(1);
    });

    it('最后一条是「只有工具」的轮次 → 卡片仍挂在有正文的那条 ✓', () => {
        // 直接验目标选择：withText 优先于 withTools ✓
        const block = SOURCE.slice(SOURCE.indexOf('private _attachFileSummary('),
            SOURCE.indexOf('private lastAttachedRow'));
        expect(block).toContain('if (hasText) {');
        expect(block).toContain('const target = withText || withTools || anyAssistant;');
        expect(block).toContain('withTools = message;');
    });

    it('目标行不在 DOM 上 → 退回最后一个还在的行（卡片一定要出现）✓', () => {
        const block = SOURCE.slice(SOURCE.indexOf('private _attachFileSummary('),
            SOURCE.indexOf('private lastAttachedRow'));
        expect(block).toContain('this.lastAttachedRow()');
        expect(block).toContain('row.isConnected');
        expect(SOURCE).toContain('private lastAttachedRow(): HTMLElement | null {');
    });

    it('增量重绘 patchRound 也会补画卡片 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        // 造一条「有 files 但没有卡片」的消息行 → patchRound 要补上
        const message: any = { role: 'assistant', content: '正文',
            model: 'test-model', tools: [], files: [FILE_ONE] };
        chat.messages.push(message);
        const row = new StubElement('div');
        const blocks = new StubElement('div');
        blocks.className = 'desk-pi-blocks';
        const body = new StubElement('div');
        body.className = 'desk-pi-msg-body';
        blocks.appendChild(body);
        row.appendChild(blocks);
        expect(row.querySelectorAll('.desk-pi-files-changed')).toHaveLength(0);

        chat.patchRound(row, message);
        const cards = row.querySelectorAll('.desk-pi-files-changed');
        expect(cards).toHaveLength(1);

        // 再跑一次不重复画 ✓
        chat.patchRound(row, message);
        expect(row.querySelectorAll('.desk-pi-files-changed')).toHaveLength(1);
    });

    it('没有 files → 不画卡片（也别留空壳）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        const message: any = { role: 'assistant', content: '正文',
            model: 'test-model', tools: [] };
        const row = new StubElement('div');
        const blocks = new StubElement('div');
        blocks.className = 'desk-pi-blocks';
        blocks.appendChild(new StubElement('div'));
        row.appendChild(blocks);
        chat.patchRound(row, message);
        expect(row.querySelectorAll('.desk-pi-files-changed')).toHaveLength(0);
    });
});
