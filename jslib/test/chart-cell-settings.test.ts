import { describe, expect, it } from 'vitest';
import {
    cloneChartSettings, globalDefaultsFromSettings,
} from '../src/desk/chart-cell-settings';
import {
    defaultChartSettingsSnapshot, normalizeChartSettingsSnapshot,
} from '../src/desk/chart-settings';

describe('图表设置三层模型：全局默认 + 单图覆盖 ✓', () => {
    it('默认修正：价格坐标普通，背景类型默认（none）', () => {
        const defaults = defaultChartSettingsSnapshot({ theme: 'dark' });
        expect(defaults.extra.axes.mode).toBe('normal');
        expect(defaults.background.mode).toBe('none');
        expect(defaults.crosshair).toBe('normal');
        expect(defaults.tooltip).toBe(false);
        expect(defaults.paneRatio).toBe(3);
    });

    it('旧设置迁移成全局默认：保留旧 chart_view / chart_extra / 颜色 / 叠加层', () => {
        const migrated = globalDefaultsFromSettings({
            chart_view_realtime: {
                crosshair: 'magnet',
                tooltip: true,
                snapIndicator: true,
                background: {
                    mode: 'solid', color1: '#112233', color2: '#0f1115',
                    opacity: 0.5,
                },
                compareCandle: {
                    useDefault: false, opacity: 0.4, bodyUp: '#ff0000',
                },
            },
            chart_extra_realtime: {
                axes: { mode: 'log', autoScale: false },
                layout: { gridDefault: false, gridVert: '#abcdef' },
                colors: { useDefault: false, opacity: 0.5 },
            },
            chart_color_up: '#123456',
            chart_color_down: '#654321',
            position_line: false,
            order_line: false,
            chart_alert_lines: false,
            chart_events_visible: false,
            ta_badge: true,
            watermark: false,
            chart_pane_ratio: 5,
        }, 'realtime', 'dark');
        expect(migrated.crosshair).toBe('magnet');
        expect(migrated.tooltip).toBe(true);
        expect(migrated.snapIndicator).toBe(true);
        expect(migrated.background.mode).toBe('solid');
        expect(migrated.extra.axes.mode).toBe('log');
        expect(migrated.extra.axes.autoScale).toBe(false);
        expect(migrated.extra.layout.gridDefault).toBe(false);
        expect(migrated.extra.layout.gridVert).toBe('#abcdef');
        expect(migrated.bodyUp).toBe('#123456');
        expect(migrated.bodyDown).toBe('#654321');
        expect(migrated.positionLine).toBe(false);
        expect(migrated.orderLine).toBe(false);
        expect(migrated.alertLines).toBe(false);
        expect(migrated.events).toBe(false);
        expect(migrated.taBadge).toBe(true);
        expect(migrated.watermark).toBe(false);
        expect(migrated.paneRatio).toBe(5);
    });

    it('存在 chart_defaults 时以它为准，缺失字段用旧键补齐', () => {
        const defaults = globalDefaultsFromSettings({
            chart_defaults: {
                bodyUp: '#00ff00',
                background: { mode: 'gradient', opacity: 0.3 },
                extra: { axes: { mode: 'percent' } },
            },
            chart_color_up: '#111111',
        }, 'realtime', 'dark');
        expect(defaults.bodyUp).toBe('#00ff00');
        expect(defaults.background.mode).toBe('gradient');
        expect(defaults.extra.axes.mode).toBe('percent');
        // 没有显式设置的新字段回退正常默认
        expect(defaults.paneRatio).toBe(3);
        expect(defaults.crosshair).toBe('normal');
    });

    it('clone 不共享对象，规范化非法值', () => {
        const source = normalizeChartSettingsSnapshot({
            paneRatio: 99,
            crosshair: 'bad',
            compareCandle: { opacity: 9, useDefault: false },
        });
        const copy = cloneChartSettings(source);
        expect(copy.paneRatio).toBe(3);
        expect(copy.crosshair).toBe('normal');
        expect(copy.compareCandle.opacity).toBe(1);
        expect(copy).not.toBe(source);
        expect(copy.extra).not.toBe(source.extra);
        copy.extra.axes.mode = 'log';
        expect(source.extra.axes.mode).toBe('normal');
    });
});
