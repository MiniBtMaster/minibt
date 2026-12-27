/**
 * PI 输入框 ↑↓：光标在第一 / 最后一行才翻历史 ✓（用户 2026-12-26）
 *
 * 方案 A（按逻辑行判断）+ 存草稿 + `Alt+↑↓` 随时翻：
 *   * 多行编辑时 ↑↓ 要能正常移光标（以前一律被历史吃掉，还把正在写的内容覆盖 ✗）
 *   * 进历史前把草稿存起来，↓ 回到最后要**还原草稿**（以前清成空串 ✗）
 *   * `Alt+↑ / Alt+↓` 不看光标位置，随时翻历史 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const SOURCE = readFileSync('src/desk/pi-chat.ts', 'utf8')
    .replace(/\r\n/g, '\n');

let PiChat: any;

function makeChat(history: string[] = ['第一条', '第二条']): any {
    installDom();
    const chat: any = Object.create(PiChat.prototype);
    chat.input = new StubElement('textarea');
    chat.input.value = '';
    chat.input.selectionStart = 0;
    chat.input.selectionEnd = 0;
    chat.history = history;
    chat.historyAt = -1;
    chat.historyDraft = '';
    return chat;
}

function key(chat: any, step: -1 | 1, options: { alt?: boolean } = {}) {
    let prevented = false;
    const event: any = {
        altKey: options.alt === true,
        preventDefault: () => { prevented = true; },
    };
    const handled = chat._historyStep(event, step);
    return { handled, prevented };
}

describe('↑↓ 翻历史：只在光标没有可去的行时', () => {
    it('单行空输入 + ↑ → 取到上一条历史（原行为不变）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        const out = key(chat, -1);
        expect(out.handled).toBe(true);
        expect(chat.historyAt).toBe(0);
        expect(chat.input.value).toBe('第二条');
    });

    it('★ 多行文本、光标在第二行 → ↑ **不拦**（让光标上移）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.input.value = 'abc\ndef';
        chat.input.selectionStart = 5;          // 第二行里
        chat.input.selectionEnd = 5;
        const out = key(chat, -1);
        expect(out.handled).toBe(false);
        expect(out.prevented).toBe(false);
        expect(chat.input.value).toBe('abc\ndef');   // 内容没被动 ✓
        expect(chat.historyAt).toBe(-1);
    });

    it('★ 多行文本、光标在第一行 → ↑ 才翻历史 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.input.value = 'abc\ndef';
        chat.input.selectionStart = 2;
        chat.input.selectionEnd = 2;
        const out = key(chat, -1);
        expect(out.handled).toBe(true);
        expect(chat.input.value).toBe('第二条');
    });

    it('★ 浏览历史时按 ↓ 回到最后 → **还原草稿**（不是空串）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.input.value = '我正在写的草稿';
        chat.input.selectionStart = chat.input.value.length;
        chat.input.selectionEnd = chat.input.selectionStart;
        key(chat, -1);                          // ↑ 进历史（先存草稿）
        expect(chat.input.value).toBe('第二条');
        expect(chat.historyDraft).toBe('我正在写的草稿');
        key(chat, 1);                           // ↓ 回到 -1
        expect(chat.historyAt).toBe(-1);
        expect(chat.input.value).toBe('我正在写的草稿');
    });

    it('★ 浏览历史中改过内容 → 退出历史浏览，按 ↓ 不再覆盖 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        key(chat, -1);
        expect(chat.input.value).toBe('第二条');
        chat.input.value = '第二条 + 我改的';   // 用户改了
        chat.input.selectionStart = chat.input.value.length;
        chat.input.selectionEnd = chat.input.selectionStart;
        const out = key(chat, 1);
        expect(out.handled).toBe(false);
        expect(chat.input.value).toBe('第二条 + 我改的');   // 没被覆盖 ✓
        expect(chat.historyAt).toBe(-1);
        expect(chat.historyDraft).toBe('第二条 + 我改的');
    });

    it('★ `Alt+↑` 不管光标在哪都翻历史 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.input.value = 'abc\ndef';
        chat.input.selectionStart = 5;          // 第二行
        chat.input.selectionEnd = 5;
        const out = key(chat, -1, { alt: true });
        expect(out.handled).toBe(true);
        expect(chat.input.value).toBe('第二条');
    });

    it('有选区时 ↑ 不拦（先让 ↑↓ 折叠选区）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.input.value = 'abc\ndef';
        chat.input.selectionStart = 1;
        chat.input.selectionEnd = 5;
        const out = key(chat, -1);
        expect(out.handled).toBe(false);
    });

    it('没在翻历史时 ↓ 不拦（让光标下移）✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.input.value = 'abc\ndef';
        chat.input.selectionStart = 0;
        chat.input.selectionEnd = 0;
        expect(key(chat, 1).handled).toBe(false);
    });

    it('没有历史时 ↑↓ 都不拦 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat([]);
        expect(key(chat, -1).handled).toBe(false);
        expect(key(chat, -1, { alt: true }).handled).toBe(false);
    });
});

describe('接线（源码）', () => {
    it('keydown 里 ArrowUp / ArrowDown 走 `_historyStep` ✓', () => {
        expect(SOURCE).toContain('this._historyStep(event, -1);');
        expect(SOURCE).toContain('this._historyStep(event, 1);');
        expect(SOURCE).toContain('private _historyStep(event: KeyboardEvent, step: -1 | 1): boolean {');
        // 旧的「一律 preventDefault」写法没了 ✓
        expect(SOURCE).not.toContain(
            "// ★ 单行时 ↑ 翻上一条（用户 2026-11-08 要求 ✓）");
    });

    it('`/` `@` 面板仍在最前面（↑↓ 先选菜单）✓', () => {
        const at = SOURCE.indexOf("this.input.addEventListener('keydown'");
        const arrow = SOURCE.indexOf('this._historyStep(event, -1)', at);
        const block = SOURCE.slice(at, arrow);
        expect(block).toContain('this.slashAt >= 0');     // `/` 命令面板
        expect(block).toContain('this.filesOpen');        // `@` 文件面板
    });

    it('input 事件里改过内容会复位 `historyAt` ✓', () => {
        const at = SOURCE.indexOf("this.input.addEventListener('input'");
        const block = SOURCE.slice(at, at + 500);
        expect(block).toContain('this.historyAt = -1;');
        expect(block).toContain('this.historyDraft = String(this.input.value');
    });
});
