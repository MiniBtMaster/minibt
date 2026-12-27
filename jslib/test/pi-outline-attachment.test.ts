import { beforeAll, describe, expect, it } from 'vitest';

let PiChat: any;
let MOD: any;

beforeAll(async () => {
    MOD = await import('../src/desk/pi-chat');
    PiChat = MOD.PiChat;
});

describe('PI 大纲节点与拖入附件', () => {
    it('outlineSnapshot 与右侧圆点导航同源并带选中态', () => {
        const chat: any = Object.create(PiChat.prototype);
        chat.navMeta = [
            { role: 'user', label: '问题 1', preview: '问：问题 1' },
            { role: 'assistant', label: '回答 1', preview: '问：问题 1 答：回答 1' },
        ];
        chat.activeNavIndex = 1;
        expect(chat.outlineSnapshot()).toEqual({
            items: [
                { role: 'user', label: '问题 1', preview: '问：问题 1',
                  active: false },
                { role: 'assistant', label: '回答 1',
                  preview: '问：问题 1 答：回答 1', active: true },
            ],
            active: 1,
        });
    });

    it('addAttachment 等同附件按钮：图片补 dataURL、超上限提示', () => {
        const toasts: string[] = [];
        const chat: any = Object.create(PiChat.prototype);
        chat.attachments = [];
        chat.options = { onToast: (_level: string, text: string) =>
            toasts.push(text) };
        chat.renderAttachBar = () => undefined;
        chat.status = { textContent: '' };
        chat.scheduleDraft = () => undefined;
        expect(chat.addAttachment({
            name: 'chart.png', mime: 'image/png', kind: 'image', data: 'AAA',
        })).toBe(true);
        expect(chat.attachments[0].data).toBe('data:image/png;base64,AAA');
        expect(chat.status.textContent).toContain('chart.png');
        for (let i = 0; i < MOD.MAX_ATTACHMENTS - 1; i += 1) {
            expect(chat.addAttachment({
                name: `a${i}.txt`, mime: 'text/plain', kind: 'text',
                text: 'hi',
            })).toBe(true);
        }
        expect(chat.attachments).toHaveLength(MOD.MAX_ATTACHMENTS);
        expect(chat.addAttachment({
            name: 'x.txt', mime: 'text/plain', kind: 'text', text: 'x',
        })).toBe(false);
        expect(toasts.some((text) => text.includes('最多'))).toBe(true);
    });
});
