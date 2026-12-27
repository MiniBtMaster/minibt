/**
 * 文字+图片发出去**没反应**（用户 2026-12-19）
 *
 * 现象：输入框粘了截图再发 → 界面上没有任何反应，输入框下方一直停在停止按钮。
 * 根因：`_submit()` 是乐观把 `streaming` 置 true 的，命令要是没送到后端
 *      （Qt 桥吞掉超大 JSON / 断线）就**永远**停在停止按钮，也不报错 ✗
 *
 * 现在：
 * 1. 发送看门狗：20 秒没等到后端 `start` → 解除「交互中」+ 报错「发送失败：…」；
 * 2. 大图（> 700KB）附件前先缩到最长边 1600 的 JPEG（几 MB → 几百 KB）✓
 */
import { afterEach, describe, expect, it, vi } from 'vitest';
import { StubElement, installDom } from './dom';

let PiChat: any;
let MOD: any;

async function load(): Promise<void> {
    if (MOD) return;
    MOD = await import('../src/desk/pi-chat');
    PiChat = MOD.PiChat;
}

function makeChat(): any {
    installDom();
    const chat: any = Object.create(PiChat.prototype);
    chat.log = new StubElement('div');
    chat.jump = new StubElement('div');
    chat.status = new StubElement('div');
    chat.meter = new StubElement('div');
    chat.input = new StubElement('input');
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
    chat.historyAt = -1;
    chat.historyLimit = 100;
    chat.usage = {};
    chat.notices = [];
    chat.commands = [];
    chat.options = {
        onCommand: (cmd: string, payload: unknown) => {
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

function notes(chat: any): StubElement[] {
    return chat.log.querySelectorAll('.desk-pi-note');
}

afterEach(() => {
    vi.useRealTimers();
});

describe('发送看门狗：后端没回执不能一直卡在停止按钮', () => {
    it('`_submit` 会给 `pi_send` 命令挂 20 秒看门狗 ✓', async () => {
        await load();
        vi.useFakeTimers();
        const chat = makeChat();
        chat.input.value = '你好';
        chat._submit('send');
        expect(chat.commands[0][0]).toBe('pi_send');
        expect(chat.streaming).toBe(true);
        expect(chat.sendWatchdog).toBeDefined();
    });

    it('20 秒没等到 start → 解除等待 + 报错「发送失败」✓', async () => {
        await load();
        vi.useFakeTimers();
        const chat = makeChat();
        chat.input.value = '你好';
        chat._submit('send');
        vi.advanceTimersByTime(MOD.SEND_ACK_TIMEOUT + 10);
        expect(chat.streaming).toBe(false);
        const rows = notes(chat);
        expect(rows).toHaveLength(1);
        expect(rows[0].textContent).toContain('发送失败');
        expect(rows[0].className).toContain('error');
        expect(chat.status.textContent).toContain('发送失败');
    });

    it('后端回了 start → 撤掉看门狗，不再报错 ✓', async () => {
        await load();
        vi.useFakeTimers();
        const chat = makeChat();
        chat.input.value = '你好';
        chat._submit('send');
        chat.event({ id: 's1', event: 'start', model: 'test-model' });
        vi.advanceTimersByTime(MOD.SEND_ACK_TIMEOUT + 10);
        expect(chat.streaming).toBe(true);
        expect(notes(chat)).toHaveLength(0);
    });

    it('done / error 也撤看门狗 ✓', async () => {
        await load();
        vi.useFakeTimers();
        const chat = makeChat();
        chat.input.value = '你好';
        chat._submit('send');
        chat.event({ id: 's1', event: 'done', cancelled: false });
        vi.advanceTimersByTime(MOD.SEND_ACK_TIMEOUT + 10);
        expect(notes(chat).filter((row) =>
            row.textContent.includes('发送失败'))).toHaveLength(0);
    });

    it('排队发送（queue）→ 后端回 queued 也算收到，不误报失败 ✓', async () => {
        await load();
        vi.useFakeTimers();
        const chat = makeChat();
        chat.input.value = '排队这句';
        chat._submit('queue');
        chat.event({ id: 's1', event: 'queued',
            text: '正在执行：已排队，本轮结束后自动发送 ✓' });
        vi.advanceTimersByTime(MOD.SEND_ACK_TIMEOUT + 10);
        expect(notes(chat).filter((row) =>
            row.textContent.includes('发送失败'))).toHaveLength(0);
    });

    it('追加发送（append）→ 后端回 appended 也算收到 ✓', async () => {
        await load();
        vi.useFakeTimers();
        const chat = makeChat();
        chat.input.value = '追加这句';
        chat._submit('append');
        chat.event({ id: 's1', event: 'appended',
            text: '已追加：本轮的下一步就会看到这句 ✓' });
        vi.advanceTimersByTime(MOD.SEND_ACK_TIMEOUT + 10);
        expect(notes(chat).filter((row) =>
            row.textContent.includes('发送失败'))).toHaveLength(0);
    });

    it('看门狗报过之后 `start` 迟到 → 失败提示自动收回（用户 2026-12-23 误报）✓',
        async () => {
            await load();
            vi.useFakeTimers();
            const chat = makeChat();
            chat.input.value = '看看这张图';
            chat._submit('send');
            vi.advanceTimersByTime(MOD.SEND_ACK_TIMEOUT + 10);
            expect(notes(chat).some((row) =>
                row.textContent.includes('发送失败'))).toBe(true);
            // 后端只是慢了（desk 主线程忙）→ `start` 迟到了 ✓
            chat.event({ id: 's1', event: 'start', model: 'test-model' });
            expect(notes(chat).some((row) =>
                row.textContent.includes('发送失败'))).toBe(false);
            expect(chat.streaming).toBe(true);
            expect(chat.sendTimedOut).toBe(false);
        });

    it('大图附件：没有 canvas / Image 的环境 → 原图照发（不丢图）✓', async () => {
        await load();
        const chat = makeChat();
        const calls: Array<{ value: string; size: number }> = [];
        const file = { size: 2 * 1024 * 1024, name: 'shot.png',
            type: 'image/png' } as unknown as File;
        chat.shrinkImage(file, 'data:image/png;base64,AAAA', (value, size) => {
            calls.push({ value, size });
        });
        expect(calls).toHaveLength(1);
        expect(calls[0].value).toBe('data:image/png;base64,AAAA');
        expect(calls[0].size).toBe(file.size);
    });

    it('大图逐级压缩：第一档仍 >2MB 时继续降尺寸直到达标 ✓', async () => {
        await load();
        const chat = makeChat();
        const originalImage = (globalThis as any).Image;
        const doc = (globalThis as any).document;
        const originalCreate = doc.createElement;
        let attempts = 0;
        (globalThis as any).Image = class {
            width = 4000;
            height = 3000;
            onload: (() => void) | null = null;
            onerror: (() => void) | null = null;
            set src(_value: string) { this.onload?.(); }
        };
        doc.createElement = (tag: string) => {
            if (tag !== 'canvas') return originalCreate(tag);
            attempts += 1;
            const current = attempts;
            return {
                width: 0, height: 0,
                getContext: () => ({
                    fillStyle: '', fillRect() {}, drawImage() {},
                }),
                toDataURL: () => 'data:image/jpeg;base64,'
                    + 'A'.repeat(current === 1 ? 4_000_000 : 1200),
            };
        };
        try {
            const calls: Array<{ value: string; size: number }> = [];
            const file = {
                size: 5 * 1024 * 1024, name: 'big.png', type: 'image/png',
            } as unknown as File;
            const dataUrl = 'data:image/png;base64,' + 'B'.repeat(5000);
            chat.shrinkImage(file, dataUrl,
                (value: string, size: number) => {
                    calls.push({ value, size });
                });
            expect(attempts).toBe(2);
            expect(calls).toHaveLength(1);
            expect(calls[0].value.startsWith('data:image/jpeg')).toBe(true);
            expect(calls[0].size).toBeLessThan(MOD.SHRINK_IMAGE_TARGET);
        } finally {
            doc.createElement = originalCreate;
            if (originalImage === undefined) delete (globalThis as any).Image;
            else (globalThis as any).Image = originalImage;
        }
    });

    it('小图（< 700KB）不压缩，直接同步回调 ✓', async () => {
        await load();
        const chat = makeChat();
        const calls: Array<number> = [];
        const file = { size: 120 * 1024, name: 'a.png',
            type: 'image/png' } as unknown as File;
        chat.shrinkImage(file, 'data:image/png;base64,BBBB',
            (_value, size) => {
                calls.push(size);
            });
        expect(calls).toEqual([120 * 1024]);
        expect(MOD.SHRINK_IMAGE_OVER).toBe(1024 * 1024);
        expect(MOD.SHRINK_IMAGE_SIDE).toBe(1600);
        expect(MOD.SEND_ACK_TIMEOUT).toBe(30000);
    });
});
