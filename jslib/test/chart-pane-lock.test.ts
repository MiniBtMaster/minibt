import { describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';
import { LINK_DIMS_STORAGE_KEY } from '../src/desk/chart-link';

function fakePage(over: Record<string, unknown> = {}) {
    const calls: Array<Record<string, unknown>> = [];
    const navCalls: Array<Record<string, unknown>> = [];
    const state: any = {
        __localChartPage: false,
        activeCell: 0,
        cells: [{}, {}, {}],
        cellElements: [],
        cellSymbols: ['SHFE.a', 'SHFE.b', 'SHFE.c'],
        linked: true,
        options: {
            symbol: 'SHFE.a',
            pageId: 'chart:SHFE.a',
            onCommand: (cmd: string, payload: Record<string, unknown>) => {
                calls.push({ cmd, ...payload });
            },
            onToast: (level: string, text: string) =>
                calls.push({ toast: `${level}:${text}` }),
        },
        _navigateTo: (cell: number, time: number, end: unknown) => {
            navCalls.push({ cell, time, end });
        },
        _loadOnlineSymbol: (symbol: string, name: string, cell: number) => {
            calls.push({ loadOnline: symbol, name, cell });
        },
        loadLocal: (name: string, cell: number) => {
            calls.push({ loadLocal: name, cell });
        },
        symbolForCell(cell: number) {
            return this.cellSymbols[cell] || '';
        },
        _calls: calls,
        _navCalls: navCalls,
        ...over,
    };
    Object.setPrototypeOf(state, chartPageSharedMethods);
    return state;
}

describe('A1 窗格锁定 / 打开合约路由', () => {
    it('锁定 / 解锁写入状态并同步到 DOM / 日志', () => {
        installDom();
        const element = document.createElement('div');
        const page = fakePage({ cellElements: [element] });
        page.setCellLock(true, 0, { silent: true });
        expect(page.isCellLocked(0)).toBe(true);
        expect(element.classList.contains('cell-locked')).toBe(true);
        expect(page._calls.some((row) => row.cmd === 'client_log')).toBe(true);

        page.toggleCellLock(0);
        expect(page.isCellLocked(0)).toBe(false);
        expect(element.classList.contains('cell-locked')).toBe(false);
        expect(page._calls.some((row) => String(row.toast || '').includes(
            '已解锁格 1'))).toBe(true);
    });

    it('routeOpenCell 跳过锁定格，按最近活跃 / 第一空格路由，全锁返回 -1', () => {
        const page = fakePage();
        page.setCellLock(true, 0, { silent: true });
        expect(page.routeOpenCell(0)).toBe(1);
        page._touchCellRecency(2);
        expect(page.routeOpenCell(null)).toBe(2);
        page.setCellLock(true, 2, { silent: true });
        expect(page.routeOpenCell(2)).toBe(1);
        page.setCellLock(true, 1, { silent: true });
        expect(page.routeOpenCell(0)).toBe(-1);
    });

    it('点击 K 线 / 时间轴同步：只影响其它格，closed 时跳过', () => {
        installDom();
        const page = fakePage();
        page.linkDims = {
            symbol: false, cycle: false,
            crosshair: false, time: true, range: false,
        };
        page._syncTimeClick(1, 1_700_000_000);
        expect(page._navCalls.map((row) => row.cell)).toEqual([0, 2]);
        expect(page._navCalls[0].time).toBe(1_700_000_000);

        page._navCalls.length = 0;
        page.linkDims = {
            symbol: false, cycle: false,
            crosshair: true, time: false, range: true,
        };
        page._syncTimeClick(1, 1_700_000_000);
        expect(page._navCalls).toEqual([]);
    });

    it('同步品种维度：只通知未锁格；锁定格保持原合约', () => {
        const page = fakePage();
        page.linkDims = {
            symbol: true, cycle: false,
            crosshair: true, time: true, range: true,
        };
        page.setCellLock(false, 0, { silent: true });
        page.setCellLock(true, 1, { silent: true });
        page.setCellLock(false, 2, { silent: true });
        page._switchSymbolCell(0, 'DCE.pp');
        const switches = page._calls.filter((row) => row.cmd === 'switch_symbol');
        expect(switches.map((row) => row.cell)).toEqual([0, 2]);
        expect(switches.some((row) => row.cell === 1)).toBe(false);
    });

    it('本地图表切换合约走 loadLocal / 在线静态加载并保留其他未锁格同步', () => {
        const page = fakePage({
            __localChartPage: true,
            localDataItems: [{ name: 'pp2609_60', symbol: 'DCE.pp' }],
        });
        page.linkDims = {
            symbol: true, cycle: false,
            crosshair: true, time: true, range: true,
        };
        page._switchSymbolCell(0, 'pp2609_60');
        const loads = page._calls.filter((row) => 'loadLocal' in row);
        expect(loads.length).toBeGreaterThanOrEqual(1);
        expect(loads.some((row) => row.loadLocal === 'pp2609_60')).toBe(true);
    });

    it('联动维度持久化到 localStorage，并可恢复总开关', () => {
        installDom();
        const page = fakePage();
        page.linkButton = document.createElement('button');
        page._setLinkDims({ symbol: true, range: false });
        const stored = JSON.parse(
            window.localStorage.getItem(LINK_DIMS_STORAGE_KEY) || '{}');
        expect(stored.symbol).toBe(true);
        expect(stored.range).toBe(false);

        page.toggleLink = (on?: boolean) => {
            page.linked = on === undefined ? !page.linked : !!on;
            page._persistLinkEnabled();
            return page.linked;
        };
        page.restoreLinkState({ linked: false });
        expect(page.linked).toBe(false);
        expect(window.localStorage.getItem(
            'minibt.desk.chart.linkEnabled')).toBe('0');

        const next = fakePage();
        next.linkButton = document.createElement('button');
        next._restoreLinkPreferences();
        expect(next.linked).toBe(false);
    });
});
