import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { TerminalView } from '../src/desk/terminal-view';

class FakeTerm {
    static instances: FakeTerm[] = [];
    options: Record<string, any>;
    cols = 80;
    rows = 24;
    writes: any[] = [];
    addons: any[] = [];
    selection = '';
    dataHandler: ((data: string) => void) | null = null;
    keyHandler: ((event: KeyboardEvent) => boolean) | null = null;
    disposed = false;

    constructor(options: Record<string, any>) {
        this.options = options;
        FakeTerm.instances.push(this);
    }
    loadAddon(addon: any): void { this.addons.push(addon); }
    open(_element: any): void { /* no-op */ }
    onData(handler: (data: string) => void): void { this.dataHandler = handler; }
    attachCustomKeyEventHandler(handler: (event: KeyboardEvent) => boolean): void {
        this.keyHandler = handler;
    }
    write(data: any): void { this.writes.push(data); }
    clear(): void { /* no-op */ }
    focus(): void { /* no-op */ }
    getSelection(): string { return this.selection; }
    clearSelection(): void { this.selection = ''; }
    dispose(): void { this.disposed = true; }
}

class FakeFit {
    static instances: FakeFit[] = [];
    fitCalls = 0;
    constructor() { FakeFit.instances.push(this); }
    fit(): void { this.fitCalls += 1; }
}

class FakeWebLinks {
    constructor() { /* no-op */ }
}

function makeView(extra: Record<string, unknown> = {}) {
    installDom();
    FakeTerm.instances = [];
    FakeFit.instances = [];
    const view = new TerminalView(
        { Terminal: FakeTerm, FitAddon: FakeFit, WebLinksAddon: FakeWebLinks },
        { theme: 'dark', ...extra });
    return { view, term: FakeTerm.instances[0], fit: FakeFit.instances[0] };
}

describe('TerminalView（真终端 xterm 封装）', () => {
    beforeEach(() => {
        FakeTerm.instances = [];
        FakeFit.instances = [];
    });

    it('writeBase64 解码 UTF-8 字节写入 xterm', () => {
        const { view, term } = makeView();
        const bytes = new TextEncoder().encode('终端中文✓');
        let binary = '';
        bytes.forEach((byte) => { binary += String.fromCharCode(byte); });
        const b64 = btoa(binary);
        view.writeBase64(b64);
        expect(term.writes.length).toBe(1);
        expect(term.writes[0]).toBeInstanceOf(Uint8Array);
        expect(new TextDecoder().decode(term.writes[0])).toBe('终端中文✓');
        view.dispose();
    });

    it('fit 更新尺寸时触发 terminal_resize（相同尺寸不重复发）', () => {
        const resizes: Array<[number, number]> = [];
        const { view, term, fit } = makeView({
            onResize: (cols: number, rows: number) => resizes.push([cols, rows]),
        });
        fit.fit = () => { fit.fitCalls += 1; term.cols = 100; term.rows = 30; };
        view.fit();
        view.fit();
        expect(resizes).toEqual([[100, 30]]);
        fit.fit = () => { term.cols = 100; term.rows = 40; };
        view.fit();
        expect(resizes).toEqual([[100, 30], [100, 40]]);
        view.dispose();
    });

    it('Ctrl+C 有选区复制 / 无选区交给 xterm 发中断；Ctrl+V 走后端剪贴板', () => {
        const copied: string[] = [];
        let pasted = 0;
        const { view, term } = makeView({
            onCopy: (text: string) => copied.push(text),
            onPasteRequest: () => { pasted += 1; },
        });
        term.selection = 'selected text';
        let event: any = { type: 'keydown', key: 'c', ctrlKey: true };
        expect(term.keyHandler!(event)).toBe(false);
        expect(copied).toEqual(['selected text']);
        term.selection = '';
        event = { type: 'keydown', key: 'c', ctrlKey: true };
        expect(term.keyHandler!(event)).toBe(true);
        event = { type: 'keydown', key: 'v', ctrlKey: true };
        expect(term.keyHandler!(event)).toBe(false);
        expect(pasted).toBe(1);
        view.dispose();
    });

    it('setTheme 切换深 / 浅色主题（跟随应用主题）', () => {
        const { view, term } = makeView({ theme: 'light' });
        expect(term.options.theme.background).toBe('#f6f7f9');
        view.setTheme('dark');
        expect(term.options.theme.background).toBe('#0f1115');
        expect(term.options.theme.foreground).toBe('#d8d9db');
        view.setTheme('light');
        expect(term.options.theme.background).toBe('#f6f7f9');
        view.dispose();
    });

    it('dispose 释放 ResizeObserver 与 xterm 实例', () => {
        const { view, term } = makeView();
        view.dispose();
        expect(term.disposed).toBe(true);
    });
});
