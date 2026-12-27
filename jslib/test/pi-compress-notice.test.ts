/**
 * 「压缩完成」要有提醒（用户 2026-12-19）
 *
 * 以前：点「压缩 → 立即压缩」后，后端先推 `appended`「正在压缩更早的对话…」，
 * 压完推 `compressed` → 前端 `event()` 里 `compressed` **直接 return** ✗
 * → 对话里永远挂着那条占位行，看不出压完没有、也没有任何「完成」提示。
 *
 * 现在：`compressed` 把那条占位行**改成结果**
 * 「压缩完成：12 条消息 → 1 条（合并 11 条成摘要） · 上下文 6,800 tokens · 3.4%」✓
 * 失败 → 占位行改成「压缩失败：…」✓
 * 自动压缩（到 60% 自己压，`manual` 不是 true）→ 只更新底部状态栏，
 * **不往对话里塞新行**（用户 2026-12-19：「这个作用不大」✓）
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

function notes(chat: any): StubElement[] {
    return chat.log.querySelectorAll('.desk-pi-note');
}

describe('压缩完成要有提醒', () => {
    it('手动压缩：占位行 → 「压缩完成：…」+ 标签变「完成」✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'appended',
            text: '正在压缩更早的对话…' });
        expect(notes(chat)).toHaveLength(1);
        expect(notes(chat)[0].textContent).toContain('正在压缩更早的对话');
        chat.event({ id: 's1', event: 'compressed', manual: true,
            before: 12, after: 1, dropped: 11, chars: 640,
            context: 6800, window: 200000, percent: 3.4 });
        // ★ 不是新增一行，是把占位行**改掉** ✓
        expect(notes(chat)).toHaveLength(1);
        const row = notes(chat)[0];
        expect(row.textContent).toContain('压缩完成');
        expect(row.textContent).toContain('12 条消息 → 1 条');
        expect(row.textContent).toContain('合并 11 条成摘要');
        expect(row.textContent).toContain('3.4%');
        expect(row.className).toContain('ok');
        const tag = row.querySelector('.desk-pi-note-tag');
        expect(tag?.textContent).toBe('完成');
        expect(chat.status.textContent).toContain('压缩完成');
        // 本地 notices 里也不能再留着「正在压缩…」（否则下次刷新又冒出来 ✗）
        expect(chat.notices.some((item: any) =>
            String(item.text).includes('正在压缩'))).toBe(false);
    });

    it('手动压缩但占位行没有（重连/丢事件）→ 补一行 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'compressed', manual: true,
            note: '压缩完成：更早的对话已合并成摘要' });
        expect(notes(chat)).toHaveLength(1);
        expect(notes(chat)[0].textContent).toContain('压缩完成');
        expect(notes(chat)[0].className).toContain('ok');
    });

    it('自动压缩（manual 不是 true）→ 不往对话里塞行，只改状态栏 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'compressed', auto: true,
            before: 30, after: 1, dropped: 29, percent: 2.1 });
        expect(notes(chat)).toHaveLength(0);
        expect(chat.status.textContent).toContain('压缩完成');
    });

    it('自动压缩不碰已经压完的那条「压缩完成」行 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'appended',
            text: '正在压缩更早的对话…' });
        chat.event({ id: 's1', event: 'compressed', manual: true,
            before: 12, after: 1, dropped: 11, percent: 3.4 });
        const before = notes(chat)[0].textContent;
        chat.event({ id: 's1', event: 'compressed', auto: true,
            before: 40, after: 1, dropped: 39, percent: 1.2 });
        expect(notes(chat)).toHaveLength(1);
        expect(notes(chat)[0].textContent).toBe(before);
    });

    it('压缩失败 → 占位行改成「压缩失败：…」+ 标签「失败」✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.event({ id: 's1', event: 'appended',
            text: '正在压缩更早的对话…' });
        chat.event({ id: 's1', event: 'error', retry: true,
            error: '压缩失败：超时' });
        const row = notes(chat)[0];
        expect(row.textContent).toContain('压缩失败');
        expect(row.className).toContain('error');
        expect(row.querySelector('.desk-pi-note-tag')?.textContent)
            .toBe('失败');
        expect(chat.status.textContent).toContain('压缩失败');
    });
});
