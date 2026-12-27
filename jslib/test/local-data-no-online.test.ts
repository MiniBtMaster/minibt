/** 本地数据不进入在线行情订阅（最近打开 / 本地收藏 / 自选分组）✓ */
import { describe, expect, it } from 'vitest';
import { installDom } from './dom';

describe('local datasets skip online quote subscription', () => {
    it('classifies contract codes vs local CSV names', async () => {
        const { isOnlineContractCode, watchSourceOf, watchItemOf } =
            await import('../src/desk/watch-store');
        for (const symbol of ['SHFE.rb2601', 'DCE.pp2609', 'KQ.m@SHFE.rb',
            'SSE.600000', 'SHFE.local1']) {
            expect(isOnlineContractCode(symbol)).toBe(true);
            expect(watchSourceOf(symbol)).toBe('online');
            expect(watchItemOf(symbol)).toEqual({ symbol, source: 'online' });
        }
        for (const symbol of ['l2609_60', 'pp2609_60', 'test', 'L2609_60',
            'PP2701', '']) {
            expect(isOnlineContractCode(symbol)).toBe(false);
            expect(watchSourceOf(symbol)).toBe('local');
            expect(watchItemOf(symbol).source).toBe('local');
        }
    });

    it('repairs historical local names out of online favorites / groups', async () => {
        installDom();
        const store = await import('../src/desk/watch-store');
        store.applyState({
            favorites: ['SHFE.rb2610', 'l2609_60', 'PP2701'],
            groups: [{ id: 'g1', label: 'G',
                symbols: ['DCE.a', 'pp2609_60'] }],
            pins: { all: ['CZCE.c', 'test'] },
            localFavorites: ['existing_local'],
        });
        const scan = store.scanWatchLocalNames();
        expect(scan.total).toBe(4);
        expect(scan.names.slice().sort()).toEqual(
            ['PP2701', 'l2609_60', 'pp2609_60', 'test'].sort());
        expect(store.repairWatchLocalNames()).toBe(4);
        expect(store.favorites()).toEqual(['SHFE.rb2610']);
        expect(store.groupSymbols('g1')).toEqual(['DCE.a']);
        expect(store.pinnedSymbols('all')).toEqual(['CZCE.c']);
        expect(store.localFavorites()).toEqual(expect.arrayContaining([
            'l2609_60', 'PP2701', 'pp2609_60', 'test', 'existing_local',
        ]));
        expect(store.scanWatchLocalNames().total).toBe(0);
    });

    it('collectWatchSymbols drops local CSV names but keeps online contracts', async () => {
        installDom();
        const { addToGroup } = await import('../src/desk/watch-store');
        const { addLocalFavorite } = await import('../src/desk/watch-store');
        const { collectWatchSymbols } = await import('../src/desk/chart-side-rail');
        addLocalFavorite('SHFE.rb2610');
        addLocalFavorite('l2609_60');
        addToGroup('all', 'pp2609_60');
        addToGroup('all', 'DCE.v2701');
        const symbols = collectWatchSymbols();
        expect(symbols).toContain('SHFE.rb2610');
        expect(symbols).toContain('DCE.v2701');
        expect(symbols).not.toContain('l2609_60');
        expect(symbols).not.toContain('pp2609_60');
    });

    it('right rail prevents local CSV from entering online groups', async () => {
        installDom();
        const store = await import('../src/desk/watch-store');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const toasts: string[] = [];
        const rail = new ChartRightRail({
            local: true,
            onToast: (_level: string, text: string) => { toasts.push(text); },
        });
        (rail as any).selected.add('l2609_60');
        (rail as any).selected.add('SHFE.rb2610');
        (rail as any)._addSelected('all');
        expect(store.groupSymbols('all')).toEqual(['SHFE.rb2610']);
        expect(store.groupSymbols('all')).not.toContain('l2609_60');
        expect(store.localFavorites()).toContain('l2609_60');
        expect(toasts.some((text) => text.includes('本地收藏'))).toBe(true);

        // 拖拽本地 CSV 到在线分组 → 阻断并提示 ✓
        toasts.length = 0;
        (rail as any).dragState = { group: 'localFavorites', symbol: 'l2609_60' };
        (rail as any)._dropOnGroup('all', '');
        expect(store.groupSymbols('all')).not.toContain('l2609_60');
        expect(toasts.some((text) => text.includes('不能加入在线分组'))).toBe(true);

        // 新建自建分组：在线加入分组，本地归入本地收藏 ✓
        (globalThis as any).window.prompt = () => '混合组';
        (rail as any).selected.add('l2609_60');
        (rail as any).selected.add('DCE.a');
        (rail as any)._createGroupWithSelected();
        const mixed = store.customGroups().find((group) => group.label === '混合组');
        expect(mixed).toBeTruthy();
        expect(mixed!.symbols).toContain('DCE.a');
        expect(mixed!.symbols).not.toContain('l2609_60');
        expect(store.localFavorites()).toContain('l2609_60');
        rail.destroy();
    });

    it('right rail does not refresh quotes when only local favorites exist', async () => {
        installDom();
        const { addLocalFavorite } = await import('../src/desk/watch-store');
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        addLocalFavorite('l2609_60');
        let refreshes = 0;
        const rail = new ChartRightRail({
            local: true,
            onRefresh: () => { refreshes += 1; },
        });
        (rail as any)._refresh();
        expect(refreshes).toBe(0);
        rail.destroy();
    });
});
