import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import {
    dataQualityDetail, dataQualitySummary, normalizeDataQuality,
} from '../src/desk/chart-data-quality';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';
import { ChartRightRail } from '../src/desk/chart-side-rail';

beforeEach(() => installDom());

const SAMPLE = {
    symbol: 'sample_btc_daily', kind: 'synthetic', label: '合成样例',
    synthetic: true, local: true, source: 'local', source_label: '本地 CSV',
    bars: 5, last_bar_time: '2026-01-01 00:00:00', gap_count: 1,
    missing_bars: 2, complete: false,
    note: '100% 合成演示数据，非真实行情，仅用于教程 / 测试',
};

describe('数据质量 / 来源展示', () => {
    it('规范化 / 摘要 / 详情', () => {
        const dq = normalizeDataQuality(SAMPLE)!;
        expect(dq.synthetic).toBe(true);
        expect(dq.kind).toBe('synthetic');
        const summary = dataQualitySummary(SAMPLE);
        expect(summary).toContain('合成样例');
        expect(summary).toContain('5 根');
        expect(summary).toContain('缺口 1 处');
        expect(summary).toContain('非真实行情');
        const detail = dataQualityDetail(SAMPLE);
        expect(detail).toContain('合成演示数据');
        expect(detail).toContain('数据源：本地 CSV');
        expect(detail).toContain('不完整');
        expect(detail).toContain('时间缺口：1 处');
    });

    it('图表左下角不再渲染数据质量徽标（只保留右侧栏自选页底部卡）', () => {
        const host: any = document.createElement('div');
        const stale: any = document.createElement('div');
        stale.className = 'desk-chart-data-quality kind-realtime';
        host.appendChild(stale);
        (chartPageSharedMethods as any)._refreshDataQualityBadges.call({
            cellElements: [host], host,
        });
        // 旧节点会被清掉，而且不会再新建徽标 ✓
        expect(host.children.some((c: any) =>
            String(c.className || '').includes('desk-chart-data-quality'))).toBe(false);
        // setDataQuality：只更新状态 / 右侧栏，不往图表 host 上挂徽标 ✓
        const page: any = {
            options: { symbol: 'DCE.v2701' },
            cellElements: [host], host,
            sideRail: { setDataQuality: () => { /* noop */ } },
            chartStatusEl: null,
        };
        Object.assign(page, chartPageSharedMethods);
        page.setDataQuality(SAMPLE, 'DCE.v2701');
        expect(host.children.some((c: any) =>
            String(c.className || '').includes('desk-chart-data-quality'))).toBe(false);
        expect(page.chartDataQuality.label).toBe('合成样例');
    });

    it('右侧面板品种卡 / 行情源面板显示数据质量', () => {
        const rail = new ChartRightRail();
        rail.setPanel('watchlist');
        rail.setCurrent('sample_btc_daily', 'Sample BTC');
        rail.setDataQuality(SAMPLE);
        const card: any = (rail as any).infoCard;
        expect(String(card.textContent)).toContain('数据质量：合成样例');
        expect(String(card.textContent)).toContain('非真实行情');
        rail.setPanel('sources');
        const body: any = (rail as any).panelBody;
        expect(String(body.textContent)).toContain('当前数据质量：合成样例');
        expect(String(body.textContent)).toContain('合成演示数据');
        (rail as any).destroy?.();
    });
});
