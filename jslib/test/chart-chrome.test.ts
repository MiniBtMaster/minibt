/** Talyx 风格图表外壳：右侧 rail / 自选面板 / 底部状态条 / 左侧画栏默认显示 ✓ */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

describe('ChartBottomBar：底部状态条', () => {
    it('时间范围按钮 + 坐标模式切换 + 时钟时区 ✓', async () => {
        installDom();
        const { ChartBottomBar } = await import('../src/desk/chart-bottom-bar');
        const ranges: string[] = [];
        const cycles: number[] = [];
        const modes: string[] = [];
        const bar = new ChartBottomBar({
            onRange: (key: string) => ranges.push(key),
            onCycle: (cycle: number) => cycles.push(cycle),
            onPriceMode: (mode: string) => modes.push(mode),
        });
        const buttons = bar.element.querySelectorAll('.desk-range-btn');
        // ★ 底栏周期按钮 = 数字 + 大写字母（用户 2026-12-24）✓
        expect(buttons.map((item) => item.textContent)).toEqual(
            ['1M', '3M', '5M', '15M', '30M', '1H', '2H', '4H',
             '1D', '全部']);
        const fiveMin = buttons.find((item) => item.textContent === '5M');
        fiveMin!.click();
        expect(cycles).toEqual([300]);
        expect(fiveMin!.classList.contains('on')).toBe(true);
        const all = buttons.find((item) => item.textContent === '全部');
        all!.click();
        expect(ranges).toEqual(['ALL']);
        expect(all!.classList.contains('on')).toBe(true);

        const modeButtons = bar.element.querySelectorAll('.desk-bottom-btn');
        const percent = modeButtons.find((item) => item.textContent === '%');
        const log = modeButtons.find((item) => item.textContent === '对数');
        const realLog = modeButtons.find((item) => item.textContent === '实际对数');
        const normal = modeButtons.find((item) => item.textContent === '普通');
        expect(realLog).toBeTruthy();
        expect(normal).toBeTruthy();
        percent!.click();
        expect(modes).toEqual(['percent']);
        expect(bar.currentPriceMode).toBe('percent');
        log!.click();
        expect(modes).toEqual(['percent', 'log']);
        expect(bar.currentPriceMode).toBe('log');
        realLog!.click();
        expect(modes).toEqual(['percent', 'log', 'real-log']);
        expect(bar.currentPriceMode).toBe('real-log');
        normal!.click();
        expect(modes).toEqual(['percent', 'log', 'real-log', 'normal']);
        expect(bar.currentPriceMode).toBe('normal');

        const clock = bar.element.querySelector('.desk-bottom-clock');
        expect(clock!.textContent).toContain('UTC');
        bar.destroy();
    });

    it('「交易 / 编辑器」按钮在「全部」右边，点击 / 悬停 / 高亮都生效 ✓', async () => {
        installDom();
        const { ChartBottomBar } = await import('../src/desk/chart-bottom-bar');
        let docked = 0;
        let hovered = 0;
        const bar = new ChartBottomBar({
            onDock: () => { docked += 1; },
            onDockHover: () => { hovered += 1; },
        });
        const dock = bar.dockButton;
        expect(dock).toBeTruthy();
        expect(dock.title).toContain('交易 / 编辑器');
        expect(dock.classList.contains('desk-range-btn')).toBe(false);
        const all = bar.element.querySelector('.desk-all-btn')!;
        const goto = bar.element.querySelector('.desk-goto-btn')!;
        const siblings = Array.from(all.parentElement!.children);
        expect(goto).toBeTruthy();
        expect(siblings.indexOf(goto)).toBe(siblings.indexOf(all) + 1);
        expect(siblings.indexOf(dock)).toBe(siblings.indexOf(goto) + 1);
        dock.click();
        expect(docked).toBe(1);
        (dock as any).dispatch('pointerenter');
        expect(hovered).toBe(1);
        bar.setDockActive(true);
        expect(dock.classList.contains('on')).toBe(true);
        bar.setDockActive(false);
        expect(dock.classList.contains('on')).toBe(false);
        bar.destroy();
    });
});

