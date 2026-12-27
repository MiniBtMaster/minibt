/** 图表三期：分组增强 / 预警二期 / 对象树偏好 / 面板宽度 / 自定义下单 / 本地复权 ✓ */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

describe('自选分组增强（watch-store）', () => {
    it('拖拽重排 / 批量加入移出 / 重命名 / 删除 ✓', async () => {
        installDom();
        const store = await import('../src/desk/watch-store');
        store.addToGroup('all', 'A');
        store.addToGroup('all', 'B');
        store.addToGroup('all', 'C');
        expect(store.groupSymbols('all')).toEqual(['C', 'B', 'A']);
        store.reorderGroup('all', ['A', 'C', 'B']);
        expect(store.groupSymbols('all')).toEqual(['A', 'C', 'B']);

        const group = store.createGroup('我的分组', ['A']);
        expect(group).toBeTruthy();
        store.addManyToGroup(group!.id, ['B', 'C']);
        expect(store.groupSymbols(group!.id).sort()).toEqual(['A', 'B', 'C']);
        expect(store.removeManyFromGroup(group!.id, ['A', 'B'])).toBe(2);
        expect(store.groupSymbols(group!.id)).toEqual(['C']);
        expect(store.renameGroup(group!.id, '改名分组')).toBe(true);
        expect(store.customGroups().find((g) => g.id === group!.id)!.label)
            .toBe('改名分组');
        store.deleteGroup(group!.id);
        expect(store.customGroups().some((g) => g.id === group!.id)).toBe(false);
    });
});

