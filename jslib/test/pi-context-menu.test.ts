/**
 * PI 对话框右键菜单（用户 2026-12-26）
 *
 *   1. 默认三个：**复制 / 剪切 / 粘贴**
 *   2. 只有**选中了文本**，复制 / 剪切才可用
 *   3. **剪贴板里有内容**，粘贴才可用
 *   4. 形式 = 图标 + 文本 + 快捷键
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

const SOURCE = readFileSync('src/desk/pi-chat.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const MENU_SRC = readFileSync('src/desk/menu.ts', 'utf8')
    .replace(/\r\n/g, '\n');
const CSS = readFileSync('src/desk/desk.css', 'utf8').replace(/\r\n/g, '\n');

let PiChat: any;

function makeChat(): any {
    const panel: any = Object.create(PiChat.prototype);
    panel.calls = [];
    panel.options = {
        sessionId: 's1',
        onCommand: (cmd: string, payload?: unknown) =>
            panel.calls.push([cmd, payload]),
    };
    // `_send` 是类字段（实例上才有）→ 夹具要自己给 ✓
    panel._send = (cmd: string, payload?: unknown) =>
        panel.calls.push([cmd, payload]);
    panel.status = new StubElement('div');
    panel.input = new StubElement('textarea');
    panel.input.value = '';
    panel.onInput = () => undefined;
    return panel;
}

/** 菜单里文本为 label 的行 ✓ */
function row(dom: any, label: string): any {
    const menu = dom.body.children[0];
    return menu.children.find(
        (child: any) => child.children[1]?.textContent === label
            || child.children[0]?.textContent === label);
}

const shortcutOf = (rowEl: any): string => {
    const hit = rowEl.children.find(
        (child: any) => String(child.className).includes('desk-menu-shortcut'));
    return hit ? hit.textContent : '';
};

describe('菜单形式：图标 + 文本 + 快捷键', () => {
    it('MenuItem.shortcut 渲染到 <span class="desk-menu-shortcut"> ✓', async () => {
        const dom = installDom();
        const { showMenu } = await import('../src/desk/menu');
        showMenu(10, 10, [
            { label: '复制', icon: '<svg></svg>', shortcut: 'Ctrl+C' },
            { label: '粘贴', shortcut: 'Ctrl+V', disabled: true },
        ] as never);
        const menu = dom.body.children[0];
        const copy = menu.children[0];
        expect(copy.children[0].className).toBe('desk-menu-icon');
        expect(copy.children[1].textContent).toBe('复制');
        expect(shortcutOf(copy)).toBe('Ctrl+C');
        const paste = menu.children[1];
        expect(shortcutOf(paste)).toBe('Ctrl+V');
        expect(paste.classList.contains('disabled')).toBe(true);
    });

    it('CSS：`.desk-menu-shortcut` 靠右、灰色、等宽数字 ✓', () => {
        expect(CSS).toContain('.desk-menu-shortcut {');
        expect(CSS).toContain('margin-left: auto;');
        expect(CSS).toContain('tabular-nums');
        expect(MENU_SRC).toContain('item.shortcut');
    });
});

describe('三个菜单项 + 可用条件', () => {
    it('★ 没选中文本、剪贴板有内容 → 只有「粘贴」可用 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const dom = installDom();
        const panel = makeChat();
        panel.showEditMenu(10, 10, '', panel.input, true);
        const menu = dom.body.children[0];
        expect(menu.children.length).toBe(3);
        expect(menu.children.map((c: any) => c.children[1].textContent))
            .toEqual(['复制', '剪切', '粘贴']);
        expect(row(dom, '复制').classList.contains('disabled')).toBe(true);
        expect(row(dom, '剪切').classList.contains('disabled')).toBe(true);
        expect(row(dom, '粘贴').classList.contains('disabled')).toBe(false);
        expect(shortcutOf(row(dom, '复制'))).toBe('Ctrl+C');
        expect(shortcutOf(row(dom, '剪切'))).toBe('Ctrl+X');
        expect(shortcutOf(row(dom, '粘贴'))).toBe('Ctrl+V');
    });

    it('★ 选中了文本（输入框）→ 复制 / 剪切可用 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const dom = installDom();
        const panel = makeChat();
        panel.showEditMenu(10, 10, 'abc', panel.input, true);
        expect(row(dom, '复制').classList.contains('disabled')).toBe(false);
        expect(row(dom, '剪切').classList.contains('disabled')).toBe(false);
        expect(row(dom, '粘贴').classList.contains('disabled')).toBe(false);
    });

    it('★ 剪贴板是空的 → 「粘贴」不可用 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const dom = installDom();
        const panel = makeChat();
        panel.showEditMenu(10, 10, 'abc', panel.input, false);
        expect(row(dom, '粘贴').classList.contains('disabled')).toBe(true);
        expect(row(dom, '复制').classList.contains('disabled')).toBe(false);
    });

    it('对话区（只读）→ 选中了也只能复制；剪切 / 粘贴置灰 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const dom = installDom();
        const panel = makeChat();
        panel.showEditMenu(10, 10, '模型回答', null, true);
        expect(row(dom, '复制').classList.contains('disabled')).toBe(false);
        expect(row(dom, '剪切').classList.contains('disabled')).toBe(true);
        expect(row(dom, '粘贴').classList.contains('disabled')).toBe(true);
        expect(row(dom, '粘贴').title).toContain('只读');
    });
});