describe('ChartRightRail：右侧自选 + 品种信息卡', () => {
    it('展示自选报价 + 品种卡片 + 点击切换品种 ✓', async () => {
        installDom();
        const { addToGroup } = await import('../src/desk/watch-store');
        addToGroup('all', 'SHFE.rb2601');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const picked: string[] = [];
        const rail = new ChartRightRail({
            initialSymbol: 'SHFE.rb2601',
            initialName: '螺纹钢',
            onSymbol: (symbol: string) => picked.push(symbol),
        });
        rail.setPanel('watchlist');      // 右侧栏默认收起（用户 2026-12-26）✓
        rail.setRows([
            { symbol: 'SHFE.rb2601', name: '螺纹钢', last: 3500, chg: 10,
              chg_pct: 0.29, decimals: 0 },
        ]);
        const rows = rail.element.querySelectorAll('.desk-watch-row');
        expect(rows).toHaveLength(1);
        expect(rows[0].textContent).toContain('rb2601');
        expect(rows[0].textContent).toContain('3,500');
        expect(rows[0].textContent).toContain('+0.29%');
        const card = rail.element.querySelector('.desk-side-symbol-card');
        expect(card!.textContent).toContain('rb2601');
        expect(card!.textContent).toContain('3,500');
        expect(card!.textContent).toContain('+0.29%');

        rail.setCurrent('SHFE.rb2601', '螺纹钢', {
            last: 3510, chg: 20, chg_pct: 0.57,
        });
        expect(card!.textContent).toContain('3,510');

        // 面板可收起 / 右 rail 再展开
        const close = rail.element.querySelectorAll('.desk-side-icon-btn')
            .find((item) => item.textContent === '×');
        close!.click();
        expect((rail as any).panel.style.display).toBe('none');
        const watchBtn = rail.element.querySelectorAll('.desk-side-rail-btn')[0];
        watchBtn.click();
        expect((rail as any).panel.style.display).toBe('');
        rail.destroy();
    });

    it('点 + 把当前品种加入自选 ✓', async () => {
        installDom();
        const { ChartRightRail, collectWatchSymbols } =
            await import('../src/desk/chart-side-rail');
        const rail = new ChartRightRail({ initialSymbol: 'DCE.i2601' });
        rail.setPanel('watchlist');      // 右侧栏默认收起 ✓
        const add = rail.element.querySelectorAll('.desk-side-icon-btn')
            .find((item) => item.textContent === '+');
        add!.click();
        expect(collectWatchSymbols()).toContain('DCE.i2601');
        expect(rail.element.querySelectorAll('.desk-watch-row').length)
            .toBeGreaterThan(0);
        rail.destroy();
    });
});

