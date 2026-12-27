import { describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';
import { defaultChartSettingsSnapshot } from '../src/desk/chart-settings';

describe('时间轴压缩 + 时区格式化 ✓', () => {
    it('虚拟时间先还原真实时间，再按东八区显示（不再出现压缩后的旧日期）', () => {
        installDom();
        const calls: any[] = [];
        const base = defaultChartSettingsSnapshot({ theme: 'dark' });
        base.timezone = 'Asia/Shanghai';
        const virtual = Date.UTC(2026, 11, 17, 12, 59) / 1000;
        const real = Date.UTC(2026, 11, 25, 22, 59) / 1000;
        const page: any = {
            cells: [{ chart: { applyOptions: (opts: any) => calls.push(opts) } }],
            cellSymbols: ['DCE.pp2701'],
            options: { symbol: 'DCE.pp2701' },
            activeCell: 0,
            pricePlusButtons: [],
            compareSeries: [],
            trackingEls: [],
            bottomBar: { setPriceMode: () => undefined, setTimezone: () => undefined },
            _cellSnapshot: () => base,
            _themeName: () => 'dark',
            _applyPaneRatioCell: () => undefined,
            _syncPricePlusLast: () => undefined,
            _syncMarkers: () => undefined,
            _ensureMarkerClick: () => undefined,
            _chartCellBaseTimezone: () => 'Asia/Shanghai',
            _chartCellTimezone: () => 'Asia/Shanghai',
            _gapAxis: () => ({ compressed: true, toReal: () => real }),
        };
        page._applyCellChartOptions = chartPageSharedMethods._applyCellChartOptions;
        page._applyCellChartOptions(0, base);
        const opts = calls[calls.length - 1];
        expect(opts.timeScale.tickMarkFormatter(virtual, 3))
            .toBe('22:59');
        expect(opts.localization.timeFormatter(virtual))
            .toBe('2026-12-25 22:59:00');
    });
});
