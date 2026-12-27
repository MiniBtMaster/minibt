/** Measure / Range 可配置读数（P5）：统一格式化 + 角度 + 箭头辅助 ✓ */
import { ct } from '../desk/chart-text-i18n';

export interface MeasureExtraOptions {
    showPoints?: boolean;
    showTicks?: boolean;
    showFees?: boolean;
    showLeverage?: boolean;
    tickSize?: number;
    pointValue?: number;
    lots?: number;
    feeRate?: number;
    leverage?: number;
}

/** Item 6：测量工具额外读数（点数 / ticks / 手续费 / 杠杆收益）✓ */
export function measureExtraParts(
    options: MeasureExtraOptions | null | undefined,
    price1: number, price2: number,
): string[] {
    const o = options || {};
    const delta = Math.abs(Number(price2) - Number(price1));
    const out: string[] = [];
    const tick = Math.abs(Number(o.tickSize) || 0);
    const ticks = tick > 0 ? delta / tick : 0;
    if (o.showTicks === true && tick > 0) {
        out.push(`${ticks.toFixed(ticks >= 10 ? 0 : 1)} ticks`);
    }
    if (o.showPoints === true && tick > 0) {
        const pv = Math.abs(Number(o.pointValue) || 1);
        out.push(ct(`点数 ${(delta / (tick * pv)).toFixed(2)}`));
    }
    if (o.showFees === true) {
        const pv = Math.abs(Number(o.pointValue) || 1);
        const lots = Math.max(0, Number(o.lots) || 1);
        const rate = Math.max(0, Number(o.feeRate) || 0);
        out.push(ct(`手续费 ${(delta * pv * lots * rate * 2).toFixed(2)}`));
    }
    if (o.showLeverage === true) {
        const base = Number(price1);
        const lev = Math.max(0, Number(o.leverage) || 0);
        if (base && lev > 0) {
            const pct = (Number(price2) - base) / base * 100 * lev;
            out.push(ct(`杠杆 ${pct >= 0 ? '+' : ''}${pct.toFixed(2)}%`));
        }
    }
    return out;
}

export interface ReadoutOptions {
    showPriceRange?: boolean;
    showPercentChange?: boolean;
    showBarsRange?: boolean;
    showDateTimeRange?: boolean;
    showAngle?: boolean;
    showDistance?: boolean;
    startEnd?: 'normal' | 'arrow';
    endEnd?: 'normal' | 'arrow';
    showMiddlePoint?: boolean;
    showPriceLabels?: boolean;
    statsPosition?: 'left' | 'center' | 'right';
    textPosition?: 'left' | 'center' | 'right';
    showAlwaysStats?: boolean;
}

export interface ReadoutStats {
    delta: number;
    percent: number;
    bars: number;
    duration: number;
    angle?: number | null;
}

export function compactReadoutValue(value: number): string {
    if (!Number.isFinite(value)) return '--';
    const abs = Math.abs(value);
    if (abs >= 1000) return value.toFixed(1);
    return value.toPrecision(6).replace(/\.?0+$/, '');
}

export function durationText(seconds: number): string {
    const abs = Math.abs(Number(seconds) || 0);
    if (!abs) return '';
    if (abs >= 86400) {
        return `${(abs / 86400).toFixed(abs >= 864000 ? 0 : 1)}d`;
    }
    if (abs >= 3600) {
        return `${(abs / 3600).toFixed(abs >= 36000 ? 0 : 1)}h`;
    }
    if (abs >= 60) return `${(abs / 60).toFixed(0)}m`;
    return `${abs.toFixed(0)}s`;
}

export function readoutAngleDeg(
    x1: number, y1: number, x2: number, y2: number,
): number {
    return Math.atan2(y1 - y2, x2 - x1) * 180 / Math.PI;
}

/** 按开关拼出读数片段（空数组 = 不显示读数）✓ */
export function readoutParts(
    options: ReadoutOptions | null | undefined,
    stats: ReadoutStats,
): string[] {
    const o = options || {};
    const out: string[] = [];
    const delta = Number(stats.delta) || 0;
    const percent = Number(stats.percent) || 0;
    const sign = delta >= 0 ? '+' : '';
    if (o.showPriceRange === true) {
        out.push(`${sign}${compactReadoutValue(delta)}`);
    }
    if (o.showPercentChange === true) {
        out.push(`${sign}${percent.toFixed(2)}%`);
    }
    if (o.showBarsRange === true) {
        out.push(ct(`${Math.max(1, Math.round(Number(stats.bars) || 1))} 根`));
    }
    if (o.showDateTimeRange === true && stats.duration) {
        out.push(durationText(stats.duration));
    }
    if (o.showAngle === true && stats.angle !== undefined
            && stats.angle !== null && Number.isFinite(stats.angle)) {
        out.push(`${Number(stats.angle).toFixed(1)}°`);
    }
    if (o.showDistance === true) {
        out.push(ct(`${Math.max(0, Math.round(Number(stats.bars) || 1) - 1)} 周期`));
    }
    return out;
}

export function readoutAnchor(
    options: ReadoutOptions | null | undefined,
    left: number, center: number, right: number,
): { x: number; align: 'left' | 'center' | 'right' } {
    const pos = String(options?.statsPosition || 'right');
    if (pos === 'left') return { x: left, align: 'left' };
    if (pos === 'center') return { x: center, align: 'center' };
    return { x: right, align: 'right' };
}

/** 在端点画箭头（从 from 指向 to）✓ */
export function drawArrowHead(
    ctx: CanvasRenderingContext2D,
    fromX: number, fromY: number,
    toX: number, toY: number,
    size: number, color: string,
): void {
    const angle = Math.atan2(toY - fromY, toX - fromX);
    ctx.save();
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(toX, toY);
    ctx.lineTo(toX - size * Math.cos(angle - 0.45),
        toY - size * Math.sin(angle - 0.45));
    ctx.lineTo(toX - size * Math.cos(angle + 0.45),
        toY - size * Math.sin(angle + 0.45));
    ctx.closePath();
    ctx.fill();
    ctx.restore();
}
