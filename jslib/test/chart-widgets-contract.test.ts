/**
 * `chart-widgets-api.ts` 懒代理契约（第二十七期 #2）✓
 *
 * 每个 chunk key（chart-compare / chart-book / chart-dock）只在本文件用一次：
 * `lazy-page` 的 pending 表跨用例保留，用完即缓存 ✓
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { installDom } from './dom';
import {
    AccountDock, CompareSeries, QuotePanel,
} from '../src/desk/chart-widgets-api';

function lastScript(): any {
    const nodes = (document.head as any).children;
    for (let i = nodes.length - 1; i >= 0; i -= 1) {
        if (nodes[i]?.tagName === 'script') return nodes[i];
    }
    return null;
}

async function flush(): Promise<void> {
    await Promise.resolve();
    await new Promise((resolve) => setTimeout(resolve, 0));
}

beforeEach(() => {
    installDom();
    delete (window as any).DeskChartCompare;
    delete (window as any).DeskChartBook;
    delete (window as any).DeskChartDock;
});

describe('chart-widgets-api 懒代理契约', () => {
    it('CompareSeries：未加载前的调用 / 属性赋值排队，就绪后按序回放', async () => {
        const calls: any[] = [];
        class FakeCompare {
            opacity = 1;
            onPick: any = null;
            constructor(_handler: any, payload: any) {
                calls.push(['ctor', payload?.symbol]);
            }
            attach(_h: any, payload: any) { calls.push(['attach', payload?.symbol]); }
            update(payload: any) { calls.push(['update', payload?.symbol]); }
            setCandleStyle(style: any) { calls.push(['style', style.opacity]); }
            refreshLeftScale() { calls.push(['refresh']); }
            clear() { calls.push(['clear']); }
            leftWidth() { return 42; }
        }
        const holder: any = new CompareSeries(() => { /* noop */ },
            { symbol: 'A', mode: 'price' });
        // 未加载：左宽 0、属性写不抛、调用排队
        expect(holder.leftWidth()).toBe(0);
        holder.opacity = 0.5;
        holder.onPick = () => 'ok';
        holder.setCandleStyle({ useDefault: true, opacity: 0.7 });
        holder.attach({}, { symbol: 'B' });
        holder.update({ symbol: 'C' });
        holder.refreshLeftScale();
        const script = lastScript();
        expect(script).toBeTruthy();
        expect(String(script.src)).toContain('desk-chart-compare.js');
        (window as any).DeskChartCompare = { CompareSeries: FakeCompare };
        script.onload();
        await flush();
        expect(calls).toEqual([
            ['ctor', 'A'],
            ['style', 0.7],
            ['attach', 'B'],
            ['update', 'C'],
            ['refresh'],
        ]);
        // 属性赋值落到真实实例；之后调用直接转发
        expect(holder.opacity).toBe(0.5);
        expect(holder.onPick()).toBe('ok');
        expect(holder.leftWidth()).toBe(42);
    });

    it('QuotePanel：element 占位 DOM → chunk 就绪原位替换并迁移样式/子节点', async () => {
        class FakePanel {
            element = document.createElement('div');
            constructor() { this.element.className = 'real-book'; }
            setVisible(on: boolean) { calls.push(['visible', on]); }
            setTheme() { /* noop */ }
            destroy() { /* noop */ }
        }
        const calls: any[] = [];
        const panel: any = new QuotePanel({});
        const placeholder = panel.element;
        expect(placeholder).toBeTruthy();
        placeholder.classList.add('book-host');
        placeholder.className = 'book-host';
        placeholder.style.display = 'none';
        const child = document.createElement('b');
        placeholder.appendChild(child);
        document.body.appendChild(placeholder);
        panel.setVisible(true);
        const script = lastScript();
        expect(script).toBeTruthy();
        expect(String(script.src)).toContain('desk-chart-book.js');
        (window as any).DeskChartBook = { QuotePanel: FakePanel };
        script.onload();
        await flush();
        const realEl = panel.element;
        expect(realEl).not.toBe(placeholder);
        expect(realEl.className).toBe('real-book');
        expect(realEl.classList.contains('book-host')).toBe(true);
        expect(realEl.style.display).toBe('none');
        expect(realEl.children).toContain(child);
        expect(document.body.children).toContain(realEl);
        expect(document.body.children).not.toContain(placeholder);
        expect(calls).toContainEqual(['visible', true]);
    });

    it('AccountDock：chunk 加载失败只 warn，占位 element 仍可用（不抛 TypeError）', async () => {
        const warn = vi.spyOn(console, 'warn').mockImplementation(() => {});
        const dock: any = new AccountDock(() => { /* noop */ });
        const el = dock.element;
        expect(el).toBeTruthy();
        // 典型调用：真实 chunk 缺失时也不能炸
        expect(() => el.classList.add('local-only')).not.toThrow();
        expect(() => { el.style.display = 'none'; }).not.toThrow();
        dock.onEditorOpen = () => true;
        dock.setTicket(null);
        const script = lastScript();
        expect(script).toBeTruthy();
        expect(String(script.src)).toContain('desk-chart-dock.js');
        script.onerror();
        await flush();
        expect(warn).toHaveBeenCalled();
        expect(dock.element).toBe(el);
        expect(() => dock.setTicket(null)).not.toThrow();
        warn.mockRestore();
    });
});
