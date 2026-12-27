/** 右侧栏对象树刷新时，展开中的「画线工具…」下拉 / 输入框不能被整块重建 ✓ */
import { describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

describe('ChartRightRail objects panel refresh', () => {
    it('keeps the open select / input until it loses focus', async () => {
        const stub = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail = new ChartRightRail({
            collectData: () => [{ label: '时间', value: '10:00' }],
        });
        // 打开「对象树 / 数据窗口」面板
        rail.element.querySelectorAll('.desk-side-rail-btn')[2].click();
        const select = rail.element.querySelector('.desk-object-action-select');
        expect(select).toBeTruthy();
        // 模拟原生下拉展开（select 是 activeElement）
        (globalThis as any).document.activeElement = select as StubElement;
        rail.refreshDataIfOpen();
        rail.refreshObjectsIfOpen();
        expect(rail.element.querySelector('.desk-object-action-select'))
            .toBe(select);
        // 用户点别处（失焦）→ 下次刷新恢复整块重建 ✓
        (globalThis as any).document.activeElement = null;
        rail.refreshDataIfOpen();
        const next = rail.element.querySelector('.desk-object-action-select');
        expect(next).toBeTruthy();
        expect(next).not.toBe(select);
        // 搜索框聚焦时同样不重建（保留输入 / 焦点）✓
        const search = rail.element.querySelector('.desk-object-search');
        expect(search).toBeTruthy();
        (globalThis as any).document.activeElement = search as StubElement;
        rail.refreshObjectsIfOpen();
        expect(rail.element.querySelector('.desk-object-search')).toBe(search);
        (globalThis as any).document.activeElement = null;
        rail.destroy();
        void stub;
    });
});
