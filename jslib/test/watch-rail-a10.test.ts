/** A10：自选分组 sparkline / 大列表管理 / 批量预警周期 ✓ */
import { describe, expect, it } from 'vitest';
import { StubElement, installDom } from './dom';

describe('ChartRightRail A10 watch details', () => {
    it('renders sparkline and includes local favorites in collected symbols', async () => {
        const stub = installDom();
        const { ChartRightRail, collectWatchSymbols } =
            await import('../src/desk/chart-side-rail');
        const { addLocalFavorite } = await import('../src/desk/watch-store');
        addLocalFavorite('SHFE.rb2610');
        const rail = new ChartRightRail({
            local: true,
            onRefresh: () => { /* noop */ },
        });
        rail.setPanel('watchlist');      // 右侧栏默认收起（用户 2026-12-26）✓
        rail.setRows([{
            symbol: 'SHFE.rb2610', last: 3600, chg_pct: 1.5,
            spark: [1, 2, 3, 4, 5],
        }]);
        const spark = rail.element.querySelector('.desk-watch-spark');
        expect(spark).toBeTruthy();
        expect(spark!.innerHTML).toContain('<svg');
        expect(spark!.innerHTML).toContain('<path');
        expect(collectWatchSymbols()).toContain('SHFE.rb2610');
        // 本地收藏分组排在最前面 ✓
        const sections = rail.element.querySelectorAll('.desk-watch-section');
        expect(sections.length).toBeGreaterThan(0);
        expect(sections[0].dataset.group).toBe('localFavorites');
        rail.destroy();
        void stub;
    });

    it('batch alert dialog sends selected cycle (default 60)', async () => {
        const stub = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        let captured: { symbols: string[]; payload: Record<string, unknown> } | null = null;
        const rail = new ChartRightRail({
            onBatchAlert: (symbols, payload) => {
                captured = { symbols, payload };
            },
        });
        (rail as any)._openBatchAlertDialog(['SHFE.rb2610', 'DCE.a']);
        const cycle = stub.body.querySelector('.desk-batch-alert-cycle');
        expect(cycle).toBeTruthy();
        expect(cycle!.value).toBe('60');
        cycle!.value = '300';
        const submit = stub.body.querySelector('.desk-batch-alert-submit');
        expect(submit).toBeTruthy();
        submit!.click();
        expect(captured).toBeTruthy();
        expect(captured!.payload.cycle).toBe(300);
        expect(captured!.symbols).toEqual(['SHFE.rb2610', 'DCE.a']);
        rail.destroy();
    });

    it('batch alert template applies rule and saves template', async () => {
        const stub = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        let captured: { symbols: string[]; payload: Record<string, unknown> } | null = null;
        const templateCalls: Array<[string, Record<string, unknown>]> = [];
        const rail = new ChartRightRail({
            onBatchAlert: (symbols, payload) => {
                captured = { symbols, payload };
            },
            onAlertTemplate: (action, payload) => {
                templateCalls.push([action, payload]);
            },
        });
        rail.setAlertTemplates([{
            name: '突破模板',
            rule: {
                cycle: 300, cross: '下穿', offset_pct: 2,
                action: 'sell', qty: 2, message: '突破',
                notify_channels: ['desktop'],
            },
        }]);
        (rail as any)._openBatchAlertDialog(['A', 'B']);
        const template = stub.body.querySelector('.desk-batch-alert-template');
        expect(template).toBeTruthy();
        template!.value = '突破模板';
        template!.dispatch('change');
        expect(stub.body.querySelector('.desk-batch-alert-cycle')!.value).toBe('300');
        expect(stub.body.querySelector('.desk-batch-alert-cross')!.value).toBe('下穿');
        expect(stub.body.querySelector('.desk-batch-alert-offset')!.value).toBe('2');
        expect(stub.body.querySelector('.desk-batch-alert-action')!.value).toBe('sell');
        expect(stub.body.querySelector('.desk-batch-alert-qty')!.value).toBe('2');
        expect(stub.body.querySelector('.desk-batch-alert-message')!.value).toBe('突破');
        expect(stub.body.querySelector('.desk-batch-alert-channel-sound')!.checked).toBe(false);
        expect(stub.body.querySelector('.desk-batch-alert-channel-desktop')!.checked).toBe(true);
        expect(stub.body.querySelector('.desk-batch-alert-channel-ops')!.checked).toBe(false);
        expect(stub.body.querySelector('.desk-batch-alert-template-name')!.value).toBe('突破模板');
        stub.body.querySelector('.desk-batch-alert-template-save')!.click();
        expect(templateCalls[0][0]).toBe('save');
        expect(templateCalls[0][1]).toMatchObject({
            name: '突破模板',
            rule: { cycle: 300, cross: '下穿', offset_pct: 2,
                    action: 'sell', qty: 2, message: '突破',
                    notify_channels: ['desktop'] },
        });
        stub.body.querySelector('.desk-batch-alert-template-delete')!.click();
        expect(templateCalls[1][0]).toBe('delete');
        expect(templateCalls[1][1]).toMatchObject({ name: '突破模板' });
        expect((rail as any).alertTemplates).toEqual([]);
        stub.body.querySelector('.desk-batch-alert-submit')!.click();
        expect(captured!.symbols).toEqual(['A', 'B']);
        expect(captured!.payload).toMatchObject({
            cycle: 300, cross: '下穿', offset_pct: 2,
            action: 'sell', qty: 2, message: '突破',
            notify_channels: ['desktop'],
        });
        rail.destroy();
    });

    it('batch alert template default / export / import', async () => {
        const stub = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const templateCalls: Array<[string, Record<string, unknown>]> = [];
        const rail = new ChartRightRail({
            onAlertTemplate: (action, payload) => {
                templateCalls.push([action, payload]);
            },
        });
        rail.setAlertTemplates([{
            name: '突破模板', rule: { cycle: 300 }, default: true,
        }]);
        (rail as any)._openBatchAlertDialog(['A']);
        const template = stub.body.querySelector('.desk-batch-alert-template');
        expect(template).toBeTruthy();
        expect(template!.children.map((child) => child.textContent).join('|'))
            .toContain('突破模板（默认）');
        template!.value = '突破模板';
        template!.dispatch('change');
        stub.body.querySelector('.desk-batch-alert-template-default')!.click();
        expect(templateCalls[0][0]).toBe('default');
        expect(templateCalls[0][1]).toMatchObject({ name: '突破模板' });
        stub.body.querySelector('.desk-batch-alert-template-export')!.click();
        const file = stub.body.querySelector('.desk-batch-alert-template-file');
        expect(file).toBeTruthy();
        (file as any).files = [{
            text: async () => JSON.stringify({
                templates: [
                    { name: '新模板', rule: { cycle: 120 }, default: true },
                ],
            }),
        }];
        file!.dispatch('change');
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(templateCalls[1][0]).toBe('import');
        expect(templateCalls[1][1]).toMatchObject({
            items: [{ name: '新模板', rule: { cycle: 120 }, default: true }],
            replace: false,
        });
        const rows = (rail as any).alertTemplates as Array<Record<string, unknown>>;
        expect(rows.some((row) => String(row.name) === '新模板'
            && row.default === true)).toBe(true);
        expect(rows.some((row) => String(row.name) === '突破模板')).toBe(true);
        // 覆盖全部导入：勾选「覆盖全部」后旧模板被替换
        const replace = stub.body.querySelector(
            '.desk-batch-alert-template-replace');
        expect(replace).toBeTruthy();
        replace!.checked = true;
        (file as any).files = [{
            text: async () => JSON.stringify({
                templates: [{ name: '唯一模板', rule: { cycle: 60 } }],
            }),
        }];
        file!.dispatch('change');
        await new Promise((resolve) => setTimeout(resolve, 0));
        expect(templateCalls[2][0]).toBe('import');
        expect(templateCalls[2][1]).toMatchObject({
            items: [{ name: '唯一模板', rule: { cycle: 60 } }],
            replace: true,
        });
        expect((rail as any).alertTemplates).toEqual([
            { name: '唯一模板', rule: { cycle: 60 } },
        ]);
        rail.destroy();
        void stub;
    });

    it('large group shows first 80 and expands up to 200', async () => {
        const stub = installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const { addLocalFavorite } = await import('../src/desk/watch-store');
        for (let index = 0; index < 85; index += 1) {
            addLocalFavorite(`SHFE.rb${String(index).padStart(4, '0')}`);
        }
        const rail = new ChartRightRail({ local: true });
        rail.setPanel('watchlist');      // 右侧栏默认收起 ✓
        let rows = rail.element
            .querySelectorAll('.desk-watch-section')[0]
            .querySelectorAll('.desk-watch-row');
        expect(rows.length).toBe(80);
        const more = rail.element.querySelector('.desk-watch-more');
        expect(more).toBeTruthy();
        expect(more!.textContent).toContain('显示全部（85）');
        more!.click();
        rows = rail.element
            .querySelectorAll('.desk-watch-section')[0]
            .querySelectorAll('.desk-watch-row');
        expect(rows.length).toBe(85);
        const collapse = rail.element.querySelector('.desk-watch-more');
        expect(collapse!.textContent).toContain('收起');
        rail.destroy();
        void stub;
    });
});
