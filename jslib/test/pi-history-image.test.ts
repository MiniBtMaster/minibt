/**
 * 重启后历史会话里的图片要能预览 ✓
 *
 * 用户 2026-12-18：重启 desk 后点开会话，历史消息里的 `image.png` 预览是坏的
 * （「图片数据丢失 / 文件不存在」）。
 *
 * 根因：后端 `sanitize_attachments()` 把 dataURL 拆成 **mime + 裸 base64** 存进
 * 会话文件；实时那条没问题（前端用的是自己手里的 dataURL），但重新从
 * `pi_history` 回填时 `img.src = item.data` 只是一段裸 base64 → 不是合法 URL ✗。
 *
 * 另外：界面只渲染最近 `maxUiMessages` 条消息，被裁掉的消息等于从会话里删了 →
 * 它们的图片缓存也必须清掉，否则缓存只增不减（用户要求 ✓）。
 */
import { beforeAll, describe, expect, it } from 'vitest';
import {
    attachmentKey, attachmentSrc, isImageAttachment,
} from '../src/desk/pi-attach';
import { imageEntriesOf } from '../src/desk/pi-image-viewer';

let PiChat: any;

beforeAll(async () => {
    ({ PiChat } = await import('../src/desk/pi-chat'));
});

/** 后端存进会话的附件结构（data 是**裸 base64** ✓） */
const bare = (name: string, base64: string) => ({
    name, mime: 'image/png', kind: 'image', size: base64.length * 2,
    data: base64,
});

describe('attachmentSrc：裸 base64 → dataURL ✓', () => {
    it('裸 base64 补 `data:<mime>;base64,` 前缀 ✓', () => {
        expect(attachmentSrc(bare('image.png', 'iVBORw0KGgo')))
            .toBe('data:image/png;base64,iVBORw0KGgo');
    });

    it('没 mime → 默认 image/png ✓', () => {
        expect(attachmentSrc({ kind: 'image', data: 'AAAA' }))
            .toBe('data:image/png;base64,AAAA');
    });

    it('已经是 dataURL → 原样返回（不重复加前缀）✓', () => {
        const url = 'data:image/jpeg;base64,AAAA';
        expect(attachmentSrc({ mime: 'image/png', data: url })).toBe(url);
    });

    it('没有 data → 空串 ✓', () => {
        expect(attachmentSrc(null)).toBe('');
        expect(attachmentSrc({ kind: 'image' })).toBe('');
        expect(attachmentSrc({ data: '' })).toBe('');
    });

    it('attachmentKey：同名不同图 → 不同 key ✓', () => {
        const a = attachmentKey(bare('image.png', 'AAAA1111'));
        const b = attachmentKey(bare('image.png', 'BBBB2222'));
        expect(a).not.toBe(b);
        // 同一个附件两次 → 同一个 key（缓存能命中 ✓）
        expect(attachmentKey(bare('image.png', 'AAAA1111'))).toBe(a);
    });

    it('isImageAttachment：只认真图片 ✓', () => {
        expect(isImageAttachment(bare('a.png', 'AAA'))).toBe(true);
        expect(isImageAttachment({ kind: 'text', text: 'hi' })).toBe(false);
        expect(isImageAttachment({ kind: 'image' })).toBe(false);
    });
});

describe('图片浏览器 / 消息列表用到的 src 也是 dataURL ✓', () => {
    it('imageEntriesOf：历史裸 base64 → 可直接喂 img.src ✓', () => {
        const rows = imageEntriesOf([bare('image.png', 'iVBORw0KGgo')]);
        expect(rows).toHaveLength(1);
        expect(rows[0].src.startsWith('data:image/png;base64,')).toBe(true);
        expect(rows[0].src).toBe('data:image/png;base64,iVBORw0KGgo');
        expect(rows[0].name).toBe('image.png');
    });

    it('文本附件不算图片 ✓', () => {
        expect(imageEntriesOf([
            { name: 'a.py', kind: 'text', text: 'x' },
            bare('b.png', 'AAAA'),
        ]).map((row) => row.name)).toEqual(['b.png']);
    });
});

describe('图片缓存：消息裁剪时一起清（只增不减 ✗）', () => {
    const message = (index: number) => ({
        role: 'user',
        content: `问题 ${index}`,
        attachments: [bare(`image.png`, `AAAA${index}BBBB`)],
    });

    /** 最小 PiChat 壳（只给图片缓存要用的那几个字段） */
    function makeChat(messages: any[]): any {
        const chat: any = Object.create(PiChat.prototype);
        chat.messages = messages;
        chat.attachments = [];
        chat.rowNodes = new WeakMap();
        chat.navRows = [];
        chat.navMeta = [];
        chat.navKeyOf = new WeakMap();
        chat.navButtonOf = new WeakMap();
        chat.maxUiMessages = 600;
        chat.pruneUiMessages = 590;
        chat.streaming = false;
        chat.scheduleNav = () => undefined;
        // 字段是类字段（Object.create 不跑）→ 手动给 ✓
        Object.defineProperty(chat, 'imageCache', {
            value: new Map<string, string>(), writable: true,
        });
        return chat;
    }

    it('attachmentImage 返回 dataURL 并进缓存 ✓', () => {
        const chat = makeChat([message(1)]);
        expect(chat.imageCacheSize).toBe(0);
        const src = chat.attachmentImage(chat.messages[0].attachments[0]);
        expect(src).toBe('data:image/png;base64,AAAA1BBBB');
        expect(chat.imageCacheSize).toBe(1);
        // 再取一次走缓存（同一个字符串 ✓）
        expect(chat.attachmentImage(chat.messages[0].attachments[0])).toBe(src);
        expect(chat.imageCacheSize).toBe(1);
    });

    it('消息被裁剪掉 → 它的图片缓存也清掉 ✓', () => {
        const chat = makeChat([message(1), message(2), message(3)]);
        for (const row of chat.messages) {
            chat.attachmentImage(row.attachments[0]);
        }
        expect(chat.imageCacheSize).toBe(3);
        // 只留最后 1 条（等价于超过 maxUiMessages 时的裁剪 ✓）
        chat._pruneMessages(1);
        expect(chat.messages).toHaveLength(1);
        expect(chat.imageCacheSize).toBe(1);
        const left = [...(chat.imageCache as Map<string, string>).values()];
        expect(left[0]).toBe('data:image/png;base64,AAAA3BBBB');
    });

    it('输入框里还没发的图不算「已删除」（保留缓存 ✓）', () => {
        const chat = makeChat([message(1)]);
        chat.attachmentImage(chat.messages[0].attachments[0]);
        chat.attachments = [bare('draft.png', 'DDDD')];
        chat.attachmentImage(chat.attachments[0]);
        expect(chat.imageCacheSize).toBe(2);
        chat.pruneImageCache();
        expect(chat.imageCacheSize).toBe(2);     // 两个都还在 ✓
        chat.attachments = [];
        chat.pruneImageCache();
        expect(chat.imageCacheSize).toBe(1);     // 草稿清掉 → 只剩消息里的 ✓
    });

    it('pruneImageCache 不动当前消息引用的图 ✓', () => {
        const chat = makeChat([message(1), message(2)]);
        for (const row of chat.messages) {
            chat.attachmentImage(row.attachments[0]);
        }
        chat.pruneImageCache();
        expect(chat.imageCacheSize).toBe(2);
    });
});
