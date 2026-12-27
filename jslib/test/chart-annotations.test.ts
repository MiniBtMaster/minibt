import { describe, expect, it } from 'vitest';
import {
    ANNOTATION_META, annotationLabel, markerMenuItems,
    type AnnotationPick,
} from '../src/desk/chart-annotations';
import {
    isMarkerIconRecord, normalizeMarkerStore, removeMarkerIcons,
    removeMarkersKeepIcons,
} from '../src/desk/chart-view';

describe('chart annotations menu', () => {
    it('starts with K-line marker and lists implementable TradingView notes', () => {
        const picks: AnnotationPick[] = [];
        let kline = 0;
        let cleared = 0;
        const items = markerMenuItems({
            onKlineMarker: () => { kline += 1; },
            onAnnotation: (pick) => picks.push(pick),
            onClear: () => { cleared += 1; },
        });
        const labels = items.filter((item) => !item.heading)
            .map((item) => item.label);
        expect(labels[0]).toBe('K线图标记');
        expect(items[0].heading).toBeFalsy();
        expect(labels).toEqual([
            'K线图标记', '文字', '笔记', '价格笔记', '置顶', '表格',
            '标注', '评论', '价格标签', '指示牌', '旗标', '图片', '清除标记',
        ]);
        expect(items.filter((item) => item.heading).map((item) => item.label))
            .toEqual(['文本和笔记', '内容']);
        // 未实现 / 不适合本地图表的社交类项目不进入菜单
        expect(labels).not.toContain('帖子');
        expect(labels).not.toContain('观点');
        items[0].run?.();
        expect(kline).toBe(1);
        const text = items.find((item) => item.label === '文字');
        text?.run?.();
        expect(picks[0].noteType).toBe('text');
        expect(picks[0].color).toBe(ANNOTATION_META.text.color);
        const table = items.find((item) => item.label === '表格');
        table?.run?.();
        expect(picks[1].noteType).toBe('table');
        expect(picks[1].table?.length).toBe(2);
        const clear = items.find((item) => item.label === '清除标记');
        clear?.run?.();
        expect(cleared).toBe(1);
    });

    it('labels saved annotations for delete menus', () => {
        expect(annotationLabel({noteType: 'note', text: 'CPI 数据'})).toBe(
            '笔记 CPI 数据');
        expect(annotationLabel({noteType: 'flag', text: ''})).toBe('旗标');
        expect(annotationLabel({noteType: 'text', text: 'A'.repeat(40)}).length)
            .toBeLessThanOrEqual('文字 '.length + 24);
        // 图片注解只显示「图片」，不显示旧文件名 / 图表名
        expect(annotationLabel({noteType: 'image', text: 'DCE.l2609_60.png'}))
            .toBe('图片');
    });
});

describe('annotation persistence', () => {
    it('normalizes noteType / image / table and drops unknown types', () => {
        const store = normalizeMarkerStore({
            TEST: [
                {
                    id: 'n1', time: 1, shape: 'none', position: 'aboveBar',
                    noteType: 'table', color: '#f00', price: 12.5,
                    table: [['a', 'b'], ['c']],
                },
                {
                    id: 'n2', time: 2, shape: 'none', position: 'aboveBar',
                    noteType: 'image', image: 'data:image/png;base64,AAA',
                    text: 'pic',
                },
                {
                    id: 'n3', time: 3, shape: 'none', position: 'aboveBar',
                    noteType: 'bogus', text: 'x',
                },
            ],
        });
        expect(store.TEST[0].noteType).toBe('table');
        expect(store.TEST[0].table).toEqual([['a', 'b'], ['c']]);
        expect(store.TEST[0].price).toBe(12.5);
        expect(store.TEST[1].noteType).toBe('image');
        expect(store.TEST[1].image).toBe('data:image/png;base64,AAA');
        expect(store.TEST[1].text).toBe('');
        expect(store.TEST[2].noteType).toBeUndefined();
        expect(isMarkerIconRecord(store.TEST[0])).toBe(false);
    });

    it('keeps notes on clear-icons and removes them on clear-markers', () => {
        const store = normalizeMarkerStore({
            TEST: [
                {id: 'i', time: 1, shape: 'none', position: 'aboveBar',
                 emoji: '😀'},
                {id: 'm', time: 2, shape: 'arrowUp', position: 'aboveBar',
                 text: '标记'},
                {id: 'n', time: 3, shape: 'none', position: 'aboveBar',
                 noteType: 'pin', text: '置顶'},
            ],
        });
        expect(removeMarkerIcons(store).TEST.map((r) => r.id))
            .toEqual(['m', 'n']);
        expect(removeMarkersKeepIcons(store).TEST.map((r) => r.id))
            .toEqual(['i']);
    });
});
