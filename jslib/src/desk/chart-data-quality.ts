/**
 * 数据质量 / 来源展示（Data Quality / Provenance）。
 *
 * 后端 `market_status.data_quality` / `local_kline.data_quality` /
 * `strategy_result.data_quality` 统一产出同一份结构；这里负责规范化、
 * 文字摘要与详情。
 *
 * ⚠ 图表左下角的「数据：…」徽标已按用户要求（2026-12-24）删除：
 *   与图表右侧栏自选页底部的「数据质量」卡重复 → 只保留右侧栏那份 ✓
 */
export interface DataQuality {
    symbol?: string;
    kind?: string;
    label?: string;
    synthetic?: boolean;
    delayed?: boolean;
    stale?: boolean;
    local?: boolean;
    source?: string;
    source_label?: string;
    bars?: number;
    cycle_seconds?: number;
    first_bar_time?: string;
    last_bar_time?: string;
    age_seconds?: number | null;
    complete?: boolean;
    incomplete?: boolean;
    gap_count?: number;
    missing_bars?: number;
    gaps?: Array<Record<string, unknown>>;
    note?: string;
    checked_at?: number;
}

export function normalizeDataQuality(raw: unknown): DataQuality | null {
    if (!raw || typeof raw !== 'object') return null;
    const src = raw as Record<string, unknown>;
    const label = String(src.label || '').trim();
    if (!label && !src.kind) return null;
    const kind = String(src.kind || 'unknown').toLowerCase();
    return {
        symbol: String(src.symbol || ''),
        kind,
        label: label || kind,
        synthetic: !!src.synthetic || kind === 'synthetic',
        delayed: !!src.delayed || kind === 'delayed',
        stale: !!src.stale,
        local: !!src.local || kind === 'local',
        source: String(src.source || ''),
        source_label: String(src.source_label || ''),
        bars: Number(src.bars) || 0,
        cycle_seconds: Number(src.cycle_seconds) || 0,
        first_bar_time: String(src.first_bar_time || ''),
        last_bar_time: String(src.last_bar_time || ''),
        age_seconds: src.age_seconds === null || src.age_seconds === undefined
            ? null : Number(src.age_seconds),
        complete: src.complete !== false,
        incomplete: !!src.incomplete || src.complete === false,
        gap_count: Number(src.gap_count) || 0,
        missing_bars: Number(src.missing_bars) || 0,
        gaps: Array.isArray(src.gaps)
            ? src.gaps.filter((row): row is Record<string, unknown> =>
                !!row && typeof row === 'object') : [],
        note: String(src.note || ''),
        checked_at: Number(src.checked_at) || 0,
    };
}

export function dataQualitySummary(raw: unknown): string {
    const dq = normalizeDataQuality(raw);
    if (!dq) return '数据质量未知';
    const parts: string[] = [String(dq.label || '未知数据')];
    if (dq.source_label) parts.push(dq.source_label);
    if (dq.bars) parts.push(`${dq.bars} 根`);
    if (dq.last_bar_time) parts.push(`末根 ${dq.last_bar_time}`);
    if (dq.gap_count) parts.push(`缺口 ${dq.gap_count} 处`);
    if (dq.synthetic) parts.push('非真实行情');
    return parts.join(' · ');
}

export function dataQualityDetail(raw: unknown): string {
    const dq = normalizeDataQuality(raw);
    if (!dq) return '';
    const lines: string[] = [];
    lines.push(`数据质量：${dq.label || dq.kind || '未知'}`);
    if (dq.note) lines.push(dq.note);
    if (dq.source_label) lines.push(`数据源：${dq.source_label}`);
    if (dq.bars) lines.push(`K 线根数：${dq.bars}`);
    if (dq.last_bar_time) {
        lines.push(`最后更新：${dq.last_bar_time}`
            + (dq.age_seconds !== null && dq.age_seconds !== undefined
                ? `（${Math.round(Number(dq.age_seconds))} 秒前）` : ''));
    }
    if (dq.first_bar_time) lines.push(`起始时间：${dq.first_bar_time}`);
    if (dq.complete === false) lines.push('完整性：不完整');
    if (dq.gap_count) {
        lines.push(`时间缺口：${dq.gap_count} 处`
            + (dq.missing_bars ? `（缺 ${dq.missing_bars} 根）` : ''));
        for (const gap of (dq.gaps || []).slice(0, 5)) {
            lines.push(`· ${String(gap.from || '')} → ${String(gap.to || '')}`
                + `（缺 ${String(gap.missing ?? '')} 根）`);
        }
    }
    return lines.join('\n');
}
