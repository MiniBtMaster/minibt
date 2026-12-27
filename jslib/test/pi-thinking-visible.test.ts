/**
 * PI 助手会话页要显示模型思考过程（「思考」折叠卡）✓
 *
 * 回归：流式 thinking 事件不能丢，历史消息里的 thinking 也要画出来；
 * 最终正文和工具卡照常显示。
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
    chat.liveTimer = undefined;
    chat.liveAt = 0;
    chat.startedAt = Date.now();
    chat.roundClosed = true;
    chat.streaming = false;
    chat.follow = true;
    chat.sessionId = 's1';
    chat.model = 'deepseek-flash';
    chat.toolArgsMaxChars = 12000;
    chat.toolResultMaxChars = 200000;
    chat.thinkingMaxChars = 20000;
    chat.maxUiMessages = 600;
    chat.pruneUiMessages = 400;
    chat.streamPaintMs = 80;
    chat.history = [];
    chat.historyLimit = 100;
    chat.usage = {};
    chat.notices = [];
    chat.contextWarned = false;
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

describe('PI 思考过程显示', () => {
    it('流式 thinking 事件 → 画出「思考」折叠卡并保留最终结果 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'start', model: 'deepseek-flash' });
        chat.event({ id: 's1', event: 'thinking', text: '内部' });
        chat.event({ id: 's1', event: 'thinking', text: '思考内容' });
        chat.event({ id: 's1', event: 'delta', text: '最终' });
        chat.event({ id: 's1', event: 'delta', text: '结果' });
        chat.event({ id: 's1', event: 'done', cancelled: false, note: '' });
        const folds = chat.log.querySelectorAll('.think');
        expect(folds).toHaveLength(1);
        const foldBody = folds[0].querySelector('.desk-pi-fold-body');
        expect(foldBody.textContent).toContain('内部思考内容');
        const bodies = chat.log.querySelectorAll('.desk-pi-msg-body');
        expect(bodies).toHaveLength(1);
        expect(bodies[0].innerHTML).toContain('最终结果');
    });

    it('历史消息带 thinking → 恢复显示思考折叠卡 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.live = null;
        chat.streaming = false;
        chat.roundActions = () => new StubElement('div');
        chat.markdown = (text: string) => text;
        const row = new StubElement('div');
        chat.paintRound(row, {
            role: 'assistant', content: '历史最终结果',
            thinking: '历史思考内容', tools: [], model: 'deepseek-flash',
        });
        const folds = row.querySelectorAll('.think');
        expect(folds).toHaveLength(1);
        const foldBody = folds[0].querySelector('.desk-pi-fold-body');
        expect(foldBody.textContent).toContain('历史思考内容');
        const bodies = row.querySelectorAll('.desk-pi-msg-body');
        expect(bodies[0].innerHTML).toContain('历史最终结果');
    });
});