describe('动作：剪贴板探测 / 复制 / 剪切 / 粘贴', () => {
    it('右键先问后端「剪贴板有没有内容」（clipboard_read + token）✓',
        async () => {
            ({ PiChat } = await import('../src/desk/pi-chat'));
            installDom();
            const panel = makeChat();
            const got: boolean[] = [];
            panel.probeClipboard((has: boolean) => got.push(has));
            expect(panel.calls[0][0]).toBe('clipboard_read');
            const token = String(panel.calls[0][1].token);
            expect(token).toContain('clip-');
            // 后端回包 → 放行
            panel.applyClipboardState({ token, ok: true, has_text: true });
            expect(got).toEqual([true]);
            // 过期的 token 不回 ✓
            panel.applyClipboardState({ token: 'old', ok: true, has_text: true });
            expect(got).toEqual([true]);
        });

    it('后端说没内容（has_text:false）→ 菜单里粘贴置灰 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const dom = installDom();
        const panel = makeChat();
        panel.applyClipboardState({ token: 'x', ok: true, has_text: false });
        panel.showEditMenu(10, 10, '', panel.input, false);
        expect(row(dom, '粘贴').classList.contains('disabled')).toBe(true);
    });

    it('剪切 = 复制 + 删掉输入框里那段 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        installDom();
        const panel = makeChat();
        panel.input.value = 'hello world';
        panel.input.selectionStart = 0;
        panel.input.selectionEnd = 5;
        panel.cutSelection(panel.input);
        expect(panel.input.value).toBe(' world');
        expect(panel.calls.some((call: any[]) =>
            call[0] === 'clipboard_set' && call[1].text === 'hello')).toBe(true);
    });

    it('右键不再「直接粘贴」/ 不再直接禁用（改成弹菜单）✓', () => {
        expect(SOURCE).not.toContain(
            "this.log.addEventListener('contextmenu', (event) => {\n"
            + '            event.preventDefault();\n'
            + '            event.stopPropagation();');
        const at = SOURCE.indexOf("this.input.addEventListener('contextmenu'");
        expect(SOURCE.slice(at, at + 400)).toContain(
            'this.openEditMenu(event, this.input);');
        const logAt = SOURCE.indexOf("this.log.addEventListener('contextmenu'");
        expect(SOURCE.slice(logAt, logAt + 300)).toContain(
            'this.openEditMenu(event, null);');
    });

    it('源码：三项都带 icon + shortcut ✓', () => {
        const at = SOURCE.indexOf('private showEditMenu(');
        const block = SOURCE.slice(at, at + 1800);
        for (const token of ['ICON_COPY', 'ICON_CUT', 'ICON_PASTE',
                             "shortcut: 'Ctrl+C'", "shortcut: 'Ctrl+X'",
                             "shortcut: 'Ctrl+V'", "label: '复制'",
                             "label: '剪切'", "label: '粘贴'",
                             'disabled: !hasSelection',
                             'disabled: !hasClipboard']) {
            expect(block).toContain(token);
        }
    });
});


describe('兜底：后端不回包时菜单也要能出来（用户 2026-12-26 复查）', () => {
    it('`probeClipboard` 给 `readText()` 也加了超时（可能永远不 settle）✓',
        () => {
            const at = SOURCE.indexOf('private probeClipboard(');
            expect(at).toBeGreaterThan(-1);
            const block = SOURCE.slice(at, at + 1600);
            expect(block).toContain('window.setTimeout(() => finish(false), 150);');
            expect(block).toContain('this.options.onCommand(\'clipboard_read\'');
        });

    it('后端 `clipboard_state` 补丁被路由到 PI 面板（app.ts）✓', async () => {
        const { readFileSync } = await import('node:fs');
        const app = readFileSync('src/desk/app.ts', 'utf8')
            .replace(/\r\n/g, '\n');
        const at = app.indexOf("case 'pi_imported':");
        expect(app.slice(at, at + 700)).toContain("case 'clipboard_state':");
    });
});
