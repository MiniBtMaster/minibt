import { describe, expect, it } from 'vitest';
import {
    filterIndicatorGroupsForPane, formatIndicatorParams,
    groupIndicatorLines, indicatorLineLabel,
    indicatorLineValue, indicatorValueNodes, type GroupHelpers,
} from '../src/desk/indicator-label';
import type { IndicatorLine } from '../src/desk/indicator';

const helpers: GroupHelpers = {
    lineSource: (item) => String(item.source || String(item.key).split(':')[0]),
    instanceSource: (item) => String(item.source || item.key),
    sourceLabel: (source, fallback) => fallback || source,
};

function line(key: string, label: string, value: number,
              source = 'ITG_Scalper'): IndicatorLine {
    return {
        key, label, overlay: false, kind: 'line', color: '#fff',
        data: [[1, 1], [2, value]], source,
        params: {a: 60, b: 14},
    };
}

describe('indicator label model', () => {
    it('按指标实例合并多条线', () => {
        const groups = groupIndicatorLines([
            line('ITG_Scalper:k', 'ITG_Scalper:k', 1),
            line('ITG_Scalper:d', 'ITG_Scalper:d', 2),
            line('ITG_Scalper:j', 'ITG_Scalper:j', 3),
        ], helpers);
        expect(groups).toHaveLength(1);
        expect(groups[0].lines).toHaveLength(3);
        expect(groups[0].paramsText).toBe('(60, 14)');
    });

    it('同指标不同实例分开', () => {
        const groups = groupIndicatorLines([
            line('ITG_Scalper:k#2', 'x', 1, 'ITG_Scalper#2'),
            line('ITG_Scalper:k', 'x', 2, 'ITG_Scalper'),
        ], helpers);
        expect(groups).toHaveLength(2);
    });

    it('band 填充不单独生成标签，marker 用箭头表示', () => {
        const band: IndicatorLine = {
            key: 'ITG:band', label: 'band', overlay: false, kind: 'band',
            color: '#fff', data: [], source: 'ITG',
        };
        const marker: IndicatorLine = {
            key: 'ITG:long', label: 'long', overlay: false, kind: 'marker',
            color: '#fff', data: [], source: 'ITG',
            markers: [{time: 1, shape: 'arrowUp'}],
        };
        const groups = groupIndicatorLines([band, marker], helpers);
        expect(groups).toHaveLength(1);
        expect(groups[0].lines).toHaveLength(1);
        expect(indicatorLineValue(marker)).toBe('↑');
    });

    it('按 pane 过滤指标：主图 / 副图 / 跨 pane 指标两边都有入口', () => {
        const main: IndicatorLine = {
            ...line('MIX:main', 'main', 1, 'MIX'),
            overlay: true, pane: 'main',
        };
        const sub: IndicatorLine = {
            ...line('MIX:sub', 'sub', 2, 'MIX'),
            overlay: false, pane: 'pta_macd',
        };
        const onlySub: IndicatorLine = {
            ...line('MACD:line', 'line', 3, 'MACD'),
            overlay: false, pane: 'pta_macd',
        };
        const groups = groupIndicatorLines([main, sub, onlySub], helpers);
        const mainGroups = filterIndicatorGroupsForPane(groups, null);
        const subGroups = filterIndicatorGroupsForPane(groups, 'pta_macd');
        expect(mainGroups.map((group) => group.source)).toContain('MIX');
        expect(mainGroups.map((group) => group.source)).not.toContain('MACD');
        expect(subGroups.map((group) => group.source)).toEqual(
            ['MIX', 'MACD']);
        expect(filterIndicatorGroupsForPane(groups, 'other')).toEqual([]);
    });

    it('线名 / 最新值 / 参数格式化', () => {
        const item = line('ITG_Scalper:k', 'ITG_Scalper:k', 12.3456);
        expect(indicatorLineLabel(item)).toBe('k');
        expect(indicatorLineValue(item)).toBe('\u00a012.346');
        expect(indicatorLineValue(item, 1)).toBe('\u00a01.000');
        expect(formatIndicatorParams({a: 60, b: 14})).toBe('(60, 14)');
        expect(formatIndicatorParams({})).toBe('');
    });

    it('indicatorValueNodes 缓存节点映射，不重复 querySelectorAll', () => {
        let scans = 0;
        const valueNode = {textContent: '1'};
        const host: any = {
            querySelectorAll: () => {
                scans += 1;
                return [{
                    dataset: {lineKey: 'A'},
                    querySelector: () => valueNode,
                }];
            },
        };
        const first = indicatorValueNodes(host);
        expect(scans).toBe(1);
        expect(first.get('A')).toBe(valueNode);
        const second = indicatorValueNodes(host);
        expect(scans).toBe(1);
        expect(second).toBe(first);
    });

    it('大数组十字线取值：升序二分查找结果与原线性一致', () => {
        const data = Array.from({length: 1000},
            (_v, i) => [1000 + i * 60, i / 2]);
        const item: IndicatorLine = {
            key: 'ITG:big', label: 'big', overlay: false, kind: 'line',
            color: '#fff', data, source: 'ITG',
        };
        expect(indicatorLineValue(item, 1000)).toBe('\u00a00.000');
        expect(indicatorLineValue(item, 1000 + 500 * 60))
            .toBe('\u00a0250.000');
        expect(indicatorLineValue(item, 1000 + 999 * 60))
            .toBe('\u00a0499.500');
        // 不在序列里的时间 → 退回最后一个点（与原行为一致）
        expect(indicatorLineValue(item, 2000)).toBe('\u00a0499.500');
        // 重复时间取最前面那个点
        const dup: IndicatorLine = {
            ...item, data: [[1, 10], [2, 20], [2, 30], ...data],
        };
        expect(indicatorLineValue(dup, 2)).toBe('\u00a020.000');
    });
});