describe('ChartRightRail 三期：预警编辑 / 页签 / 声音 / 对象树偏好 / 宽度 / 批量', () => {
    it('预警面板：编辑 / 声音开关 / 页签持久化 ✓', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const edited: any[] = [];
        const prefs: any[] = [];
        const rail = new ChartRightRail({
            initialSymbol: 'SHFE.rb2601',
            onAlertEdit: (item: any) => edited.push(item),
            onAlertPrefs: (value: any) => prefs.push(value),
        });
        rail.setAlerts([{
            id: 7, symbol: 'SHFE.rb2601', price: 3500, cross: '上穿',
            action: 'buy', qty: 1, decimals: 0, repeat: true,
            repeat_interval: 300, repeat_count: 2,
        }], []);
        rail.element.querySelectorAll('.desk-side-rail-btn')[1].click();
        expect(rail.element.textContent).toContain('重复触发');
        const edit = rail.element.querySelectorAll('.desk-watch-sel-btn')
            .find((item) => item.textContent === '编辑');
        edit!.click();
        expect(edited[0].id).toBe(7);

        const sound = rail.element.querySelectorAll('.desk-watch-sel-btn')
            .find((item) => String(item.textContent).includes('声音'));
        sound!.click();
        expect(prefs[0].sound).toBe(false);
        expect(window.localStorage.getItem('minibt.desk.chart.alertSound'))
            .toBe('0');

        const logTab = rail.element.querySelectorAll('.desk-side-tab')
            .find((item) => String(item.textContent).includes('触发记录'));
        logTab!.click();
        expect(window.localStorage.getItem('minibt.desk.chart.alertTab'))
            .toBe('log');
        // 新实例沿用上次页签
        const again = new ChartRightRail({ initialSymbol: 'SHFE.rb2601' });
        if (again.panelName !== 'alerts') {
            again.element.querySelectorAll('.desk-side-rail-btn')[1].click();
        }
        expect(again.element.querySelectorAll('.desk-side-tab')
            .find((item) => item.className.split(/\s+/).includes('on'))!.textContent)
            .toContain('触发记录');
        again.destroy();
        rail.destroy();
    });

    it('对象树折叠 + 数据窗口列偏好持久化 ✓', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const make = () => new ChartRightRail({
            collectData: () => [
                { label: '时间', value: '14:30' },
                { label: '开', value: '100' },
                { label: 'OBV', value: '12.3' },
            ],
            collectObjects: () => ({
                drawings: [{ cell: 0, index: 0, label: '趋势线' }],
                indicators: [], markers: [],
            }),
        });
        const rail = make();
        rail.element.querySelectorAll('.desk-side-rail-btn')[2].click();
        const timeCol = rail.element.querySelectorAll('.desk-data-col-btn')
            .find((item) => item.textContent === '时间');
        timeCol!.click();
        expect(window.localStorage.getItem('minibt.desk.chart.dataColumns'))
            .toContain('time');
        expect(rail.element.textContent).not.toContain('14:30');
        const head = rail.element.querySelectorAll('.desk-object-head')
            .find((item) => String(item.textContent).includes('画线'));
        head!.click();
        expect(window.localStorage.getItem(
            'minibt.desk.chart.objectSections')).toContain('objects:drawing');
        expect(rail.element.textContent).toContain('▸ 画线');
        // 新实例读取偏好
        const again = make();
        if (again.panelName !== 'objects') {
            again.element.querySelectorAll('.desk-side-rail-btn')[2].click();
        }
        expect(again.element.textContent).not.toContain('14:30');
        expect(again.element.textContent).toContain('▸ 画线');
        again.destroy();
        rail.destroy();
    });

    it('右侧面板默认宽度足够放下自选四列，旧的 240px 宽度自动升级 ✓', async () => {
        installDom();
        window.localStorage.setItem('minibt.desk.chart.sideWidth', '240');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail = new ChartRightRail({});
        expect((rail as any).width).toBeGreaterThanOrEqual(300);
        expect((rail as any).panel.style.width).toBe(`${(rail as any).width}px`);
        rail.destroy();
    });

    it('多布局每格独立记住面板宽度 ✓', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail = new ChartRightRail({
            widthScope: () => 'chart:rb#0',
        });
        (rail as any).width = 360;
        rail.setScope('chart:rb#1');
        expect(window.localStorage.getItem(
            'minibt.desk.chart.sideWidth.chart%3Arb%230')).toBe('360');
        (rail as any).width = 300;
        rail.setScope('chart:rb#0');
        expect((rail as any).width).toBe(360);
        expect((rail as any).panel.style.width).toBe('360px');
        rail.destroy();
    });

    it('批量移出分组 + 批量预警弹窗 ✓', async () => {
        installDom();
        const store = await import('../src/desk/watch-store');
        const group = store.createGroup('批量组', ['A', 'B', 'C']);
        store.addToGroup('all', 'A');
        store.addToGroup('all', 'B');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const batches: any[] = [];
        const rail = new ChartRightRail({
            initialSymbol: 'A',
            onBatchAlert: (symbols: string[], payload: any) =>
                batches.push([symbols, payload]),
        });
        (rail as any).selected.add('A');
        (rail as any).selected.add('B');
        (rail as any)._removeSelected(group!.id);
        expect(store.groupSymbols(group!.id)).toEqual(['C']);

        rail.setRows([
            { symbol: 'A', last: 100, decimals: 2 },
            { symbol: 'B', last: 50, decimals: 2 },
        ]);
        (rail as any).selected.add('A');
        (rail as any).selected.add('B');
        // ★ 右侧栏默认收起（用户 2026-12-26）→ 测试自己点开「自选」✓
        rail.setPanel('watchlist');
        (rail as any)._renderPanel();
        const batchBtn = rail.element.querySelectorAll('.desk-watch-sel-btn')
            .find((item) => item.textContent === '批量预警');
        batchBtn!.click();
        const overlay = document.body.querySelector('.desk-batch-alert');
        expect(overlay).toBeTruthy();
        const offset = document.body.querySelector('.desk-batch-alert-offset');
        offset!.value = '2';
        document.body.querySelector('.desk-batch-alert-submit')!.click();
        expect(batches[0][0]).toEqual(['A', 'B']);
        expect(batches[0][1]).toMatchObject({
            cross: '上穿', offset_pct: 2, action: 'none', qty: 1,
        });
        rail.destroy();
    });

    it('账户页持仓 / 委托联动显示在品种卡 ✓', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        let opened = 0;
        const rail = new ChartRightRail({
            initialSymbol: 'SHFE.rb2601',
            onOpenAccount: () => { opened += 1; },
        });
        // ★ 右侧栏默认收起 → 品种卡在「自选」面板里，测试自己点开 ✓
        rail.setPanel('watchlist');
        rail.setAccount({
            labels: ['快期模拟'], index: 0,
            tables: {
                positions: { raw: [
                    { symbol: 'SHFE.rb2601', side: '多', volume: 2 },
                    { symbol: 'SHFE.rb2601', side: '空', volume: 1 },
                    { symbol: 'DCE.i2601', side: '多', volume: 4 },
                ] },
                orders: { raw: [
                    { symbol: 'SHFE.rb2601', order_id: '1' },
                    { symbol: 'DCE.i2601', order_id: '2' },
                ] },
            },
        }, 'SHFE.rb2601');
        const text = rail.element.textContent;
        expect(text).toContain('账户：快期模拟');
        expect(text).toContain('多 2 / 空 1');
        expect(text).toContain('委托 1');
        rail.element.querySelector('.desk-side-account')!.click();
        expect(opened).toBe(1);
        rail.destroy();
    });
});

