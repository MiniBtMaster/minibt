import { beforeAll, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

let PiChat: any;

beforeAll(async () => {
    installDom();
    ({ PiChat } = await import('../src/desk/pi-chat'));
});

describe('PI 界面消息裁剪：只删旧 DOM 行，不整页 render', () => {
    it('_pruneMessages 裁掉最旧消息并移除对应 DOM 节点', () => {
        const chat: any = Object.create(PiChat.prototype);
        const log = new StubElement('div');
        const messages = [0, 1, 2, 3].map((index) => ({
            role: index % 2 ? 'user' : 'assistant',
            content: `m${index}`,
        }));
        const rows = messages.map((message) => {
            const row = new StubElement('div');
            row.textContent = message.content;
            log.appendChild(row);
            return row;
        });
        chat.messages = messages;
        chat.rowNodes = new WeakMap();
        chat.navButtonOf = new WeakMap();
        chat.navKeyOf = new WeakMap();
        chat.navRows = [];
        chat.navMeta = [];
        messages.forEach((message, index) => {
            chat.rowNodes.set(message, rows[index]);
        });

        const expected = [messages[2], messages[3]];
        const dropped = chat._pruneMessages(2);
        expect(dropped).toBe(2);
        expect(chat.messages).toEqual(expected);
        expect(rows[0].parentNode).toBeNull();
        expect(rows[1].parentNode).toBeNull();
        expect(rows[2].parentNode).toBe(log);
        expect(rows[3].parentNode).toBe(log);
        expect(log.children).toHaveLength(2);
    });

    it('裁剪路径不再调用整页 render()（长任务 6GB 泄漏根因）', () => {
        const chat: any = Object.create(PiChat.prototype);
        let renders = 0;
        chat.render = () => { renders += 1; };
        chat.messages = [
            { role: 'user', content: 'a' },
            { role: 'assistant', content: 'b' },
            { role: 'user', content: 'c' },
        ];
        chat.rowNodes = new WeakMap();
        chat.navButtonOf = new WeakMap();
        chat.navKeyOf = new WeakMap();
        chat.navRows = [];
        chat.navMeta = [];
        chat._pruneMessages(1);
        expect(chat.messages).toHaveLength(1);
        expect(chat.messages[0].content).toBe('c');
        expect(renders).toBe(0);
    });

    it('连续超过界面消息上限：增量裁剪，不调用 render() 重建整页', () => {
        const chat: any = Object.create(PiChat.prototype);
        let renders = 0;
        chat.render = () => { renders += 1; };
        chat.messages = [];
        chat.maxUiMessages = 3;
        chat.pruneUiMessages = 2;
        chat.streaming = true;
        chat.follow = true;
        chat.live = null;
        chat.rowNodes = new WeakMap();
        chat.navButtonOf = new WeakMap();
        chat.navKeyOf = new WeakMap();
        chat.navRows = [];
        chat.navMeta = [];
        chat.log = new StubElement('div');
        Object.defineProperty(chat.log, 'firstChild', {
            get(this: any) { return this.children[0] || null; },
        });
        (chat.log as any).insertBefore = function (child: any, ref: any) {
            child.remove();
            const at = ref ? this.children.indexOf(ref) : this.children.length;
            this.children.splice(at < 0 ? this.children.length : at, 0, child);
            child.parentNode = this;
        };
        chat.jump = new StubElement('button');
        chat._removeStreamingArtifacts = () => undefined;
        chat.scheduleNav = () => undefined;
        chat.syncActiveNode = () => undefined;
        chat.userRow = (message: any) => {
            const row = new StubElement('div');
            row.textContent = message.content;
            return row;
        };
        chat.assistantRow = chat.userRow;
        for (let i = 0; i < 12; i += 1) {
            chat._pushMessageRow({ role: i % 2 ? 'assistant' : 'user',
                                   content: `m${i}` });
        }
        expect(renders).toBe(0);
        expect(chat.messages.length).toBeLessThanOrEqual(3);
        expect(chat.messages[chat.messages.length - 1].content).toBe('m11');
        expect(chat.log.children.length).toBe(chat.messages.length);
    });
});

describe('PI 日志自定义滚动条（overflow:hidden 防 QtWebEngine 泄漏）', () => {
    it('column-reverse：底部时滑块在最下面，上翻时往上走', () => {
        const chat: any = Object.create(PiChat.prototype);
        chat.scrollbar = new StubElement('div');
        chat.scrollThumb = new StubElement('i');
        Object.defineProperty(chat.scrollbar, 'clientHeight', { value: 100 });
        chat.log = new StubElement('div');
        Object.defineProperty(chat.log, 'scrollHeight', { value: 1000, writable: true });
        Object.defineProperty(chat.log, 'clientHeight', { value: 200 });
        chat.log.scrollTop = 0;
        chat._updateScrollbar();
        expect(chat.scrollbar.classList.contains('on')).toBe(true);
        expect(chat.scrollThumb.style.height).toBe('20px');
        expect(chat.scrollThumb.style.transform).toBe('translateY(80px)');
        chat.log.scrollTop = -800;
        chat._updateScrollbar();
        expect(chat.scrollThumb.style.transform).toBe('translateY(0px)');
        chat.log.scrollHeight = 200;
        chat._updateScrollbar();
        expect(chat.scrollbar.classList.contains('on')).toBe(false);
    });
});
