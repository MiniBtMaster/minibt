/**
 * PI 压缩菜单：压缩比例（50%~100%）+ 去掉「空菜单项」（用户 2026-12-25）
 *
 * * `{label: '', separator: true}` 以前会多画一行**空菜单项**（分隔线 + 空白行）✗
 *   → 现在只有 label 为空才当纯分隔线；`{label:'X', separator:true}` 照旧 ✓
 * * 压缩菜单加「压缩比例：60% ›」子菜单（50/60/70/80/90/100% + 自定义…），
 *   设完存后端 `options.compress_at`（0.5~1.0）✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

let PiChat: any;
let menu: any;

function makeChat(): any {
    installDom();
    const chat: any = Object.create(PiChat.prototype);
    chat.log = new StubElement('div');
    chat.jump = new StubElement('div');
    chat.status = new StubElement('div');
    chat.meter = new StubElement('div');
    chat.chips = new StubElement('div');
    chat.input = new StubElement('input');
    chat.suggest = new StubElement('div');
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
    chat.effort = 'medium';
    chat.permission = 'full';
    chat.compress = true;
    chat.compressAt = 0.6;
    chat.providers = [];
    chat.modelsData = {};
    chat.usage = {};
    chat.toolArgsMaxChars = 4000;
    chat.thinkingMaxChars = 20000;
    chat.maxUiMessages = 600;
    chat.pruneUiMessages = 590;
    chat.streamPaintMs = 80;
    chat.liveAt = 0;
    chat.commands = [];
    chat.options = {
        onCommand: (cmd: string, payload: any) => {
            chat.commands.push([cmd, payload]);
        },
        onToast: () => undefined,
    };
    chat.renderMeter = () => undefined;
    chat._syncSendButton = () => undefined;
    chat.scrollToEnd = () => undefined;
    chat._updateScrollbar = () => undefined;
    chat.scheduleNav = () => undefined;
    chat._removeStreamingArtifacts = () => undefined;
    chat._syncToolTimer = () => undefined;
    chat._stopToolTimer = () => undefined;
    return chat;
}

function bodyItems(): any[] {
    return (globalThis as any).document.body.querySelectorAll('.desk-menu-item');
}

describe('压缩比例（50%~100%）', () => {
    it('默认压缩比例 = 90%（用户 2026-12-25）✓', () => {
        const src = readFileSync('src/desk/pi-chat.ts', 'utf8');
        expect(src).toContain('private compressAt = 0.9;');
        expect(src).toContain(
            'export function clampCompressAt(value: unknown, fallback = 0.9)');
    });

    it('clampCompressAt：夹到 0.5~1.0，也认 60 这种百分数 ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const { clampCompressAt } = await import('../src/desk/pi-chat');
        expect(clampCompressAt(0.3)).toBe(0.5);
        expect(clampCompressAt(150)).toBe(1);      // 150% → 夹到 100% ✓
        expect(clampCompressAt(70)).toBe(0.7);
        expect(clampCompressAt('80')).toBe(0.8);
        expect(clampCompressAt('x', 0.6)).toBe(0.6);
        expect(clampCompressAt(0, 0.6)).toBe(0.6);
    });

    it('压缩菜单：立即压缩 / 自动压缩（带比例）/ 压缩比例（带子菜单）✓',
        async () => {
            ({ PiChat } = await import('../src/desk/pi-chat'));
            menu = await import('../src/desk/menu');
            const chat = makeChat();
            chat.buildChips();
            const compressChip = chat.chips.children.find((node: any) =>
                String(node.textContent).startsWith('压缩'));
            expect(String(compressChip.textContent)).toContain('60%');
            compressChip.click();
            const labels = bodyItems().map((row: any) =>
                String(row.textContent));
            expect(labels[0]).toContain('立即压缩上下文');
            expect(labels.join('|')).toContain('自动压缩（到 60% 自动压）');
            expect(labels.join('|')).toContain('压缩比例：60%');
            // 没有「空菜单项」（label 空的那行不再渲染成 item）✓
            expect(labels.some((text: string) =>
                text.replace('›', '').trim() === '')).toBe(false);
        });

    it('「压缩比例」子菜单：50~100% 六档 + 自定义… ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        menu = await import('../src/desk/menu');
        const chat = makeChat();
        chat.buildChips();
        const compressChip = chat.chips.children.find((node: any) =>
            String(node.textContent).startsWith('压缩'));
        compressChip.click();
        const ratioRow = bodyItems().find((row: any) =>
            String(row.textContent).includes('压缩比例'));
        ratioRow.click();                       // 展开子菜单 ✓
        const labels = bodyItems().map((row: any) => String(row.textContent));
        for (const pct of ['50%', '60%', '70%', '80%', '90%', '100%']) {
            expect(labels.join('|')).toContain(pct);
        }
        expect(labels.join('|')).toContain('自定义…');
    });

    it('setCompressAt → 存后端 `pi_option` 的 compress_at ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.setCompressAt(0.8);
        expect(chat.compressAt).toBe(0.8);
        const saved = chat.commands.filter(([cmd]: any[]) =>
            cmd === 'pi_option').pop();
        expect(saved[1].options.compress_at).toBe(0.8);
        // 越界自动夹住 ✓
        chat.setCompressAt(0.1);
        expect(chat.compressAt).toBe(0.5);
    });

    it('`bind()` / `applyOptions()` 会读回 compress_at ✓', async () => {
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat = makeChat();
        chat.applyOptions({ compress_at: 0.9 });
        expect(chat.compressAt).toBe(0.9);
        chat.applyOptions({ compress_at: 50 });
        expect(chat.compressAt).toBe(0.5);
    });
});

describe('菜单：`{label: \'\', separator: true}` 不再多出空菜单项', () => {
    it('只画一条分隔线 ✓', async () => {
        installDom();
        menu = await import('../src/desk/menu');
        menu.showMenu(0, 0, [
            { label: 'A' },
            { label: '', separator: true },
            { label: 'B' },
        ]);
        expect(bodyItems().map((row: any) => String(row.textContent)))
            .toEqual(['A', 'B']);
        expect((globalThis as any).document.body
            .querySelectorAll('.desk-menu-sep').length).toBe(1);
    });

    it('`{label:\'X\', separator:true}` 仍然渲染这一项（分隔线在它上面）✓',
        async () => {
            installDom();
            menu = await import('../src/desk/menu');
            menu.showMenu(0, 0, [
                { label: 'A' },
                { label: 'X', separator: true },
            ]);
            expect(bodyItems().map((row: any) => String(row.textContent)))
                .toEqual(['A', 'X']);
        });
});
