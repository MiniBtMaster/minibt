/** 图表设置的全局默认值 / 单图覆盖模型 ✓
 *
 * 三层：
 * 1. 全局固定设置（历史长度 / 性能 / 搜索显示 / 语言…）走 settings 的独立键；
 * 2. 全局默认图表样式（`chart_defaults` 快照）—— 所有图表默认继承；
 * 3. 单图覆盖（每个格子的 `ChartSettingsSnapshot` + custom 标记）—— 只作用于当前格。
 */
import {
    defaultChartSettingsSnapshot, normalizeChartExtra,
    normalizeChartSettingsSnapshot,
    type ChartSettingsSnapshot,
} from './chart-settings';
import {
    defaultChartView, normalizeChartView, type ChartGroup,
} from './chart-view';

export function cloneChartSettings(
        value: ChartSettingsSnapshot): ChartSettingsSnapshot {
    try {
        const raw = JSON.parse(JSON.stringify(value));
        return normalizeChartSettingsSnapshot(raw, value);
    } catch {
        return normalizeChartSettingsSnapshot(value, value);
    }
}

/**
 * 从后端 settings 推导全局默认图表样式（兼容旧键迁移）✓
 *
 * - 有 `chart_defaults` → 以它为准，缺失字段用旧键 / 主题默认补齐；
 * - 没有 `chart_defaults` → 把旧的 `chart_view_*` / `chart_extra_*` 与
 *   chart_color_* / position_line / watermark 等迁移成全局默认；
 * - 默认修正：价格坐标 = 普通；背景类型 = 默认（none）。
 */
export function globalDefaultsFromSettings(
        settings: Record<string, unknown> | null | undefined,
        group: ChartGroup,
        theme: string = 'graphite',
): ChartSettingsSnapshot {
    const s = (settings || {}) as Record<string, unknown>;
    const base = defaultChartSettingsSnapshot({
        theme,
        taBadge: s.ta_badge === true,
    });
    const legacyView = normalizeChartView(
        s[`chart_view_${group}`] !== undefined
            ? s[`chart_view_${group}`] : defaultChartView());
    const legacyExtra = normalizeChartExtra(
        s[`chart_extra_${group}`] !== undefined
            ? s[`chart_extra_${group}`] : base.extra);
    const legacy = normalizeChartSettingsSnapshot({
        extra: {
            ...legacyExtra,
            axes: {
                ...legacyExtra.axes,
                // 没有显式保存过坐标模式 → 默认普通 ✓
                mode: legacyExtra.axes.mode || 'normal',
            },
        },
        bodyUp: String(s.chart_color_up || base.bodyUp),
        bodyDown: String(s.chart_color_down || base.bodyDown),
        tickets: s.ticket_visible_on === true,
        positionLine: s.position_line !== false,
        orderLine: s.order_line !== false,
        alertLines: s.chart_alert_lines !== false,
        events: s.chart_events_visible !== false,
        taBadge: s.ta_badge === true,
        watermark: s.watermark !== false,
        background: {
            ...legacyView.background,
            // 未设置 / 旧默认异常 → 背景类型默认（none）✓
            mode: legacyView.background.mode || 'none',
        },
        crosshair: legacyView.crosshair,
        tooltip: legacyView.tooltip,
        snapIndicator: legacyView.snapIndicator,
        compareCandle: legacyView.compareCandle,
        paneRatio: s.chart_pane_ratio,
    }, base);
    if (s.chart_defaults && typeof s.chart_defaults === 'object') {
        return normalizeChartSettingsSnapshot(s.chart_defaults, legacy);
    }
    return legacy;
}

/** 是否把该格当成“已覆盖全局默认” ✓ */
export function isCellCustomized(flags: boolean[], cell: number): boolean {
    return !!flags[Math.max(0, Math.min(cell, flags.length - 1))];
}
