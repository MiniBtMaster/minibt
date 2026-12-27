/**
 * `chart-dialogs-lazy.ts` 懒代理契约（第二十七期 #2）✓
 *
 * 覆盖：加载失败 / 未到占位 element 迁移 / openIndicatorParamsLazy /
 * chunk 已就绪时同步实例化。每个用例按顺序共享同一个 chunk key（'chart-dialogs'），
 * 所以第一条先跑「加载失败」把 pending 清掉 ✓
 */
import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import {
    AlertDialog, SymbolSearch, chartDialogsLoaded, ensureChartDialogs,
    openIndicatorParamsLazy,
} from '../src/desk/chart-dialogs-lazy';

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
    delete (window as any).DeskChartDialogs;
});

describe('chart-dialogs-lazy 契约', () => {
    it('ensureChartDialogs: 脚本加载失败 → reject，且清掉 pending 可重试', async () => {
        const first = ensureChartDialogs();
        const script = lastScript();
        expect(script).toBeTruthy();
        expect(String(script.src)).toContain('desk-chart-dialogs.js');
        script.onerror();
        await expect(first).rejects.toThrow('desk-chart-dialogs.js 加载失败');
        // 清掉 pending 后再次调用应重新插脚本（可重试）✓
        const second = ensureChartDialogs();
        const nextScript = lastScript();
        expect(nextScript).toBeTruthy();
        expect(nextScript).not.toBe(script);
        // 第二次也失败 → 让 pending 保持清空，不影响后续用例 ✓
        nextScript.onerror();
        await expect(second).rejects.toThrow('desk-chart-dialogs.js 加载失败');
    });

    it('未到占位 element 在 chunk 到达后原位替换；openIndicatorParamsLazy 转发', async () => {
        const calls: any[] = [];
        const anchor = document.createElement('button');
        openIndicatorParamsLazy(anchor, 'MA', { length: 20 },
            { onApply: () => { /* noop */ } }, 'dark', {}, {});
        class FakeAlert {
            element = document.createElement('div');
            constructor() { this.element.className = 'real-alert'; }
            open() { /* noop */ }
        }
        const dialog: any = new AlertDialog({});
        const placeholder = dialog.element;
        expect(placeholder).toBeTruthy();
        placeholder.className = 'dialog-pending';
        placeholder.style.display = 'none';
        const child = document.createElement('span');
        placeholder.appendChild(child);
        document.body.appendChild(placeholder);
        const script = lastScript();
        expect(script).toBeTruthy();
        (window as any).DeskChartDialogs = {
            AlertDialog: FakeAlert,
            openIndicatorParams: (...args: any[]) => calls.push(args),
        };
        script.onload();
        await flush();
        // 占位 → 真实元素
        const realEl = dialog.element;
        expect(realEl).not.toBe(placeholder);
        expect(realEl.className).toBe('real-alert');
        expect(realEl.classList.contains('dialog-pending')).toBe(true);
        expect(realEl.style.display).toBe('none');
        expect(realEl.children).toContain(child);
        expect(document.body.children).toContain(realEl);
        expect(document.body.children).not.toContain(placeholder);
        // 指标参数菜单转发
        expect(calls.length).toBe(1);
        expect(calls[0][1]).toBe('MA');
        expect(calls[0][2]).toEqual({ length: 20 });
    });

    it('chunk 已就绪：同步实例化（element 立即是真实 DOM）+ 同步转发', () => {
        class FakeSearch {
            element = document.createElement('div');
            constructor() { this.element.className = 'ss'; }
            setItems() { /* noop */ }
        }
        const calls: any[] = [];
        (window as any).DeskChartDialogs = {
            SymbolSearch: FakeSearch,
            openIndicatorParams: (...args: any[]) => calls.push(args),
        };
        expect(chartDialogsLoaded()).toBe(true);
        const search: any = new SymbolSearch({});
        expect(search.element.className).toBe('ss');
        openIndicatorParamsLazy(document.createElement('button'), 'BOLL',
            {}, { onApply: () => { /* noop */ } });
        expect(calls.length).toBe(1);
        expect(calls[0][1]).toBe('BOLL');
    });
});
