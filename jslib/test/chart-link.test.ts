import { describe, expect, it } from 'vitest';
import {
    DEFAULT_LINK_DIMS, LINK_DIM_KEYS, LINK_ENABLED_STORAGE_KEY,
    crosshairLinkMode, linkButtonTitle, linkDimsFromJson, linkDimsToJson,
    linkEnabledFromJson, linkEnabledToJson, normalizeLinkDims,
} from '../src/desk/chart-link';

describe('A2 多图联动维度模型', () => {
    it('默认开启十字线 / 时间点击 / 范围，品种与周期关闭', () => {
        expect(DEFAULT_LINK_DIMS).toEqual({
            symbol: false, cycle: false,
            crosshair: true, time: true, range: true,
        });
        expect(LINK_DIM_KEYS).toEqual([
            'symbol', 'cycle', 'crosshair', 'time', 'range',
        ]);
    });

    it('归一化允许部分缺失与字符串 / 数字布尔', () => {
        expect(normalizeLinkDims(null)).toEqual(DEFAULT_LINK_DIMS);
        expect(normalizeLinkDims({ symbol: 1, cycle: '0', range: false }))
            .toEqual({
                symbol: true, cycle: false,
                crosshair: true, time: true, range: false,
            });
        expect(normalizeLinkDims({ time: 0 })).toEqual({
            symbol: false, cycle: false,
            crosshair: true, time: false, range: true,
        });
    });

    it('JSON 往返与损坏数据回退默认值', () => {
        const dims = {
            symbol: true, cycle: true,
            crosshair: false, time: true, range: false,
        };
        expect(linkDimsFromJson(linkDimsToJson(dims))).toEqual(dims);
        expect(linkDimsFromJson('not-json')).toEqual(DEFAULT_LINK_DIMS);
        expect(linkDimsFromJson('')).toEqual(DEFAULT_LINK_DIMS);
    });

    it('十字线风格：同品种精确价格 / 不同品种只投影时间', () => {
        expect(crosshairLinkMode('SHFE.rb', 'SHFE.rb')).toBe('price');
        expect(crosshairLinkMode('SHFE.rb', 'DCE.pp')).toBe('time');
        expect(crosshairLinkMode('', 'DCE.pp')).toBe('time');
    });

    it('联动按钮标题反映总开关与已开启维度', () => {
        expect(linkButtonTitle(false, DEFAULT_LINK_DIMS)).toContain('关闭');
        expect(linkButtonTitle(true, DEFAULT_LINK_DIMS)).toContain('同步十字线');
        expect(linkButtonTitle(true, DEFAULT_LINK_DIMS)).toContain('同步时间点击');
        expect(linkButtonTitle(true, {
            symbol: false, cycle: false, crosshair: false,
            time: false, range: false,
        })).toContain('无维度');
    });

    it('联动总开关持久化格式兼容旧值', () => {
        expect(LINK_ENABLED_STORAGE_KEY).toContain('linkEnabled');
        expect(linkEnabledFromJson(null)).toBe(true);
        expect(linkEnabledFromJson('0')).toBe(false);
        expect(linkEnabledFromJson('false')).toBe(false);
        expect(linkEnabledFromJson('1')).toBe(true);
        expect(linkEnabledToJson(false)).toBe('0');
        expect(linkEnabledToJson(true)).toBe('1');
    });
});
