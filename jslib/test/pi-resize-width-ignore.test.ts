/**
 * 拖动图表 ↔ 右侧栏宽度时，PI 会话页 ResizeObserver 不能每帧读长对话布局。
 *
 * 2026-12-27 用户实测：拖动中间拖动条闪退。根因链路里侧栏 PiChat 的
 * ResizeObserver 监听整个 element，宽度每变一帧就调用 applyComposerRatio()
 * 读 clientHeight / offsetHeight / getBoundingClientRect → 长对话 DOM 强制重排；
 * 同时窗口宽度变化本身不需要改输入框高度（只与高度比例有关）。
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';

let PiChat: any;

beforeEach(async () => {
    installDom();
    ({ PiChat } = await import('../src/desk/pi-chat'));
});

afterEach(() => {
    delete (globalThis as any).ResizeObserver;
});

describe('PiChat ResizeObserver：只响应高度变化', () => {
    it('第一次测量 + 高度变化才重算比例；纯宽度变化不调用 applyComposerRatio', () => {
        const chat: any = Object.create(PiChat.prototype);
        chat.draggingComposer = false;
        chat.resizeBound = false;
        chat.ratioSyncFrame = 0;
        chat.ratioHeightDirty = false;
        chat.ratioWidthDirty = false;
        chat.lastRatioHeight = -1;
        chat.lastRatioWidth = -1;
        chat.slashAt = -1;
        chat.filesOpen = false;
        chat.resizeHandler = null;
        chat.ratioObserver = null;
        chat.element = { clientHeight: 500, clientWidth: 300 };
        let applyCalls = 0;
        chat.applyComposerRatio = () => { applyCalls += 1; };
        let slashCalls = 0;
        chat.positionSlash = () => { slashCalls += 1; };
        const frames: Array<() => void> = [];
        const win: any = (globalThis as any).window;
        win.requestAnimationFrame = (fn: any) => {
            frames.push(fn);
            return frames.length;
        };
        win.cancelAnimationFrame = () => undefined;
        win.addEventListener = () => undefined;
        let observerCallback: any = null;
        (globalThis as any).ResizeObserver = class {
            constructor(cb: any) { observerCallback = cb; }
            observe() { /* noop */ }
            disconnect() { /* noop */ }
        };
        chat.bindResizeRatio();
        expect(observerCallback).toBeTruthy();

        // 首次显示：高度变化 → 排一帧并重算比例 ✓
        observerCallback([{ contentRect: { width: 300, height: 500 } }]);
        expect(frames.length).toBe(1);
        frames.shift()!();
        expect(applyCalls).toBe(1);

        // 拖侧栏宽度：只有宽度变化 → 不重算比例（不读长对话布局）✓
        observerCallback([{ contentRect: { width: 420, height: 500 } }]);
        expect(frames.length).toBe(1);
        frames.shift()!();
        expect(applyCalls).toBe(1);
        expect(slashCalls).toBe(0);

        // 高度变化 → 重算比例 ✓
        observerCallback([{ contentRect: { width: 420, height: 600 } }]);
        expect(frames.length).toBe(1);
        frames.shift()!();
        expect(applyCalls).toBe(2);

        // 同一帧多次观测只排一帧 ✓
        observerCallback([{ contentRect: { width: 500, height: 600 } }]);
        observerCallback([{ contentRect: { width: 520, height: 600 } }]);
        expect(frames.length).toBe(1);
    });

    it('applyComposerRatio：目标高度没变时不重复写 input.style.height', () => {
        const chat: any = Object.create(PiChat.prototype);
        chat.composerRatio = 0.25;
        chat.composerMaxHeight = 600;
        chat.element = { clientHeight: 400 };
        chat.composer = { offsetHeight: 100 };
        chat.input = {
            style: {},
            getBoundingClientRect: () => ({ height: 60 }),
        };
        let writes = 0;
        chat.setComposerHeight = () => { writes += 1; };
        chat.applyComposerRatio();
        // target=100, delta=0 → 目标高度仍为 60 → 不写 DOM ✓
        expect(writes).toBe(0);
        chat.composer.offsetHeight = 80;   // delta=20 → 60+20=80
        chat.applyComposerRatio();
        expect(writes).toBe(1);
    });
});
