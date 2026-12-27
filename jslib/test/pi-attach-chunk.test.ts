/**
 * 大图片**分片上传**（用户 2026-12-23：大的图片还是发送失败）
 *
 * 截图 1~4MB → base64 5MB+ 一次塞进 `pi_send` 过不了 Qt 桥（后端历史上最大
 * 附件只有 17.9KB）→ 前端切成 ≤ 18 万字符的小块逐条发，后端回 `upload_id`，
 * `pi_send` 只带 upload_id ✓
 */
import { describe, expect, it } from 'vitest';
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
    chat._syncTimer = () => undefined;
    chat._syncToolTimer = () => undefined;
    chat._finishLiveRow = () => undefined;
    chat._removeStreamingArtifacts = () => undefined;
    return chat;
}

function bigDataUrl(chars: number): string {
    return 'data:image/png;base64,' + 'A'.repeat(Math.max(0, chars - 22));
}

describe('大图片分片上传', () => {
    it('`uploadAttachment` 把 dataURL 切成 ≤ ATTACH_CHUNK 的小块 ✓', async () => {
        await load();
        const chat = makeChat();
        const data = bigDataUrl(MOD.ATTACH_CHUNK * 2 + 10);
        const item: any = { name: 'shot.png', mime: 'image/png',
            kind: 'image', data };
        chat.attachments.push(item);
        chat.uploadAttachment(item);
        const chunks = chat.commands.filter(([cmd]: any[]) =>
            cmd === 'pi_attach_chunk');
        expect(chunks).toHaveLength(3);
        for (const [, payload] of chunks) {
            expect(payload.total).toBe(3);
            expect(payload.token).toBe(item.uploadToken);
            expect(String(payload.data).length).toBeLessThanOrEqual(
                MOD.ATTACH_CHUNK);
            expect(payload.name).toBe('shot.png');
            expect(payload.kind).toBe('image');
        }
        expect(chunks.map(([, p]: any[]) => p.index)).toEqual([0, 1, 2]);
        // 拼回来和原图一致 ✓
        const joined = chunks.map(([, p]: any[]) => p.data).join('');
        expect(joined).toBe(data);
        expect(chat.status.textContent).toContain('正在上传图片');
    });

    it('后端回 `pi_attach_uploaded` → 附件挂上 uploadId ✓', async () => {
        await load();
        const chat = makeChat();
        const item: any = { name: 'shot.png', mime: 'image/png',
            kind: 'image', data: bigDataUrl(10), uploadToken: 'tk1' };
        chat.attachments.push(item);
        chat.onAttachUploaded({ id: 's1', token: 'tk1', ok: true,
            upload_id: 'up9' });
        expect(item.uploadId).toBe('up9');
        expect(item.uploadToken).toBe('');
        expect(chat.status.textContent).toContain('图片已上传');
    });

    it('上传失败 → 状态栏给原因，不挂 uploadId ✓', async () => {
        await load();
        const chat = makeChat();
        const item: any = { name: 'a.png', mime: 'image/png',
            kind: 'image', data: bigDataUrl(10), uploadToken: 'tk2' };
        chat.attachments.push(item);
        chat.onAttachUploaded({ id: 's1', token: 'tk2', ok: false,
            error: '图片超过限制' });
        expect(item.uploadId).toBeUndefined();
        expect(chat.status.textContent).toContain('图片超过限制');
    });

    it('`_submit`：有 uploadId 的附件**只带 upload_id 不带 base64** ✓', async () => {
        await load();
        const chat = makeChat();
        chat.attachments.push({
            name: 'shot.png', mime: 'image/png', kind: 'image',
            data: bigDataUrl(5000), uploadId: 'up9', size: 4096 });
        chat.input.value = '看看这张图';
        chat._submit('send');
        const sends = chat.commands.filter(([cmd]: any[]) =>
            cmd === 'pi_send');
        expect(sends).toHaveLength(1);
        const payload = sends[0][1];
        const row = payload.attachments[0];
        expect(row.upload_id).toBe('up9');
        expect(row.data).toBeUndefined();
        expect(JSON.stringify(payload).length).toBeLessThan(600);
    });

    it('`_submit`：小图（没有 uploadId）照旧直接带 base64 ✓', async () => {
        await load();
        const chat = makeChat();
        chat.attachments.push({
            name: 'a.png', mime: 'image/png', kind: 'image',
            data: bigDataUrl(200), size: 128 });
        chat.input.value = '小图';
        chat._submit('send');
        const payload = chat.commands
            .filter(([cmd]: any[]) => cmd === 'pi_send')[0][1];
        expect(payload.attachments[0].data).toBeTruthy();
        expect(payload.attachments[0].upload_id).toBeUndefined();
    });

    it('超大图才分片：常规图内联；分块 3.2 万字符 ✓', async () => {
        await load();
        expect(MOD.ATTACH_CHUNK).toBe(32000);
        expect(MOD.INLINE_IMAGE_MAX).toBe(1500000);
    });

    it('常规截图（65 万字符）直接内联，不卡在分片上传 ✓', async () => {
        await load();
        const chat = makeChat();
        const original = (globalThis as any).FileReader;
        const dataUrl = bigDataUrl(650508);
        (globalThis as any).FileReader = class {
            result = dataUrl;
            onload: (() => void) | null = null;
            onerror: (() => void) | null = null;
            readAsDataURL(): void { this.onload?.(); }
            readAsText(): void { this.onload?.(); }
        };
        try {
            chat.addFiles([{ name: 'image.png', type: 'image/png',
                size: 480000 } as unknown as File]);
            expect(chat.attachments).toHaveLength(1);
            expect(chat.attachments[0].data).toBe(dataUrl);
            expect(chat.attachments[0].uploadToken).toBeUndefined();
            expect(chat.commands.filter(([cmd]: any[]) =>
                cmd === 'pi_attach_chunk')).toHaveLength(0);
        } finally {
            if (original === undefined) delete (globalThis as any).FileReader;
            else (globalThis as any).FileReader = original;
        }
    });

    it('小图上传确认没回来 → 发送时退回内联，不卡死 ✓', async () => {
        await load();
        const chat = makeChat();
        chat.attachments.push({
            name: 'image.png', mime: 'image/png', kind: 'image',
            data: bigDataUrl(650508), uploadToken: 'tk-pending', size: 480000,
        });
        chat.input.value = '看图';
        chat._submit('send');
        const sends = chat.commands.filter(([cmd]: any[]) =>
            cmd === 'pi_send');
        expect(sends).toHaveLength(1);
        expect(sends[0][1].attachments[0].data).toBeTruthy();
        expect(sends[0][1].attachments[0].upload_id).toBeUndefined();
    });

    it('超过内联上限的图才等待分片上传 ✓', async () => {
        await load();
        const chat = makeChat();
        chat.attachments.push({
            name: 'huge.png', mime: 'image/png', kind: 'image',
            data: bigDataUrl(MOD.INLINE_IMAGE_MAX + 100),
            uploadToken: 'tk-huge', size: 900000,
        });
        chat.input.value = '看图';
        chat._submit('send');
        expect(chat.commands.filter(([cmd]: any[]) => cmd === 'pi_send'))
            .toHaveLength(0);
        expect(chat.status.textContent).toContain('超大图还在上传');
    });

    it('图片原图上限放宽到 30MB，附件数 12 个 ✓', async () => {
        await load();
        expect(MOD.MAX_IMAGE_PICK_BYTES).toBe(30 * 1024 * 1024);
        expect(MOD.MAX_ATTACHMENTS).toBe(12);
        const chat = makeChat();
        const toasts: string[] = [];
        chat.options.onToast = (_level: string, text: string) => {
            toasts.push(String(text || ''));
        };
        const original = (globalThis as any).FileReader;
        (globalThis as any).FileReader = class {
            result = 'data:image/png;base64,AAAA';
            onload: (() => void) | null = null;
            onerror: (() => void) | null = null;
            readAsDataURL(): void {
                this.result = 'data:image/png;base64,AAAA';
                this.onload?.();
            }
            readAsText(): void {
                this.result = 'hello';
                this.onload?.();
            }
        };
        try {
            const big = {
                name: 'phone-photo.jpg', type: 'image/jpeg',
                size: 8 * 1024 * 1024,
            } as unknown as File;
            chat.addFiles([big]);
            expect(chat.attachments).toHaveLength(1);
            expect(chat.attachments[0].name).toBe('phone-photo.jpg');
            expect(toasts).toEqual([]);

            const huge = {
                name: 'too-big.png', type: 'image/png',
                size: 31 * 1024 * 1024,
            } as unknown as File;
            chat.addFiles([huge]);
            expect(chat.attachments).toHaveLength(1);
            expect(toasts.some((text) => text.includes('超过 30MB'))).toBe(true);
        } finally {
            if (original === undefined) delete (globalThis as any).FileReader;
            else (globalThis as any).FileReader = original;
        }
    });

    it('关闭图片压缩 → 超大图也直接内联发送（不走分片）✓', async () => {
        await load();
        const chat = makeChat();
        chat.imageCompress = false;
        const original = (globalThis as any).FileReader;
        const dataUrl = bigDataUrl(MOD.INLINE_IMAGE_MAX + 1000);
        (globalThis as any).FileReader = class {
            result = dataUrl;
            onload: (() => void) | null = null;
            onerror: (() => void) | null = null;
            readAsDataURL(): void { this.onload?.(); }
            readAsText(): void { this.onload?.(); }
        };
        try {
            chat.addFiles([{ name: 'huge.png', type: 'image/png',
                size: 2 * 1024 * 1024 } as unknown as File]);
            expect(chat.attachments).toHaveLength(1);
            expect(chat.attachments[0].data).toBe(dataUrl);
            expect(chat.commands.filter(([cmd]: any[]) =>
                cmd === 'pi_attach_chunk')).toHaveLength(0);
            chat.input.value = '看图';
            chat._submit('send');
            const sends = chat.commands.filter(([cmd]: any[]) =>
                cmd === 'pi_send');
            expect(sends).toHaveLength(1);
            expect(sends[0][1].attachments[0].data).toBeTruthy();
            expect(sends[0][1].attachments[0].upload_id).toBeUndefined();
        } finally {
            if (original === undefined) delete (globalThis as any).FileReader;
            else (globalThis as any).FileReader = original;
        }
    });

    it('上传失败的附件不能发送（避免退回整段 base64）✓', async () => {
        await load();
        const chat = makeChat();
        chat.attachments.push({
            name: 'a.png', mime: 'image/png', kind: 'image',
            data: bigDataUrl(5000), uploadError: '图片超过限制',
        });
        chat.input.value = '看看';
        chat._submit('send');
        expect(chat.commands.filter(([cmd]: any[]) => cmd === 'pi_send'))
            .toHaveLength(0);
        expect(chat.status.textContent).toContain('图片上传失败');
    });
});
