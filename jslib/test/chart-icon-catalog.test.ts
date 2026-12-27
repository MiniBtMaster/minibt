import { describe, expect, it } from 'vitest';
import {
    MARKER_ICON_GROUPS, MARKER_STICKERS, glyphIconSvg, iconBaseSize,
    iconChoiceFields, iconKindOfRecord, iconValueOfRecord, stickerDataUrl,
} from '../src/desk/chart-icon-catalog';
import {
    isMarkerIconRecord, normalizeMarkerStore, removeMarkerIcons,
    removeMarkersKeepIcons,
} from '../src/desk/chart-view';

describe('chart icon catalog', () => {
    it('ships stickers and grouped monochrome icons', () => {
        expect(MARKER_STICKERS.length).toBeGreaterThanOrEqual(10);
        expect(MARKER_ICON_GROUPS.length).toBeGreaterThanOrEqual(3);
        expect(MARKER_ICON_GROUPS.reduce(
            (count, group) => count + group.items.length, 0))
            .toBeGreaterThanOrEqual(30);
        expect(stickerDataUrl('fud')).toMatch(/^data:image\/svg\+xml/);
        expect(glyphIconSvg('moon')).toContain('<svg');
        expect(iconBaseSize('sticker')).toBeGreaterThan(iconBaseSize('emoji'));
    });

    it('maps picker choices and records by icon kind', () => {
        expect(iconChoiceFields({kind: 'emoji', value: '😀'})).toEqual(
            {emoji: '😀'});
        expect(iconChoiceFields({kind: 'sticker', value: 'fud'})).toEqual(
            {sticker: 'fud'});
        expect(iconChoiceFields({kind: 'icon', value: 'moon'})).toEqual(
            {glyph: 'moon'});
        expect(iconKindOfRecord({sticker: 'fud'})).toBe('sticker');
        expect(iconKindOfRecord({glyph: 'moon'})).toBe('icon');
        expect(iconKindOfRecord({emoji: '😀'})).toBe('emoji');
        expect(iconValueOfRecord({sticker: 'fud'})).toBe('fud');
    });

    it('normalizes sticker / glyph / iconScale persistence fields', () => {
        const store = normalizeMarkerStore({
            TEST: [{
                id: 'a', time: 100, shape: 'none', position: 'aboveBar',
                text: '', sticker: 'fud', iconScale: 12,
            }, {
                id: 'b', time: 101, shape: 'none', position: 'aboveBar',
                text: '', glyph: 'moon', iconScale: 0.1,
            }, {
                id: 'c', time: 102, shape: 'none', position: 'aboveBar',
                text: '', emoji: '😀',
            }, {
                id: 'd', time: 103, shape: 'none', position: 'aboveBar',
                text: '', glyph: 'moon', pane: 'pta_macd', price: 0.25,
            }],
        });
        expect(store.TEST[0].sticker).toBe('fud');
        expect(store.TEST[0].iconScale).toBe(8);
        expect(store.TEST[1].glyph).toBe('moon');
        expect(store.TEST[1].iconScale).toBe(0.25);
        expect(store.TEST[2].emoji).toBe('😀');
        expect(store.TEST[2].iconScale).toBe(1);
        // 副图图标 / 标记：pane 与点击价必须跟着持久化 ✓
        expect(store.TEST[3].pane).toBe('pta_macd');
        expect(store.TEST[3].price).toBe(0.25);
    });

    it('clear markers keeps icons and clear icons keeps markers', () => {
        const store = normalizeMarkerStore({
            TEST: [
                { id: 'i1', time: 1, shape: 'none', position: 'aboveBar',
                  text: '', emoji: '😀', pane: 'sub1', price: 0.2 },
                { id: 'm1', time: 2, shape: 'arrowUp',
                  position: 'aboveBar', text: '标记' },
                { id: 'i2', time: 3, shape: 'none', position: 'aboveBar',
                  text: '', sticker: 'fud' },
            ],
            OTHER: [
                { id: 'm2', time: 4, shape: 'circle',
                  position: 'belowBar', text: '其它' },
            ],
        });
        expect(isMarkerIconRecord(store.TEST[0])).toBe(true);
        expect(isMarkerIconRecord(store.TEST[1])).toBe(false);
        const noMarkers = removeMarkersKeepIcons(store);
        expect(noMarkers.TEST.map((r) => r.id)).toEqual(['i1', 'i2']);
        expect(noMarkers.OTHER).toBeUndefined();
        const noIcons = removeMarkerIcons(store);
        expect(noIcons.TEST.map((r) => r.id)).toEqual(['m1']);
        expect(noIcons.OTHER.map((r) => r.id)).toEqual(['m2']);
    });
});