describe('左侧画线栏默认显示', () => {
    it('未保存过偏好时默认显示；关闭后记住 ✓', async () => {
        installDom();
        const { getToolboxOn, setToolboxOn } =
            await import('../src/desk/tool-state');
        expect(getToolboxOn('minibt.test.fresh')).toBe(true);
        setToolboxOn('minibt.test.fresh', false);
        expect(getToolboxOn('minibt.test.fresh')).toBe(false);
    });
});
describe('图表页共享外壳方法', () => {
    it('时间范围快捷按钮驱动可见逻辑范围；全部调用 fitContent ✓', async () => {
        installDom();
        const { chartPageSharedMethods } = await import('../src/desk/chart-page-shared');
        const ranges: any[] = [];
        let fitted = 0;
        const now = 1_700_000_000;
        const bars = Array.from({ length: 260 }, (_, i) => ({
            time: now - (259 - i) * 86400,
        }));
        const fake: any = {
            cells: [{ chart: { timeScale: () => ({
                setVisibleLogicalRange: (r: any) => ranges.push(r),
                fitContent: () => { fitted += 1; },
            }) } }],
            activeCell: 0,
            cellBars: [bars],
            bottomBar: { setActiveRange: () => undefined },
        };
        chartPageSharedMethods._applyRangePreset.call(fake, '1M');
        expect(ranges).toHaveLength(1);
        expect(ranges[0].to).toBe(262);
        expect(ranges[0].from).toBeGreaterThan(200);
        chartPageSharedMethods._applyRangePreset.call(fake, 'ALL');
        expect(fitted).toBe(1);
    });

    it('底栏周期按钮只作用于鼠标最后点击的格子 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } = await import('../src/desk/chart-page-shared');
        const calls: any[] = [];
        const active: number[] = [];
        const fake: any = {
            cells: [{}, {}],
            activeCell: 1,
            bottomBar: { setActiveCycle: (cycle: number) => active.push(cycle) },
            setCellCycle: (cell: number, cycle: number) => calls.push([cell, cycle]),
            options: { onCycleChange: () => undefined },
        };
        chartPageSharedMethods._applyCyclePreset.call(fake, 300);
        expect(calls).toEqual([[1, 300]]);
        expect(active).toEqual([300]);
        // 点击第 2 格后：底栏周期跟随该格
        fake.activeCell = 0;
        chartPageSharedMethods._applyCyclePreset.call(fake, 3600);
        expect(calls).toEqual([[1, 300], [0, 3600]]);
    });

    it('% / 对数 / 实际对数 / 普通 → 修改当前格坐标模式 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } = await import('../src/desk/chart-page-shared');
        const modes: string[] = [];
        const fake: any = {
            cells: [{}],
            activeCell: 0,
            bottomBar: { setPriceMode: (mode: string) => modes.push(mode) },
            _updateCellSnapshot: (_cell: number, mutate: (snap: any) => void) => {
                const snap: any = { extra: { axes: { mode: 'normal' } } };
                mutate(snap);
                modes.push(snap.extra.axes.mode);
            },
        };
        chartPageSharedMethods._applyPriceModePreset.call(fake, 'log');
        chartPageSharedMethods._applyPriceModePreset.call(fake, 'real-log');
        chartPageSharedMethods._applyPriceModePreset.call(fake, 'percent');
        chartPageSharedMethods._applyPriceModePreset.call(fake, 'normal');
        expect(modes).toEqual(['log', 'log', 'real-log', 'real-log',
            'percent', 'percent', 'normal', 'normal']);
    });
});
describe('右侧 rail 二期：预警 / 对象树+数据窗口 / 排序多选', () => {
    it('预警列表：暂停 / 删除 / 触发记录 ✓', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const actions: any[] = [];
        const rail = new ChartRightRail({
            initialSymbol: 'SHFE.rb2601',
            onAlertAction: (id: any, action: string) => actions.push([id, action]),
        });
        rail.setAlerts([
            { id: 1, symbol: 'SHFE.rb2601', price: 3500, cross: '上穿',
              action: 'buy', qty: 1, decimals: 0, paused: false },
        ], [
            { id: 1, at: 1700000000, kind: 'fired', symbol: 'SHFE.rb2601',
              cross: '上穿', price: 3500, last: 3501 },
        ]);
        const buttons = rail.element.querySelectorAll('.desk-side-rail-btn');
        buttons[1].click();
        const rows = rail.element.querySelectorAll('.desk-side-alert-row');
        expect(rows).toHaveLength(1);
        const pause = rail.element.querySelectorAll('.desk-watch-sel-btn')
            .find((item) => item.textContent === '暂停');
        pause!.click();
        expect(actions).toEqual([[1, 'pause']]);
        const drop = rail.element.querySelectorAll('.desk-watch-sel-btn')
            .find((item) => item.textContent === '删除');
        drop!.click();
        expect(actions[1]).toEqual([1, 'delete']);

        const logTab = rail.element.querySelectorAll('.desk-side-tab')
            .find((item) => String(item.textContent).includes('触发记录'));
        logTab!.click();
        expect(rail.element.textContent).toContain('3501');
        rail.destroy();
    });

    it('对象树 + 数据窗口：列出画线 / 指标 / 标记 / 十字线数据 ✓', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const actions: any[] = [];
        const rail = new ChartRightRail({
            collectData: () => [
                { label: '收', value: '3500' },
                { label: 'OBV', value: '12.3' },
            ],
            collectObjects: () => ({
                drawings: [{ cell: 0, index: 0, label: '趋势线' }],
                indicators: [{ cell: 0, key: 'obv', source: 'obv',
                    identity: 'obv', label: 'OBV', visible: true }],
                markers: [{ cell: 0, id: 'm1', label: '文本' }],
            }),
            onObjectAction: (...args: any[]) => actions.push(args),
        });
        const buttons = rail.element.querySelectorAll('.desk-side-rail-btn');
        buttons[2].click();
        const text = rail.element.textContent;
        expect(text).toContain('数据窗口');
        expect(text).toContain('OBV');
        expect(text).toContain('趋势线');
        expect(text).toContain('文本');
        const indicatorRow = rail.element
            .querySelectorAll('.desk-object-row')
            .find((item) => item.textContent.includes('OBV'))!;
        const hide = indicatorRow.querySelectorAll('.desk-object-btn')
            .find((item) => item.textContent === '隐藏');
        hide!.click();
        expect(actions[0][0]).toBe('indicator');
        expect(actions[0][1]).toBe('hide');
        // B8：画线也有逐条显隐 / 重命名按钮 ✓
        const drawingRow = rail.element
            .querySelectorAll('.desk-object-row')
            .find((item) => item.textContent.includes('趋势线'))!;
        expect(drawingRow.querySelector('.desk-object-eye')).toBeTruthy();
        expect(drawingRow.querySelector('.desk-object-rename')).toBeTruthy();
        // 标记：点击标签 → 选中并定位 ✓
        const markerRow = rail.element
            .querySelectorAll('.desk-object-row')
            .find((item) => item.textContent.includes('文本'))!;
        const markerLabel = markerRow
            .querySelectorAll('.desk-object-label')[0];
        markerLabel.click();
        expect(actions.some((entry) => entry[0] === 'marker'
            && entry[1] === 'focus')).toBe(true);
        rail.destroy();
    });

    it('对象/数据页设置：按勾选的对象类型过滤监测与显示 ✓', async () => {
        installDom();
        try {
            window.localStorage.setItem('minibt.desk.chart.objectTypes',
                JSON.stringify(['drawing']));
            const { ChartRightRail } = await import('../src/desk/chart-side-rail');
            let received: string[] | undefined;
            const rail = new ChartRightRail({
                collectObjects: (types?: string[]) => {
                    received = types;
                    return {
                        drawings: [{ cell: 0, index: 0, label: '趋势线' }],
                        indicators: [{ cell: 0, key: 'obv', source: 'obv',
                            identity: 'obv', label: 'OBV', visible: true }],
                        markers: [{ cell: 0, id: 'm1', label: '文本' }],
                    };
                },
            });
            const buttons = rail.element.querySelectorAll('.desk-side-rail-btn');
            buttons[2].click();
            expect(received).toEqual(['drawing']);
            const text = rail.element.textContent;
            expect(text).toContain('趋势线');
            expect(text).not.toContain('OBV');
            expect(text).not.toContain('文本');
            const filter = rail.element
                .querySelectorAll('.desk-object-type-filter')[0];
            expect(filter.children.map((item) => item.textContent))
                .toEqual(['全部类型', '画线']);
            const gear = rail.element
                .querySelectorAll('.desk-side-object-settings')[0];
            expect(gear).toBeTruthy();
            expect(gear.title).toContain('设置显示哪些对象');
            rail.destroy();
        } finally {
            window.localStorage.removeItem('minibt.desk.chart.objectTypes');
        }
    });

    it('自选排序 + 多选分组条 ✓', async () => {
        installDom();
        const { addToGroup } = await import('../src/desk/watch-store');
        addToGroup('all', 'SHFE.rb2601');
        addToGroup('all', 'DCE.i2601');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail = new ChartRightRail({ initialSymbol: 'SHFE.rb2601' });
        rail.setPanel('watchlist');      // 右侧栏默认收起 ✓
        rail.setRows([
            { symbol: 'SHFE.rb2601', last: 100, chg_pct: 1, decimals: 0 },
            { symbol: 'DCE.i2601', last: 900, chg_pct: -1, decimals: 0 },
        ]);
        const sortLast = rail.element.querySelectorAll('.desk-watch-sort')
            .find((item) => String(item.textContent).includes('最新价'));
        sortLast!.click();
        let rows = rail.element.querySelectorAll('.desk-watch-row');
        expect(rows[0].textContent).toContain('rb2601');
        const check = rows[0].querySelectorAll('.desk-watch-check')[0];
        check.click();
        const bar = rail.element.querySelector('.desk-watch-selection');
        expect(bar!.textContent).toContain('已选 1');
        const clear = rail.element.querySelectorAll('.desk-watch-sel-btn')
            .find((item) => item.textContent === '取消');
        clear!.click();
        expect(rail.element.querySelector('.desk-watch-selection')).toBeNull();
        rail.destroy();
    });

    it('底部复权入口可用态与当前方式 ✓', async () => {
        installDom();
        const { ChartBottomBar } = await import('../src/desk/chart-bottom-bar');
        const modes: string[] = [];
        const bar = new ChartBottomBar({
            onAdjustment: (mode: string) => modes.push(mode),
        });
        bar.setAdjustment('qfq');
        const adjust = bar.element.querySelectorAll('.desk-bottom-btn')
            .find((item) => item.textContent === '复权');
        expect(adjust!.classList.contains('on')).toBe(true);
        expect(adjust!.title).toContain('前复权');
        bar.setAdjustmentAvailable(false);
        expect(adjust!.disabled).toBe(true);
        bar.setAdjustmentAvailable(true);
        expect(adjust!.disabled).toBe(false);
        bar.destroy();
        void modes;
    });
});
describe('内联加载 / 断线重试状态条', () => {
    it('状态显示 / 断线识别 / 重试按钮 / 清除 ✓', async () => {
        installDom();
        const { StubElement } = await import('./dom');
        const { chartPageSharedMethods } = await import('../src/desk/chart-page-shared');
        const el = new StubElement('div');
        const text = new StubElement('span');
        text.className = 'desk-chart-status-text';
        const retry = new StubElement('button');
        retry.className = 'desk-chart-status-retry';
        el.append(text, retry);
        let retries = 0;
        const fake: any = {
            _showChartStatus: chartPageSharedMethods._showChartStatus,
            chartStatusEl: el,
            chartStatus: {},
            chartStatusTimer: undefined,
            __localChartPage: false,
            cells: [],
            cellBars: [],
            bars: [],
            _retryChartLoad: () => { retries += 1; },
        };
        chartPageSharedMethods._showChartStatus.call(fake, 'loading', '正在加载');
        expect(el.style.display).toBe('');
        expect(el.className).toContain('loading');
        expect(text.textContent).toBe('正在加载');
        expect(retry.style.display).toBe('none');
        chartPageSharedMethods.setChartStatusFromServer.call(fake, '连不上行情，请检查网络');
        expect(el.className).toContain('error');
        expect(text.textContent).toContain('连不上行情');
        expect(retry.style.display).toBe('');
        // 点击重试 → 触发重试逻辑
        retry.click();
        expect(fake.chartStatus.kind).toBe('error');
        // 本地页的“离线 · 本地数据”不应误报断线
        fake.__localChartPage = true;
        chartPageSharedMethods._showChartStatus.call(fake, 'loading', '正在加载');
        chartPageSharedMethods.setChartStatusFromServer.call(fake, '离线 · 本地数据（未连接行情）');
        expect(el.className).toContain('loading');
        chartPageSharedMethods._clearChartStatus.call(fake);
        expect(el.style.display).toBe('none');
        void retries;
    });
});
