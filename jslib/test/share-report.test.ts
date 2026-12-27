import { describe, expect, it } from 'vitest';
import {
    buildShareReportHtml, escapeReportHtml, shareReportFileName,
} from '../src/desk/share-report';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';
import * as chartReportBundle from '../src/desk/chart-report-bundle';
import { StrategyLabPage } from '../src/desk/strategy-lab-page';

describe('分享报告 HTML（G8）', () => {
    it('生成自包含报告：指标、截图、表格、复现配置与免责声明', () => {
        const html = buildShareReportHtml({
            kind: 'chart',
            subject: 'sample_btc_daily',
            title: 'sample_btc_daily 图表分享报告',
            metrics: [
                { label: '最新价', value: '42000' },
                { label: '区间涨跌', value: '12.34%', tone: 'good' },
            ],
            meta: [['品种', 'sample_btc_daily'], ['周期', '1D']],
            imageDataUrl: 'data:image/png;base64,AAAA',
            equity: [100, 105, 103, 110],
            drawdown: [0, -0.01, -0.03, 0],
            tables: [{
                title: '画线 / 对象',
                columns: ['名称', '类型'],
                rows: [['趋势线', '<script>alert(1)</script>']],
            }],
            notes: ['本地生成说明'],
            dataSource: '本地图表',
            config: { symbol: 'sample_btc_daily', bars: 2, html: '</script>' },
            generatedAt: '2026-12-24 10:00',
        });
        expect(html).toContain('minibt desk shareable report');
        expect(html).toContain('sample_btc_daily 图表分享报告');
        expect(html).toContain('区间涨跌');
        expect(html).toContain('12.34%');
        expect(html).toContain('data:image/png;base64,AAAA');
        expect(html).toContain('<svg');
        expect(html).toContain('复现方式（Reproduce with minibt desk）');
        expect(html).toContain('pip install minibt');
        expect(html).toContain('Download config JSON');
        expect(html).toContain('本地生成说明');
        expect(html).toContain('不构成投资建议');
        expect(html).toContain('&lt;script&gt;alert(1)&lt;/script&gt;');
        expect(html).not.toContain('<script>alert(1)');
        expect(html).toContain('\\u003c/script\\u003e');
        expect(html).not.toContain('src="http');
        expect(html).not.toContain('<link ');
    });

    it('English variant + filename sanitization', () => {
        const html = buildShareReportHtml({
            kind: 'backtest',
            title: 'MA Backtest Report',
            language: 'en',
            metrics: [{ label: 'Return', value: '5.2%', tone: 'good' }],
            tables: [{ title: 'Trades', columns: ['Side'], rows: [['buy']] }],
            equity: [1, 2],
        });
        expect(html).toContain('Reproduce with minibt desk');
        expect(html).toContain('Equity curve');
        expect(html).toContain('Generated locally by minibt desk');
        expect(html).not.toContain('复现方式');
        expect(shareReportFileName('SHFE.rb2601 / 1D', 'chart'))
            .toBe('minibt-report-chart-SHFE.rb2601-1D.html');
        expect(shareReportFileName('', 'backtest'))
            .toBe('minibt-report-backtest-minibt.html');
        expect(escapeReportHtml('a&b<c>')).toBe('a&amp;b&lt;c&gt;');
    });

    it('chart page _exportShareReport gathers active cell and downloads HTML', () => {
        (globalThis as any).window = {
            ...((globalThis as any).window || {}),
            DeskChartReport: chartReportBundle,
        };
        const downloads: Array<Record<string, string>> = [];
        const toasts: Array<[string, string]> = [];
        const fake: Record<string, any> = {
            activeCell: 0,
            cellSymbols: ['sample_btc_daily'],
            cycle: 86400,
            cycleOfCell: () => 86400,
            _cycleText: () => '1D',
            _cellSnapshot: () => ({ kind: 'candle' }),
            cellBars: [[
                { time: 1700000000, close: 100 },
                { time: 1700086400, close: 110 },
            ]],
            bars: [],
            cells: [{
                chart: {
                    takeScreenshot: () => ({
                        toDataURL: () => 'data:image/png;base64,CHART',
                    }),
                },
            }],
            _collectChromeObjects: () => ({
                drawings: [{ cell: 0, label: '趋势线', group: 'g1', visible: true }],
                indicators: [{ cell: 0, label: 'MA(20)', source: 'MA',
                    lines: 1, visible: true }],
                markers: [{ cell: 0, label: 'FOMC', kind: 'event' }],
            }),
            _downloadTextFile: (name: string, text: string, mime: string) => {
                downloads.push({ name, text, mime });
                return true;
            },
            options: {
                onToast: (level: string, msg: string) => toasts.push([level, msg]),
            },
        };
        const ok = chartPageSharedMethods._exportShareReport.call(fake);
        expect(ok).toBe(true);
        expect(downloads).toHaveLength(1);
        expect(downloads[0].name)
            .toBe('minibt-report-chart-sample_btc_daily.html');
        expect(downloads[0].mime).toBe('text/html');
        expect(downloads[0].text).toContain('趋势线');
        expect(downloads[0].text).toContain('MA(20)');
        expect(downloads[0].text).toContain('FOMC');
        expect(downloads[0].text).toContain('data:image/png;base64,CHART');
        expect(downloads[0].text).toContain('10.00%');
        expect(toasts[0][0]).toBe('success');
        expect(toasts[0][1]).toContain('分享报告');

        fake._downloadTextFile = () => false;
        toasts.length = 0;
        expect(chartPageSharedMethods._exportShareReport.call(fake)).toBe(false);
        expect(toasts[0][0]).toBe('warning');
    });

    it('strategy lab _exportShareReport includes metrics / equity / trades', () => {
        const downloads: Array<{ name: string; html: string }> = [];
        const toasts: Array<[string, string]> = [];
        const proto = StrategyLabPage.prototype as unknown as Record<string, any>;
        const fake: Record<string, any> = {
            currentResult: {
                strategy: 'MA',
                metrics: { return_pct: 0.25, drawdown: 0.08, trades: 3 },
                equity: { values: [100, 110, 125], drawdown: [0, -0.02, 0] },
                contracts: [{ symbol: 'sample_btc_daily', trade_count: 2, bars: 60 }],
            },
            strategies: [{ name: 'MA', contracts: ['sample_btc_daily'] }],
            file: 'strategies/ma.py',
            mode: 'backtest',
            trades: [{ time: 1700000000, direction: 'buy',
                symbol: 'sample_btc_daily', price: 100, qty: 1, fee: 0.1, pnl: 10 }],
            optRows: [],
            _downloadShareHtml: (name: string, html: string) => {
                downloads.push({ name, html });
                return true;
            },
            options: {
                onToast: (level: string, msg: string) => toasts.push([level, msg]),
            },
        };
        proto._exportShareReport.call(fake);
        expect(downloads).toHaveLength(1);
        expect(downloads[0].name).toBe('minibt-report-backtest-MA.html');
        expect(downloads[0].html).toContain('MA 回测报告');
        expect(downloads[0].html).toContain('25.00%');
        expect(downloads[0].html).toContain('8.00%');
        expect(downloads[0].html).toContain('buy');
        expect(downloads[0].html).toContain('权益曲线');
        expect(downloads[0].html).not.toContain('data:image/png');
        expect(toasts[0][0]).toBe('success');
    });
});