describe('自选自定义下单弹窗（止损 / 止盈）', () => {
    it('校验止损止盈方向并提交订单 ✓', async () => {
        installDom();
        const { openWatchOrderDialog } =
            await import('../src/desk/watch-order-dialog');
        const orders: any[] = [];
        openWatchOrderDialog({
            symbol: 'SHFE.rb2601', name: '螺纹钢', side: 'buy',
            price: 100, referencePrice: 100, decimals: 0, qty: 2,
            onSubmit: (order: any) => orders.push(order),
        });
        const stop = document.body.querySelector('.desk-watch-order-stop')!;
        const take = document.body.querySelector('.desk-watch-order-take')!;
        stop.value = '120';
        take.value = '110';
        document.body.querySelector('.desk-watch-order-submit')!.click();
        expect(orders).toHaveLength(0);
        expect(stop.classList.contains('bad')).toBe(true);
        stop.value = '95';
        take.value = '110';
        document.body.querySelector('.desk-watch-order-submit')!.click();
        expect(orders).toEqual([{
            symbol: 'SHFE.rb2601', side: 'buy', qty: 2, price: 100,
            stopLoss: 95, takeProfit: 110,
        }]);
    });
});

describe('预警弹窗：修改回填 + 重复触发 ✓', () => {
    it('setAlert 回填并提交 repeat/index ✓', async () => {
        installDom();
        const { AlertDialog } = await import('../src/panels/alert-dialog');
        const dialog = new AlertDialog({ symbol: 'SHFE.rb2601', price: 100 });
        const created: any[] = [];
        dialog.onCreateCallback = (payload: any) => created.push(payload);
        dialog.setAlert({
            id: 3, symbol: 'SHFE.rb2601', price: 105, cross: '下穿',
            action: 'buy', qty: 4, message: '改价', repeat: true,
            repeat_interval: 300, expires_at: Date.now() / 1000 + 3600,
            line: true,
        });
        dialog.setEditing(true);
        dialog.element.querySelector('.pylc-al-btn.primary')!.click();
        expect(created).toHaveLength(1);
        expect(created[0]).toMatchObject({
            kind: 'price', price: 105, cross: '下穿', action: '买', qty: 4,
            message: '改价', repeat: true, repeat_interval: 300,
        });
        expect(created[0].expire).toBeGreaterThan(3500);
    });
});

