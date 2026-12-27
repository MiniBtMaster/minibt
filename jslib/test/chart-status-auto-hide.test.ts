import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { StubElement, installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function statusPage() {
    installDom();
    const el = new StubElement('div');
    const text = new StubElement('span');
    text.className = 'desk-chart-status-text';
    const retry = new StubElement('button');
    retry.className = 'desk-chart-status-retry';
    const ignore = new StubElement('button');
    ignore.className = 'desk-chart-status-ignore';
    el.append(text, retry, ignore);
    const page: any = {
        chartStatusEl: el,
        chartStatus: { kind: '', text: '' },
        chartStatusTimer: undefined,
        chartStatusCountdownTimer: undefined,
        _ignoredStatusKeys: new Set(),
        __localChartPage: false,
        cells: [],
        cellBars: [],
        bars: [],
        options: {},
    };
    Object.assign(page, chartPageSharedMethods);
    return { page, el, text, retry, ignore };
}

describe('chart status countdown / ignore', () => {
    beforeEach(() => { vi.useFakeTimers(); });
    afterEach(() => { vi.useRealTimers(); });

    it('non-actionable status counts down configured seconds (default 10s) and auto-hides', () => {
        const { page, el, text, retry } = statusPage();
        page._showChartStatus('warning', '非交易时段 / 休市，暂无新行情', {
            retry: false, autoHideSeconds: 10, key: 'closed',
        });
        expect(el.style.display).toBe('');
        expect(text.textContent).toContain('休市');
        expect(text.textContent).toContain('10秒后自动关闭');
        expect(retry.style.display).toBe('none');
        vi.advanceTimersByTime(1000);
        expect(text.textContent).toContain('9秒后自动关闭');
        vi.advanceTimersByTime(9000);
        expect(el.style.display).toBe('none');
        expect(page.chartStatus.kind).toBe('');
        expect(page.chartStatusCountdownTimer).toBeUndefined();
    });

    it('ignore button hides the current message and suppresses the same status key', () => {
        const { page, el, ignore } = statusPage();
        page._showChartStatus('warning', '非交易时段 / 休市，暂无新行情', {
            retry: false, autoHideSeconds: 60, key: 'rt|closed',
        });
        expect(ignore.style.display).toBe('');
        page._ignoreChartStatus();
        expect(el.style.display).toBe('none');
        // 同一条消息重复补丁 → 被忽略不显示 ✓
        page._showChartStatus('warning', '非交易时段 / 休市，暂无新行情', {
            retry: false, autoHideSeconds: 60, key: 'rt|closed',
        });
        expect(el.style.display).toBe('none');
        // 状态变了 → 可以显示新消息 ✓
        page._showChartStatus('error', '未连接行情源', {
            retry: true, key: 'rt|failed',
        });
        expect(el.style.display).toBe('');
    });

    it('close button closes status immediately; setting 10-60s updates countdown', () => {
        const { page, el, text } = statusPage();
        const close = new StubElement('button');
        close.className = 'desk-chart-status-close';
        el.append(close);
        page.chartStatusAutoHideSeconds = 30;
        page._showChartStatus('warning', '休市提醒', {
            retry: false, autoHideSeconds: page._chartStatusAutoHideSeconds(),
            key: 'closed-btn',
        });
        expect(text.textContent).toContain('30秒后自动关闭');
        close.click();
        expect(el.style.display).toBe('none');
        expect(page.chartStatus.kind).toBe('');
        expect(page.chartStatusCountdownTimer).toBeUndefined();
    });

    it('setMarketStatus passes configured countdown (default 10s) for closed status', () => {
        const { page } = statusPage();
        const shows: any[] = [];
        page._showChartStatus = (kind: string, text: string, options: any) =>
            shows.push({ kind, text, options });
        page.setMarketStatus({
            local: false, symbol: 'SHFE.demo', status: 'closed',
            reason: '非交易时段 / 休市，暂无新行情', remedy: '', retry: false,
        });
        expect(shows).toHaveLength(1);
        expect(shows[0].kind).toBe('warning');
        expect(shows[0].options.retry).toBe(false);
        expect(shows[0].options.autoHideSeconds).toBe(10);
        expect(shows[0].options.key).toContain('closed');
        // live 重置忽略集合
        page._ignoredStatusKeys.add('x');
        page.setMarketStatus({
            local: false, symbol: 'SHFE.demo', status: 'live',
        });
        expect(page._ignoredStatusKeys.size).toBe(0);
    });
});
