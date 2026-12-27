import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import {
    AlertDialog, IndicatorPicker, SymbolSearch, TemplatePicker,
    prefetchChartDialogs,
} from '../src/desk/chart-dialogs-lazy';

beforeEach(() => {
    installDom();
    delete (window as any).DeskChartDialogs;
});

describe('图表低频对话框懒加载代理', () => {
    it('加载前排队属性/方法，chunk 到达后按序回放且可复用到真实实例', async () => {
        const calls: any[] = [];
        class FakeAlert {
            visible = false;
            onPick: any = null;
            constructor(options: any) { calls.push(['ctor', options.symbol]); }
            setItems(items: any) { calls.push(['setItems', items]); }
            open() { calls.push(['open']); this.visible = true; }
            close() { calls.push(['close']); this.visible = false; }
        }
        const dialog: any = new AlertDialog({ symbol: 'DCE.a2701' });
        dialog.onPick = () => 'picked';
        dialog.setItems(['a']);
        dialog.open();
        expect(dialog.visible).toBe(false); // 未加载前不抛错
        const script: any = (document.head as any).children.find(
            (node: any) => node.tagName === 'script');
        expect(script).toBeTruthy();
        expect(String(script.src)).toContain('desk-chart-dialogs.js');
        (window as any).DeskChartDialogs = { AlertDialog: FakeAlert };
        script.onload();
        await Promise.resolve();
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(calls).toEqual([
            ['ctor', 'DCE.a2701'],
            ['setItems', ['a']],
            ['open'],
        ]);
        // 真实实例创建后：属性读/写/方法调用直接落到真实实例上
        expect(dialog.visible).toBe(true);
        expect(dialog.onPick()).toBe('picked');
        dialog.setItems(['b']);
        dialog.close();
        expect(calls[calls.length - 2]).toEqual(['setItems', ['b']]);
        expect(dialog.visible).toBe(false);
    });

    it('四个对话框都走同一代理，预取只插入 prefetch link', () => {
        const ip: any = new IndicatorPicker({ theme: 'dark' });
        const tp: any = new TemplatePicker({ theme: 'dark' });
        const ss: any = new SymbolSearch({ theme: 'dark' });
        // 方法调用不抛
        ip.setItems([]);
        tp.open();
        ss.setPlaceholder('x');
        expect(ss.visible).toBe(false);
        prefetchChartDialogs();
        const links = (document.head as any).children.filter(
            (node: any) => node.tagName === 'link');
        expect(links.some((node: any) =>
            node.dataset?.deskPrefetch === 'desk-chart-dialogs.js'
            || String(node.href || '').includes('desk-chart-dialogs.js'))).toBe(true);
    });
});