describe('共享外壳三期：本地复权 / 批量预警', () => {
    it('本地复权命令带 local/name/page；无因子时提示 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const cmds: any[] = [];
        const toasts: any[] = [];
        const barModes: string[] = [];
        const fake: any = {
            __localChartPage: true,
            localName: 'demo',
            activeCell: 0,
            chartAdjust: 'none',
            bottomBar: {
                setAdjustment: (mode: string) => barModes.push(mode),
            },
            _localAdjustAvailable: () => true,
            setChartAdjust: chartPageSharedMethods.setChartAdjust,
            options: {
                pageId: 'local:1',
                onCommand: (cmd: string, payload: any) =>
                    cmds.push([cmd, payload]),
                onToast: (level: string, text: string) =>
                    toasts.push([level, text]),
            },
        };
        chartPageSharedMethods._applyAdjustmentPreset.call(fake, 'qfq');
        expect(cmds[0]).toEqual(['set_adjust', {
            mode: 'qfq', local: true, name: 'demo', page: 'local:1', cell: 0,
        }]);
        expect(barModes).toEqual(['qfq']);
        fake._localAdjustAvailable = () => false;
        chartPageSharedMethods._applyAdjustmentPreset.call(fake, 'hfq');
        expect(toasts[0][0]).toBe('warning');
        expect(barModes[barModes.length - 1]).toBe('qfq');
    });

    it('批量预警按最新价 ± 偏移生成 add_alert ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const cmds: any[] = [];
        const fake: any = {
            __localChartPage: false,
            activeCell: 0,
            watchRowMap: new Map([
                ['A', { last: 100, decimals: 2 }],
                ['B', { last: 200, decimals: 2 }],
            ]),
            options: {
                pageId: 'chart:test',
                onCommand: (cmd: string, payload: any) =>
                    cmds.push([cmd, payload]),
                onToast: () => undefined,
            },
        };
        chartPageSharedMethods._chromeBatchAlert.call(fake,
            ['A', 'B', 'NOQUOTE'],
            { cross: '下穿', offset_pct: 5, action: 'buy', qty: 2,
                message: '批量', notify_channels: ['sound', 'desktop'] });
        expect(cmds).toHaveLength(2);
        expect(cmds[0][0]).toBe('add_alert');
        expect(cmds[0][1].price).toBeCloseTo(95);
        expect(cmds[1][1].price).toBeCloseTo(190);
        expect(cmds[0][1]).toMatchObject({
            cross: '下穿', action: 'buy', qty: 2, message: '批量',
            notify_channels: ['sound', 'desktop'],
        });
    });

    it('本地批量预警应用模板规则（含重复提醒）✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        let saved = 0;
        let railAlerts = 0;
        let dialogItems = 0;
        let lines = 0;
        const toasts: any[] = [];
        const fake: any = {
            __localChartPage: true,
            activeCell: 0,
            localAlerts: [],
            localAlertSeq: 0,
            watchRowMap: new Map([
                ['A', { last: 100, decimals: 2 }],
                ['B', { last: 200, decimals: 3 }],
            ]),
            options: {
                pageId: 'local:1',
                onCommand: () => undefined,
                onToast: (level: string, text: string) =>
                    toasts.push([level, text]),
            },
            _saveLocalAlerts: () => { saved += 1; },
            _renderAlertLines: () => { lines += 1; },
            alertDialog: { setItems: () => { dialogItems += 1; } },
            sideRail: { setAlerts: () => { railAlerts += 1; } },
        };
        chartPageSharedMethods._chromeBatchAlert.call(fake,
            ['A', 'B'],
            { cycle: 300, cross: '下穿', offset_pct: 2, action: 'sell',
                qty: 3, message: '突破', repeat: true,
                repeat_interval: 120, notify_channels: ['desktop'] });
        expect(fake.localAlerts).toHaveLength(2);
        expect(fake.localAlerts[0]).toMatchObject({
            symbol: 'A', cycle: 300, cross: '下穿', action: 'sell',
            qty: 3, message: '突破', decimals: 2, repeat: true,
            repeat_interval: 120, notify_channels: ['desktop'],
        });
        expect(fake.localAlerts[0].price).toBeCloseTo(98);
        expect(fake.localAlerts[1].price).toBeCloseTo(196);
        expect(fake.localAlerts[1].decimals).toBe(3);
        expect(saved).toBe(2);
        expect(dialogItems).toBe(2);
        expect(railAlerts).toBe(2);
        expect(lines).toBe(2);
        expect(toasts[0][0]).toBe('success');
    });

    it('本地批量预警无报价时回退本地 CSV 最新收盘价 ✓', async () => {
        installDom();
        const { chartPageSharedMethods } =
            await import('../src/desk/chart-page-shared');
        const toasts: any[] = [];
        const fake: any = {
            __localChartPage: true,
            activeCell: 0,
            localAlerts: [],
            localAlertSeq: 0,
            localDecimals: 1,
            localName: '',
            localPrice: 0,
            cellSymbols: ['l2609_60', 'pp2609_60'],
            cellBars: [[{ close: 3500 }], [{ close: 8000 }]],
            localDataItems: [
                { name: 'l2609_60', key: 'l2609_60', symbol: 'DCE.l2609',
                    real_symbol: 'DCE.l2609', instrument_id: 'DCE.l2609',
                    instrument_aliases: ['l2609', 'l2609_60'] },
                { name: 'pp2609_60', key: 'pp2609_60', symbol: 'DCE.pp2609',
                    real_symbol: 'DCE.pp2609' },
            ],
            watchRowMap: new Map(),
            options: {
                pageId: 'local:1',
                onCommand: () => undefined,
                onToast: (level: string, text: string) =>
                    toasts.push([level, text]),
            },
            _saveLocalAlerts: () => undefined,
            _renderAlertLines: () => undefined,
            alertDialog: { setItems: () => undefined },
            sideRail: { setAlerts: () => undefined },
        };
        fake._localBatchAlertQuote = chartPageSharedMethods._localBatchAlertQuote;
        chartPageSharedMethods._chromeBatchAlert.call(fake,
            ['DCE.l2609', 'DCE.pp2609', 'NOPE'],
            { cross: '上穿', offset_pct: 2, action: 'none', qty: 1 });
        expect(fake.localAlerts).toHaveLength(2);
        expect(fake.localAlerts[0].symbol).toBe('DCE.l2609');
        expect(fake.localAlerts[0].price).toBeCloseTo(3570);
        expect(fake.localAlerts[0].decimals).toBe(1);
        expect(fake.localAlerts[1].symbol).toBe('DCE.pp2609');
        expect(fake.localAlerts[1].price).toBeCloseTo(8160);
        expect(toasts[0][0]).toBe('success');
        expect(toasts[0][1]).toContain('无报价已跳过');
    });
});
