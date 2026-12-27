import { describe, expect, it } from 'vitest';
import { installDom } from './dom';
import {
    indicatorErrorRows, indicatorErrorSignature,
    normalizeIndicatorErrorParams, normalizeIndicatorErrors,
} from '../src/desk/indicator-errors';
import { chartPageSharedMethods } from '../src/desk/chart-page-shared';

function fakePage(over: Record<string, unknown> = {}) {
    const calls: Array<Record<string, unknown>> = [];
    const page: any = {
        __localChartPage: false,
        options: {
            symbol: 'SHFE.a',
            pageId: 'chart:SHFE.a',
            onCommand: (cmd: string, payload: Record<string, unknown>) => {
                calls.push({ cmd, ...payload });
            },
            onToast: (level: string, text: string) =>
                calls.push({ toast: `${level}:${text}` }),
        },
        cellSymbols: ['SHFE.a'],
        symbolForCell(cell: number) {
            return this.cellSymbols[cell] || '';
        },
        _calls: calls,
        ...over,
    };
    Object.setPrototypeOf(page, chartPageSharedMethods);
    return page;
}

describe('A6 指标错误图例与重试', () => {
    it('错误列表归一化 / 排序 / 参数保留', () => {
        const raw = normalizeIndicatorErrors({
            b: 'boom', a: '  fail  ', empty: '', bad: null,
        });
        expect(raw).toEqual({ b: 'boom', a: 'fail' });
        const params = normalizeIndicatorErrorParams({
            a: { length: 20 }, b: 'bad',
        }, raw);
        expect(params.a).toEqual({ length: 20 });
        expect(params.b).toEqual({});
        const rows = indicatorErrorRows(raw, params);
        expect(rows.map((row) => row.key)).toEqual(['a', 'b']);
        expect(rows[0]).toMatchObject({
            label: 'a', message: 'fail', params: { length: 20 },
        });
        expect(indicatorErrorSignature(raw, params)).toContain('a=fail');
    });

    it('页面保存错误 + 参数，清除后签名消失', () => {
        installDom();
        const page = fakePage();
        page._setIndicatorErrors(0, {
            errors: { 'tv:MACD': '数据不足' },
            errorParams: { 'tv:MACD': { fast: 12 } },
        });
        expect(page._indicatorErrors(0)).toEqual({ 'tv:MACD': '数据不足' });
        expect(page._indicatorErrorParams(0)['tv:MACD']).toEqual({ fast: 12 });
        expect(page._indicatorErrorSignature(0)).toContain('数据不足');
        page._setIndicatorErrors(0, { errors: {} });
        expect(page._indicatorErrors(0)).toEqual({});
        expect(page._indicatorErrorSignature(0)).toBe('');
    });

    it('渲染失败图例行并点击重试发送 add_indicator(update)', () => {
        installDom();
        const page = fakePage();
        const host = document.createElement('div');
        page._setIndicatorErrors(0, {
            errors: { 'tv:MACD': 'ValueError: boom' },
            errorParams: { 'tv:MACD': { fast: 12 } },
        });
        page._syncIndicatorErrorRows(host, 0);
        const rows = host.querySelectorAll('.desk-legend-error');
        expect(rows).toHaveLength(1);
        expect(rows[0].textContent).toContain('⚠ tv 计算失败');
        expect(rows[0].textContent).toContain('ValueError: boom');
        const retry = rows[0].querySelector(
            '.desk-legend-error-retry') as HTMLElement;
        expect(retry).toBeTruthy();
        retry.click();
        const retryCall = page._calls.find((row) => row.cmd === 'add_indicator');
        expect(retryCall).toBeTruthy();
        expect(retryCall!.key).toBe('tv:MACD');
        expect(retryCall!.params).toEqual({ fast: 12 });
        expect(retryCall!.update).toBe(true);
        expect(retryCall!.cell).toBe(0);

        // 同一个 host 再同步会替换而不是叠加旧行 ✓
        page._setIndicatorErrors(0, { errors: [] });
        page._syncIndicatorErrorRows(host, 0);
        expect(host.querySelectorAll('.desk-legend-error')).toHaveLength(0);
    });
});
