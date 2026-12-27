/**
 * 最终结论必须渲染成 markdown（用户 2026-12-25：偶尔还是纯文本）
 *
 * 流式正文是纯文本（`.streaming`），收尾要换成 `innerHTML = markdown(content)`。
 * 只要有一条路径漏了这一步（`live`/`liveEl` 被清、DOM 换过…），那一行就永远
 * 停在纯文本 ✗ → 现在用 `dataset.md` 标记 + 收尾兜底**自愈** ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const SRC = readFileSync('src/desk/pi-chat.ts', 'utf8').replace(/\r\n/g, '\n');

let PiChat: any;

function makeChat(): any {
    installDom();
    const chat: any = Object.create(PiChat.prototype);
    chat.log = new StubElement('div');
    chat.jump = new StubElement('div');
    chat.status = new StubElement('div');
    chat.meter = new StubElement('div');
    chat.input = new StubElement('input');
    chat.messages = [];
    chat.notices = [];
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
    chat.streaming = false;
    chat.follow = true;
    chat.sessionId = 's1';
    chat.model = 'm';
    chat.toolArgsMaxChars = 4000;
    chat.thinkingMaxChars = 20000;
    chat.maxUiMessages = 600;
    chat.pruneUiMessages = 590;
    chat.streamPaintMs = 80;
    chat.usage = {};
    chat.liveAt = 0;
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

function bodies(chat: any): any[] {
    return chat.log.querySelectorAll('.desk-pi-msg-body');
}

function lastHtml(chat: any): string {
    const list = bodies(chat);
    return String(list.length ? list[list.length - 1].innerHTML : '');
}

describe('最终结论必须是 markdown（自愈）', () => {
    it('正常流式：delta → done → 正文是 markdown ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'start', model: 'm' });
        chat.event({ id: 's1', event: 'delta', text: '## 验证\n- **a** 1\n' });
        chat.paintLive();
        expect(bodies(chat)[0].dataset.md).not.toBe('1');
        chat.event({ id: 's1', event: 'done', cancelled: false });
        expect(lastHtml(chat)).toContain('<h4>');
        expect(bodies(chat)[0].dataset.md).toBe('1');
    });

    it('收尾时 live 已经丢了（bind/render 清过）→ done 也会补上 markdown ✓',
        async () => {
            ({ PiChat } = await import('../src/desk/pi-chat'));
            const chat = makeChat();
            chat.event({ id: 's1', event: 'start', model: 'm' });
            chat.event({ id: 's1', event: 'delta', text: '## 验证\n- a\n' });
            chat.paintLive();                       // 纯文本（流式中）
            expect(lastHtml(chat)).not.toContain('<h4>');
            // 模拟：中途 bind()/render() 把 live 清了（原 bug 现场）
            chat.live = null;
            chat.liveEl = null;
            chat.roundClosed = true;
            chat.event({ id: 's1', event: 'done', cancelled: false });
            expect(lastHtml(chat)).toContain('<h4>');
        });

    it('`_ensureRowMarkdown` 幂等：已经是 markdown 就不再动 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'start', model: 'm' });
        chat.event({ id: 's1', event: 'delta', text: '## 标题\n- a\n' });
        chat.event({ id: 's1', event: 'done', cancelled: false });
        const message = chat.messages[chat.messages.length - 1];
        const row = chat.rowNodes.get(message);
        const before = lastHtml(chat);
        chat._ensureRowMarkdown(row, message);
        expect(lastHtml(chat)).toBe(before);
    });

    it('纯文本残留（dataset.md 空）→ `_ensureRowMarkdown` 会修 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'start', model: 'm' });
        chat.event({ id: 's1', event: 'delta', text: '## 验证\n- a\n' });
        chat.paintLive();
        const message = chat.messages[chat.messages.length - 1];
        const row = chat.rowNodes.get(message);
        expect(bodies(chat)[0].dataset.md).not.toBe('1');
        chat._ensureRowMarkdown(row, message);
        expect(lastHtml(chat)).toContain('<h4>');
        expect(bodies(chat)[0].dataset.md).toBe('1');
        expect(bodies(chat)[0].classList.contains('streaming')).toBe(false);
    });

    it('超过 40000 字仍走纯文本（保持原策略）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        const big = '## 大\n' + 'x'.repeat(41000);
        chat.event({ id: 's1', event: 'start', model: 'm' });
        chat.event({ id: 's1', event: 'delta', text: big });
        chat.event({ id: 's1', event: 'done', cancelled: false });
        expect(lastHtml(chat)).not.toContain('<h4>');
        expect(bodies(chat)[0].dataset.md).toBe('');
    });

    it('源码：patchRound 的条件里有 `dataset.md !== \'1\'` 自愈 ✓', () => {
        expect(SRC).toContain("|| (!streamingNow && body.dataset.md !== '1'))");
        expect(SRC).toContain('private _ensureRowMarkdown(');
        expect(SRC).toContain('private _ensureLastRowMarkdown(): void {');
        expect(SRC).toContain('this._ensureLastRowMarkdown();');
    });
});
