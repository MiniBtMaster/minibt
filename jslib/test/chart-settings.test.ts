import { describe, expect, it } from 'vitest';
import {
    defaultChartExtra, defaultChartSettingsSnapshot,
    normalizeChartExtra, normalizeChartSettingsSnapshot,
    normalizeChartSettingsTemplates,
} from '../src/desk/chart-settings';

describe('chart settings defaults and templates', () => {
    it('candle default flag is on and opacity defaults to 1', () => {
        const extra = defaultChartExtra();
        expect(extra.colors.useDefault).toBe(true);
        expect(extra.colors.opacity).toBe(1);
        const custom = normalizeChartExtra({
            colors: {
                useDefault: false, opacity: 5,
                borderUp: '#ff0000',
            },
        });
        expect(custom.colors.useDefault).toBe(false);
        expect(custom.colors.opacity).toBe(1);
        expect(custom.colors.borderUp).toBe('#ff0000');
        const clamped = normalizeChartExtra({
            colors: {useDefault: false, opacity: -1},
        });
        expect(clamped.colors.opacity).toBe(0);
    });

    it('builds theme-aware default snapshot', () => {
        const dark = defaultChartSettingsSnapshot({theme: 'dark'});
        const light = defaultChartSettingsSnapshot({theme: 'light'});
        expect(dark.bodyUp).toBe('#ef5350');
        expect(light.bodyUp).toBe('#d93b3b');
        expect(dark.watermark).toBe(true);
        expect(dark.tickets).toBe(false);
        expect(dark.background.mode).toBe('none');
        expect(dark.extra.colors.useDefault).toBe(true);
    });

    it('normalizes snapshot and saved template list', () => {
        const snapshot = normalizeChartSettingsSnapshot({
            bodyUp: '#123456',
            tickets: true,
            watermark: false,
            extra: {colors: {useDefault: false, opacity: 0.4}},
        });
        expect(snapshot.bodyUp).toBe('#123456');
        expect(snapshot.tickets).toBe(true);
        expect(snapshot.watermark).toBe(false);
        expect(snapshot.extra.colors.useDefault).toBe(false);
        expect(snapshot.extra.colors.opacity).toBe(0.4);

        const templates = normalizeChartSettingsTemplates([
            {name: ' 我的模板 ', values: {tickets: true}},
            {name: '', values: {}},
            {name: '我的模板', values: {tickets: false}},
            null,
        ]);
        expect(templates).toHaveLength(1);
        expect(templates[0].name).toBe('我的模板');
        expect(templates[0].values.tickets).toBe(true);
    });

    it('normalizes partial values with theme fallback', () => {
        const fallback = defaultChartSettingsSnapshot({theme: 'light'});
        const next = normalizeChartSettingsSnapshot({events: false}, fallback);
        expect(next.events).toBe(false);
        expect(next.bodyUp).toBe(fallback.bodyUp);
        expect(next.positionLine).toBe(true);
    });
});
