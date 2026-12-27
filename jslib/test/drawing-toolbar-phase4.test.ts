/** Talyx 风格画线工具栏分类 + 成交量分布画线工具 ✓ */
import { beforeEach, describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

describe('成交量分布（VolumeProfile）纯计算', () => {
    it('按区间统计上涨 / 下跌成交量、POC 与 70% 价值区 ✓', async () => {
        const { buildVolumeProfile } =
            await import('../src/volume-profile/volume-profile');
        const bars = [
            { time: 1, open: 10, high: 12, low: 8, close: 11, volume: 100 },
            { time: 2, open: 11, high: 14, low: 10, close: 10, volume: 200 },
            { time: 3, open: 9, high: 11, low: 7, close: 10, volume: 50 },
            { time: 4, open: 100, high: 110, low: 90, close: 105, volume: 9999 },
        ];
        const result = buildVolumeProfile(bars, 1, 3, 4, 70);
        expect(result).toBeTruthy();
        expect(result!.barCount).toBe(3);
        expect(result!.totalVolume).toBeCloseTo(350);
        expect(result!.bottom).toBe(7);
        expect(result!.top).toBe(14);
        expect(result!.bins).toHaveLength(4);
        expect(result!.pocIndex).toBeGreaterThanOrEqual(0);
        expect(result!.pocPrice).toBeGreaterThanOrEqual(result!.valueAreaLow);
        expect(result!.pocPrice).toBeLessThanOrEqual(result!.valueAreaHigh);
        expect(result!.valueAreaLow).toBeLessThanOrEqual(result!.pocPrice);
        expect(result!.valueAreaHigh).toBeGreaterThan(result!.valueAreaLow);
        // 单 bar 区间也能给出 profile
        const single = buildVolumeProfile(bars, 1, 1, 4, 70);
        expect(single!.barCount).toBe(1);
        expect(single!.totalVolume).toBeCloseTo(100);
    });

    it('空区间 / 无成交量返回 null；注册表包含 volume_profile ✓', async () => {
        const { buildVolumeProfile } =
            await import('../src/volume-profile/volume-profile');
        expect(buildVolumeProfile([
            { time: 1, open: 1, high: 2, low: 1, close: 2, volume: 0 },
        ], 1, 1)).toBeNull();
        expect(buildVolumeProfile([], 1, 2)).toBeNull();
        const registry = await import('../src/drawing/tool-registry');
        const def = registry.DRAWING_TOOLS.find((item) =>
            item.id === 'volume_profile');
        expect(def).toBeTruthy();
        expect(def!.category).toBe('volume');
        expect(registry.DRAWING_TYPE_LABELS.VolumeProfile).toBe('成交量分布');
        expect(registry.DRAWING_BUILDERS.VolumeProfile).toBeTruthy();
        expect(registry.DRAWING_TOOLBAR_GROUPS.map((g) => g.id)).toEqual([
            'lines', 'channels', 'fib_gann', 'geometry', 'patterns',
            'measurement_position', 'annotation', 'volume',
        ]);
        expect(registry.DRAWING_TOOLBAR_GROUPS.find((g) => g.id === 'volume')!
            .defaultTool).toBe('volume_profile');
    });
});

class FakeSeries {
    opts = () => ({ priceScaleId: 'right', visible: true });
    primitives: unknown[] = [];
    attachPrimitive(primitive: any): void {
        this.primitives.push(primitive);
        primitive.attached?.({
            chart: {} as never, series: this as never,
            requestUpdate: () => undefined,
        });
    }
    detachPrimitive(primitive: any): void {
        const at = this.primitives.indexOf(primitive);
        if (at >= 0) this.primitives.splice(at, 1);
        primitive.detached?.();
    }
    subscribeDataChanged(): void { /* noop */ }
    getPane() { return { paneIndex: () => 0 }; }
    priceToCoordinate(price: number): number { return 400 - price * 10; }
    coordinateToPrice(y: number): number { return (400 - y) / 10; }
    data() {
        return [
            { time: 1, open: 10, high: 12, low: 8, close: 11 },
            { time: 2, open: 11, high: 14, low: 10, close: 10 },
        ];
    }
}

describe('Talyx 风格画线工具栏：分类按钮 + 图标 / 标记保留', () => {
    beforeEach(() => {
        installDom();
        (globalThis as any).window.handlerInFocus = 'tb';
        (globalThis as any).window.setCursor = () => undefined;
    });

    it('每个分类一个按钮（带小箭头）；点箭头弹出组内工具；图标/标记按钮保留 ✓', async () => {
        const { ToolBox } = await import('../src/general/toolbox');
        const { VolumeProfile } =
            await import('../src/volume-profile/volume-profile');
        const source = {
            chart: {
                timeScale: () => ({ logicalToCoordinate: () => 10 }),
            } as never,
            wrapper: new StubElement('div') as never,
            addClickListener: () => undefined,
            addCrosshairListener: () => undefined,
        };
        const box = new ToolBox('tb', source as never,
            new FakeSeries() as never, []);
        const groups = box.div.querySelectorAll('.toolbox-group');
        expect(groups).toHaveLength(9); // 十字光标组 + 8 个工具分类
        // 十字光标 + 8 个分类按钮（设置按钮已删除）
        const buttons = box.div.querySelectorAll('.toolbox-button');
        expect(buttons.length).toBe(9);
        expect(box.div.querySelector('.toolbox-more')).toBeNull();
        const volumeGroup = groups.find((g) =>
            (g as any).dataset?.group === 'volume');
        expect(volumeGroup).toBeTruthy();
        // 主按钮显示成交量分布图标；箭头按钮存在
        const main = volumeGroup!.querySelector('.toolbox-group-main')!;
        expect(main.innerHTML).toContain('<svg');
        expect(main.title).toContain('成交量分布');
        const more = volumeGroup!.querySelector('.toolbox-group-more')!;
        expect(more.innerHTML).toContain('m9 6 6 6-6 6');
        more.click();
        const menu = (globalThis as any).document.body
            .querySelector('.drawing-group-menu');
        expect(menu).toBeTruthy();
        const item = menu!.querySelector('.drawing-group-item');
        expect(item!.innerHTML).toContain('成交量分布');
        item!.click();
        const active = (box as any).activeIcon;
        expect(active).toBeTruthy();
        expect(active.type).toBe(VolumeProfile);
        expect(main.classList.contains('active-toolbox-button')).toBe(true);
        // 再点主按钮 = 取消工具，回到十字光标（光标不显示选中态）
        main.click();
        expect((box as any).activeIcon).toBeNull();
        expect((box as any).cursorButton.classList
            .contains('active-toolbox-button')).toBe(false);
    });

    it('十字光标的右侧箭头展开 5 种鼠标十字线样式 ✓', async () => {
        const { ToolBox } = await import('../src/general/toolbox');
        const source = {
            chart: {
                timeScale: () => ({ logicalToCoordinate: () => 10 }),
            } as never,
            wrapper: new StubElement('div') as never,
            addClickListener: () => undefined,
            addCrosshairListener: () => undefined,
        };
        const box = new ToolBox('tb', source as never,
            new FakeSeries() as never, []);
        const cursorGroup = box.div.querySelector('.toolbox-cursor-group')!;
        const cursorMore = cursorGroup.querySelector('.toolbox-group-more')!;
        expect(cursorMore.innerHTML).toContain('m9 6 6 6-6 6');
        cursorMore.click();
        const menu = (globalThis as any).document.body
            .querySelector('.drawing-crosshair-menu');
        expect(menu).toBeTruthy();
        const items = menu!.querySelectorAll('.drawing-crosshair-item');
        expect(items).toHaveLength(5);
        expect(items[1].innerHTML).toContain('TradingView 紫色宽线');
        let picked = '';
        box.onCrosshairChange = (value: string) => { picked = value; };
        items[1].click();
        expect(picked).toBe('tradingview');
    });

    it('点主按钮启动该分类上次工具；顶部十字光标可取消 ✓', async () => {
        const { ToolBox } = await import('../src/general/toolbox');
        const source = {
            chart: {
                timeScale: () => ({ logicalToCoordinate: () => 10 }),
            } as never,
            wrapper: new StubElement('div') as never,
            addClickListener: () => undefined,
            addCrosshairListener: () => undefined,
        };
        const box = new ToolBox('tb', source as never,
            new FakeSeries() as never, []);
        const groups = box.div.querySelectorAll('.toolbox-group');
        const lines = groups.find((g) =>
            (g as any).dataset?.group === 'lines')!;
        const main = lines.querySelector('.toolbox-group-main')!;
        main.click();
        expect((box as any).activeIcon.type.name).toBe('TrendLine');
        const cursor = box.div.querySelector('.toolbox-cursor')!;
        cursor.click();
        expect((box as any).activeIcon).toBeNull();
        expect(box.drawingCount()).toBe(0);
    });
});
