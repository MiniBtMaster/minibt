import { describe, expect, it } from 'vitest';
import { buildChartAiPrompt } from '../src/desk/chart-ai';

describe('chart AI prompt', () => {
    it('includes every layout cell and loaded indicator', () => {
        const text = buildChartAiPrompt({
            mode: 'technical_all',
            local: true,
            pageId: 'local:1',
            cells: [
                {
                    symbol: 'test', cycle: 300, bars: 800,
                    indicators: [{ key: 'pta_macd', params: { fast: 12 } }],
                },
                {
                    symbol: 'l2609_60', cycle: 60, bars: 500,
                    indicators: [{ key: 'pta_ma' }],
                },
            ],
        });
        expect(text).toContain('技术面综合分析');
        expect(text).toContain('test');
        expect(text).toContain('l2609_60');
        expect(text).toContain('pta_macd');
        expect(text).toContain('pta_ma');
        expect(text).toContain('多周期');
        expect(text).toContain('本地图表');
        expect(text).toContain('desk_chart_context');
        expect(text).toContain('desk_analysis_pack');
    });

    it('marks realtime fundamentals and local data limitations', () => {
        const local = buildChartAiPrompt({
            mode: 'fundamental', local: true,
            cells: [{ symbol: 'test', cycle: 60 }],
        });
        expect(local).toContain('数据不可用');
        const real = buildChartAiPrompt({
            mode: 'comprehensive', local: false,
            cells: [{ symbol: 'SHFE.ag2612', cycle: 60 }],
        });
        expect(real).toContain('desk_fundamentals');
        expect(real).toContain('投资建议');
    });
});
