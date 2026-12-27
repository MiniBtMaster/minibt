import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { createLazyPiChat } from '../src/desk/pi-chat-loader';

describe('PiChat lazy loader proxy (第 7 项)', () => {
    const originalWindow = (globalThis as any).window;
    const originalDocument = (globalThis as any).document;
    let calls: unknown[][] = [];
    let script: any = null;

    class FakePiChat {
        element: any;
        constructor(key: string, _options: any) {
            this.element = {kind: 'real', key};
            calls.push(['new', key]);
        }
        bind(session: any) { calls.push(['bind', session]); }
        sendText(text: string) { calls.push(['send', text]); }
        outlineSnapshot() {
            calls.push(['outline']);
            return {items: [{label: 'x'}]};
        }
        scrollToBottom() { calls.push(['scroll']); }
        focus() { calls.push(['focus']); }
        destroy() { calls.push(['destroy']); }
    }

    beforeEach(() => {
        calls = [];
        script = null;
        (globalThis as any).document = {
            createElement: (tag: string) => {
                if (tag === 'script') {
                    script = {src: '', async: false, onload: null,
                              onerror: null};
                    return script;
                }
                return {
                    className: '', innerHTML: '', textContent: '',
                    parentElement: null,
                    remove: () => {},
                };
            },
            head: {
                appendChild: () => {},
            },
        };
        (globalThis as any).window = {devicePixelRatio: 1};
    });

    afterEach(() => {
        (globalThis as any).window = originalWindow;
        (globalThis as any).document = originalDocument;
    });

    it('queues calls before bundle loads and swaps placeholder DOM', async () => {
        const proxy: any = createLazyPiChat('s1', {} as any);
        const placeholder = proxy.element;
        const parent: any = {
            child: null,
            replaceChild(next: any, old: any) {
                expect(old).toBe(placeholder);
                this.child = next;
                calls.push(['replace']);
            },
        };
        placeholder.parentElement = parent;
        expect(proxy.outlineSnapshot()).toEqual({items: []});
        expect(proxy.composerHeight()).toBe(0);
        proxy.scrollToBottom();
        proxy.sendText('hello');
        proxy.bind({id: 's1'});
        expect(calls).toEqual([]);

        (globalThis as any).window.DeskPiBundle = {PiChat: FakePiChat};
        script.onload();
        await Promise.resolve();
        await Promise.resolve();
        expect(calls[0]).toEqual(['new', 's1']);
        expect(calls).toContainEqual(['replace']);
        expect(calls).toContainEqual(['scroll']);
        expect(calls).toContainEqual(['send', 'hello']);
        expect(calls).toContainEqual(['bind', {id: 's1'}]);
        expect(proxy.element).toEqual({kind: 'real', key: 's1'});
        expect(parent.child).toEqual({kind: 'real', key: 's1'});
        proxy.destroy();
        expect(calls).toContainEqual(['destroy']);
    });

    it('uses cached bundle synchronously when already loaded', () => {
        (globalThis as any).window.DeskPiBundle = {PiChat: FakePiChat};
        const proxy: any = createLazyPiChat('s2', {} as any);
        expect(calls).toEqual([['new', 's2']]);
        proxy.bind({id: 's2'});
        expect(calls).toContainEqual(['bind', {id: 's2'}]);
        expect(proxy.outlineSnapshot()).toEqual({items: [{label: 'x'}]});
    });
});
