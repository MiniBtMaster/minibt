/**
 * 拖动「输出区 / 输入框」分隔线不能闪退（用户 2026-12-23）✓
 *
 * 根因：`startDragComposer()` 的 mousemove 里**每帧**都在读布局
 * （`scrollToEnd()` → `syncActiveNode()` / `_updateScrollbar()` 都读
 * `log.scrollHeight`）→ 600 条消息的聊天 DOM 每秒被强制重排 60~120 次 →
 * QtWebEngine 内存累积 → 拖几秒 desk 闪退 ✗
 *
 * 修法：
 * 1. PointerEvent + requestAnimationFrame（一帧最多改一次样式）✓
 * 2. 拖动期间**只写不读**（不调 scrollToEnd / syncActiveNode / _updateScrollbar）✓
 * 3. 松手（pointerup / pointercancel / 窗口失焦）后才 scrollToEnd 一次 ✓
 */
import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { StubElement, installDom } from './dom';

let PiChat: any;

const SOURCE = readFileSync('src/desk/pi-chat.ts', 'utf8')
    .replace(/\r\n/g, '\n');

function block(startText: string, endText: string): string {
    const from = SOURCE.indexOf(startText);
    expect(from, `找不到：${startText}`).toBeGreaterThanOrEqual(0);
    const to = SOURCE.indexOf(endText, from + startText.length);
    return SOURCE.slice(from, to < 0 ? undefined : to);
}

describe('拖动输入框分隔线：不再强制布局风暴', () => {
    it('分隔线用 pointerdown（拖到窗口外也能收到 up）✓', () => {
        expect(SOURCE).toContain(
            "this.splitter.addEventListener('pointerdown', (event) => {");
        expect(SOURCE).toContain('this.startDragComposer(event as PointerEvent);');
    });

    it('滚动监听在拖动期间直接 return（不读 scrollHeight）✓', () => {
        const scroll = block("this.log.addEventListener('scroll'", '});\n');
        expect(scroll).toContain('if (this.draggingComposer) return;');
    });

    it('_updateScrollbar / syncActiveNode 拖动期间也跳过 ✓', () => {
        const bar = block('private _updateScrollbar(): void {', 'const ch =');
        expect(bar).toContain('if (this.draggingComposer) return;');
        const sync = block('private syncActiveNode(): void {',
            'const max =');
        expect(sync).toContain('if (this.draggingComposer) return;');
    });

    it('onMove 里**没有** scrollToEnd / 不读 scrollHeight ✓', () => {
        const drag = block('private startDragComposer(', 'private checkContextWarn');
        const move = drag.slice(drag.indexOf('const onMove'), drag.indexOf('const onUp'));
        expect(move).not.toContain('scrollToEnd');
        expect(move).not.toContain('scrollHeight');
        expect(move).not.toContain('syncActiveNode');
        // rAF 节流：一帧最多改一次样式 ✓
        expect(move).toContain('requestAnimationFrame(flush)');
        expect(move).toContain('if (frame) return;');
    });

    it('松手才 scrollToEnd 一次 + 存高度 / 比例 ✓', () => {
        const drag = block('private startDragComposer(', 'private checkContextWarn');
        const up = drag.slice(drag.indexOf('const onUp'));
        expect(up).toContain('this.scrollToEnd();');
        expect(up).toContain('this.options.onComposerHeight?.(height);');
        expect(up).toContain('this.options.onComposerRatio?.(ratio);');
        // 松手把拖动态清掉（三个来源都清理 ✓）
        expect(up).toContain("document.removeEventListener('pointermove', onMove);");
        expect(up).toContain("document.removeEventListener('pointerup', onUp);");
        expect(up).toContain("document.removeEventListener('pointercancel', onUp);");
        expect(up).toContain('this.draggingComposer = false;');
        // 窗口失焦也当松手（不然监听器一直挂着 ✗）
        expect(drag).toContain("window.addEventListener('blur', onUp);");
        expect(up).toContain("window.removeEventListener('blur', onUp);");
    });
});

describe('拖动行为（真跑一遍 startDragComposer）', () => {
    it('拖动一次：高度变了、dragging 状态对、松手后清理干净 ✓', async () => {
        installDom();
        ({ PiChat } = await import('../src/desk/pi-chat'));
        const chat: any = Object.create(PiChat.prototype);
        chat.input = new StubElement('textarea');
        chat.input.value = '';
        chat.log = new StubElement('div');
        chat.log.scrollTop = 0;
        chat.splitter = new StubElement('div');
        chat.status = new StubElement('span');
        chat.slashAt = -1;
        chat.filesOpen = false;
        chat.follow = true;
        chat.draggingComposer = false;
        chat.composerRatio = 0;
        chat.composerMaxHeight = 600;      // 类字段（Object.create 不初始化 ✓）
        chat.options = {};
        chat.draggingComposer = false;
        chat._updateScrollbar = () => undefined;
        chat.syncActiveNode = () => undefined;
        chat.scrollToEnd = () => undefined;
        chat.jump = new StubElement('div');
        chat.scrollbar = null;
        chat.scrollThumb = null;
        chat.composer = { offsetHeight: 100 };
        chat.element = { clientHeight: 800 };
        chat.input.getBoundingClientRect = () => ({ height: 60 });
        chat.rememberComposer = () => undefined;

        let saved = 0;
        chat.options.onComposerHeight = (value: number) => { saved = value; };

        const listeners: Record<string, Array<(e: any) => void>> = {};
        const fakeDoc = {
            // document.body.classList.add/remove（拖动态样式 ✓）
            body: new StubElement('body'),
            addEventListener: (name: string, fn: any) => {
                (listeners[name] = listeners[name] || []).push(fn);
            },
            removeEventListener: (name: string, fn: any) => {
                listeners[name] = (listeners[name] || []).filter((f) => f !== fn);
            },
        };
        const fakeWindow = {
            addEventListener: fakeDoc.addEventListener,
            removeEventListener: fakeDoc.removeEventListener,
            innerHeight: 900,
            requestAnimationFrame: (fn: any) => { fn(); return 1; },
            cancelAnimationFrame: () => undefined,
        };
        const originalDocument = globalThis.document;
        const originalWindow = globalThis.window;
        try {
            (globalThis as any).document = fakeDoc;
            (globalThis as any).window = fakeWindow;
            chat.startDragComposer({ button: 0, clientY: 500,
                preventDefault: () => undefined });
            expect(chat.draggingComposer).toBe(true);
            // 往上拖 100px → 高度 +100 ✓
            listeners['pointermove'].forEach((fn) => fn({ clientY: 400 }));
            expect(chat.input.style.height).toBe('160px');
            // 松手
            listeners['pointerup'].forEach((fn) => fn({}));
            expect(chat.draggingComposer).toBe(false);
            expect(saved).toBe(60);       // getBoundingClientRect 桩一直返回 60
            expect(listeners['pointermove'].length).toBe(0);
            expect(listeners['pointerup'].length).toBe(0);
        } finally {
            (globalThis as any).document = originalDocument;
            (globalThis as any).window = originalWindow;
        }
    });
});
