import { beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

beforeEach(() => {
    installDom();
});

describe('图表加载：停止加载 / 重试 / 断线状态', () => {
    it('停止加载：保留内容、通知后端 cancel_chart_load、显示可重试提示', () => {
        const cmd: Array<[string, any]> = [];
        const shown: Array<any> = [];
        const fake: Record<string, any> = {
            __localChartPage: false,
            activeCell: 0,
            cellSymbols: ['DCE.pp2701'],
            options: { symbol: 'DCE.pp2701', pageId: 'chart:DCE.pp2701' },
            chartStatusTimer: 123,
            _chartLoadCancelled: false,
            _showChartStatus: (kind: string, text: string, options?: any) =>
                shown.push({ kind, text, options }),
            _clearChartStatus: () => undefined,
            _armChartLoading: () => shown.push({ kind: 'loading' }),
        };
        const cancel = chartPageSharedMethods._cancelChartLoad as any;
        cancel.call(fake);
        expect(fake._chartLoadCancelled).toBe(true);
        expect(fake.chartStatusTimer).toBeUndefined();
        expect(shown[0].kind).toBe('warning');
        expect(shown[0].text).toContain('停止加载');
        expect(shown[0].options.retry).toBe(true);
        expect(cmd).toEqual([]);
        // 真实 page options.onCommand
        const sent: Array<[string, any]> = [];
        fake.options.onCommand = (name: string, payload: any) =>
            sent.push([name, payload]);
        cancel.call(fake);
        expect(sent[0][0]).toBe('cancel_chart_load');
        expect(sent[0][1]).toMatchObject({
            symbol: 'DCE.pp2701', page: 'chart:DCE.pp2701',
            cell: 0, local: false,
        });
        expect(cmd).toEqual([]);

        // 重试：先清取消标记，再重新 open_chart
        const retries: Array<[string, any]> = [];
        fake._clearChartStatus = () => shown.push({ kind: 'cleared' });
        fake._armChartLoading = () => shown.push({ kind: 'loading' });
        fake.options.onCommand = (name: string, payload: any) =>
            retries.push([name, payload]);
        (chartPageSharedMethods._retryChartLoad as any).call(fake);
        expect(fake._chartLoadCancelled).toBe(false);
        expect(retries[0][0]).toBe('open_chart');
        expect(retries[0][1].page).toBe('chart:DCE.pp2701');
    });

    it('断线 / 加载状态显示停止加载；已停止后忽略迟到加载状态', () => {
        const shown: Array<any> = [];
        const fake: Record<string, any> = {
            __localChartPage: false,
            cellSymbols: ['DCE.pp2701'],
            options: { symbol: 'DCE.pp2701' },
            _chartLoadCancelled: false,
            sideRail: { setSources: (rows: any[]) => shown.push({ kind: 'sources', rows }) },
            _ensureIgnoredStatusKeys: () => new Set<string>(),
            _clearChartStatus: () => shown.push({ kind: 'cleared' }),
            _showChartStatus: (kind: string, text: string, options?: any) =>
                shown.push({ kind, text, options }),
        };
        const set = chartPageSharedMethods.setMarketStatus as any;
        set.call(fake, {
            status: 'connecting', symbol: 'DCE.pp2701',
            reason: '正在加载 K 线数据…', retry: true,
        });
        expect(shown.at(-1).kind).toBe('loading');
        expect(shown.at(-1).options.cancel).toBe(true);

        set.call(fake, {
            status: 'cancelled', symbol: 'DCE.pp2701',
            reason: '已停止加载当前页面', remedy: '点「重试」重新加载',
            retry: true,
        });
        expect(fake._chartLoadCancelled).toBe(true);
        expect(shown.at(-1).kind).toBe('warning');
        expect(shown.at(-1).options.retry).toBe(true);
        expect(shown.at(-1).options.cancel).toBe(false);

        // 停止后迟到的 delayed 状态不再弹 / 不覆盖已停止提示
        const before = shown.length;
        set.call(fake, {
            status: 'delayed', symbol: 'DCE.pp2701',
            reason: '行情已 30 秒无更新', retry: true,
        });
        expect(shown.length).toBe(before);

        // live 恢复：清掉取消标记
        set.call(fake, { status: 'live', symbol: 'DCE.pp2701' });
        expect(fake._chartLoadCancelled).toBe(false);

        // 网络延迟 / 数据源失败：区分 scope，并传 retry_at 倒计时
        const retryAt = Math.floor(Date.now() / 1000) + 8;
        set.call(fake, {
            status: 'delayed', symbol: 'DCE.pp2701',
            reason: '行情已 30 秒无更新', remedy: '行情恢复后会自动补齐',
            retry: true, scope: 'network', scope_label: '网络 / 行情延迟',
            retry_at: retryAt,
            sources: [
                { kind: 'futures', label: '期货（天勤）', state: 'recovering',
                  reason: '无新数据', retry_at: retryAt },
                { kind: 'stocks', label: '股票（FutuOpenD）', state: 'live' },
            ],
        });
        expect(shown.at(-1).options.retryAt).toBe(retryAt);
        expect(shown.at(-1).text).toContain('网络 / 行情延迟');
        expect(shown.at(-1).options.title).toContain('网络 / 行情延迟');
        expect(shown.at(-1).options.title).toContain('期货（天勤）: recovering');
        expect(shown.at(-1).options.title).toContain('股票（FutuOpenD）: live');
        expect(shown.at(-1).options.title).toContain('后重试');
        expect(shown.some((row) => row.kind === 'sources'
            && row.rows[0].label === '期货（天勤）')).toBe(true);
        // Alt+Shift+R 强制刷新：发 reconnect_source{kind:all, force:true}
        const forced: Array<[string, any]> = [];
        const toasts: Array<[string, string]> = [];
        fake.options.onCommand = (cmd: string, payload: any) =>
            forced.push([cmd, payload]);
        fake.options.onToast = (level: string, text: string) =>
            toasts.push([level, text]);
        (chartPageSharedMethods._forceRefreshSources as any).call(fake);
        expect(forced[0][0]).toBe('reconnect_source');
        expect(forced[0][1]).toEqual({ kind: 'all', force: true });
        expect(toasts[0][0]).toBe('info');

        set.call(fake, {
            status: 'failed', symbol: 'DCE.pp2701',
            reason: '天勤登录失败：网络错误',
            remedy: '检查账号 / 网络后重新连接',
            retry: true, scope: 'source', scope_label: '行情源异常',
            retry_at: retryAt,
        });
        expect(shown.at(-1).kind).toBe('error');
        expect(shown.at(-1).text).toContain('行情源异常');
        expect(shown.at(-1).options.retryAt).toBe(retryAt);
    });
});
