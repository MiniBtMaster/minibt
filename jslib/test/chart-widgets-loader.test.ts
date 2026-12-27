import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { AccountDock, CompareSeries } from '../src/desk/chart-widgets-api';
import { installDom } from './dom';

describe('chart widgets lazy proxy', () => {
    const originalWindow = (globalThis as any).window;
    const originalDocument = (globalThis as any).document;
    let calls: unknown[][] = [];

    beforeEach(() => {
        calls = [];
        class FakeCompareSeries {
            attach(_handler: unknown, payload: any) {
                calls.push(['attach', payload.symbol]);
            }
            update(payload: any) {
                calls.push(['update', payload.symbol]);
                return true;
            }
            clear() { calls.push(['clear']); }
            setCandleStyle(style: any) {
                calls.push(['style', style.opacity]);
            }
            setBorderColor(color: string) {
                calls.push(['border', color]);
            }
            refreshLeftScale() { calls.push(['refresh']); }
            leftWidth() { return 42; }
        }
        (globalThis as any).window = {
            DeskChartDock: { AccountDock: class {} },
            DeskChartBook: { QuotePanel: class {} },
            DeskChartCompare: { CompareSeries: FakeCompareSeries },
        };
    });

    afterEach(() => {
        (globalThis as any).window = originalWindow;
        (globalThis as any).document = originalDocument;
    });

    it('buffers compare calls until the widgets chunk resolves', async () => {
        const holder: any = new CompareSeries();
        expect(holder.leftWidth()).toBe(0);
        holder.setBorderColor('#f00');
        holder.setCandleStyle({useDefault: true, opacity: 0.7} as any);
        holder.attach({}, {symbol: 'A', mode: 'price'} as any);
        holder.update({symbol: 'B', mode: 'price'} as any);
        holder.refreshLeftScale();
        expect(calls).toEqual([]);
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(calls).toContainEqual(['border', '#f00']);
        expect(calls).toContainEqual(['style', 0.7]);
        expect(calls).toContainEqual(['attach', 'A']);
        expect(calls).toContainEqual(['update', 'B']);
        expect(calls).toContainEqual(['refresh']);
        expect(holder.leftWidth()).toBe(42);
    });

    it('clear before load cancels a queued attach', async () => {
        const holder: any = new CompareSeries();
        holder.attach({}, {symbol: 'A'} as any);
        holder.clear();
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(calls.filter((call) => call[0] === 'attach')).toEqual([]);
    });

    it('dock 未加载时 element 是可用占位 DOM，就绪后原位替换', async () => {
        installDom();
        class FakeAccountDock {
            element = document.createElement('div');
            constructor() { this.element.className = 'desk-account-dock'; }
        }
        (globalThis as any).window = {
            ...(globalThis as any).window,
            DeskChartDock: { AccountDock: FakeAccountDock },
        };
        const holder: any = new AccountDock(() => { /* noop */ });
        const placeholder = holder.element;
        expect(placeholder).toBeTruthy();
        placeholder.classList.add('local-only');
        placeholder.className = 'local-only';
        placeholder.style.display = 'none';
        document.body.appendChild(placeholder);
        await new Promise((resolve) => setTimeout(resolve, 0));
        const realEl = holder.element;
        expect(realEl).not.toBe(placeholder);
        expect(realEl.className).toBe('desk-account-dock');
        expect(realEl.classList.contains('local-only')).toBe(true);
        expect(realEl.style.display).toBe('none');
        expect(document.body.children).toContain(realEl);
        expect(document.body.children).not.toContain(placeholder);
    });
});
