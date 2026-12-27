/** 第 6 轮 Item 9：截图 / 图片标注坐标校准（像素 → 时间 / 价格）✓ */
export interface ImageCalibrationPoint {
    x: number;
    y: number;
    time: number;
    price: number;
}

export interface ImageCalibration {
    p1: ImageCalibrationPoint;
    p2: ImageCalibrationPoint;
    imageWidth?: number;
    imageHeight?: number;
    createdAt?: number;
}

export interface ChartPoint {
    x: number;
    y: number;
    time: number;
    price: number;
    logical?: number;
}

function finite(value: unknown, fallback = 0): number {
    const n = Number(value);
    return Number.isFinite(n) ? n : fallback;
}

export function normalizeImageCalibration(
    raw: unknown,
): ImageCalibration | null {
    if (!raw || typeof raw !== 'object') return null;
    const data = raw as any;
    const p1 = data.p1, p2 = data.p2;
    if (!p1 || !p2) return null;
    const x1 = finite(p1.x, NaN), y1 = finite(p1.y, NaN);
    const x2 = finite(p2.x, NaN), y2 = finite(p2.y, NaN);
    if (![x1, y1, x2, y2].every(Number.isFinite)) return null;
    if (Math.abs(x2 - x1) < 1e-6 || Math.abs(y2 - y1) < 1e-6) return null;
    return {
        p1: { x: x1, y: y1, time: finite(p1.time),
            price: finite(p1.price) },
        p2: { x: x2, y: y2, time: finite(p2.time),
            price: finite(p2.price) },
        ...(Number.isFinite(Number(data.imageWidth))
            ? { imageWidth: finite(data.imageWidth) } : {}),
        ...(Number.isFinite(Number(data.imageHeight))
            ? { imageHeight: finite(data.imageHeight) } : {}),
        createdAt: finite(data.createdAt, Date.now()),
    };
}

/** 把图片像素坐标映射到图表时间 / 价格 ✓ */
export function mapImagePointToChart(
    px: number, py: number, calibration: ImageCalibration,
): ChartPoint {
    const c = calibration;
    const tx = (px - c.p1.x) / (c.p2.x - c.p1.x);
    const ty = (py - c.p1.y) / (c.p2.y - c.p1.y);
    return {
        x: px, y: py,
        time: c.p1.time + (c.p2.time - c.p1.time) * tx,
        price: c.p1.price + (c.p2.price - c.p1.price) * ty,
    };
}

/** 把图表坐标反算回图片像素（用于绘制对齐后的图片层）✓ */
export function mapChartPointToImage(
    time: number, price: number, calibration: ImageCalibration,
): { x: number; y: number } {
    const c = calibration;
    const tx = c.p2.time === c.p1.time ? 0
        : (time - c.p1.time) / (c.p2.time - c.p1.time);
    const ty = c.p2.price === c.p1.price ? 0
        : (price - c.p1.price) / (c.p2.price - c.p1.price);
    return {
        x: c.p1.x + (c.p2.x - c.p1.x) * tx,
        y: c.p1.y + (c.p2.y - c.p1.y) * ty,
    };
}

/** 根据校准把图片记录的四角映射到图表坐标 ✓ */
export function calibrateImageRecord(
    record: { x?: number; y?: number; width?: number; height?: number;
        [key: string]: any },
    calibration: ImageCalibration,
): Record<string, any> & {
    corners: Array<{ x: number; y: number; time: number; price: number }>;
    center: ChartPoint;
} {
    const x = finite(record.x, 0), y = finite(record.y, 0);
    const w = finite(record.width, calibration.imageWidth || 0);
    const h = finite(record.height, calibration.imageHeight || 0);
    const corners = [
        [x, y], [x + w, y], [x + w, y + h], [x, y + h],
    ].map(([px, py]) => mapImagePointToChart(px, py, calibration));
    return {
        ...record,
        calibration,
        corners,
        center: mapImagePointToChart(x + w / 2, y + h / 2, calibration),
    };
}

/** 由当前图表两根锚点价格 / 时间生成校准信息（截图两点对齐）✓ */
export function buildCalibrationFromAnchors(
    anchors: {
        pixel1: { x: number; y: number };
        pixel2: { x: number; y: number };
        time1: number; price1: number; time2: number; price2: number;
        imageWidth?: number; imageHeight?: number;
    },
): ImageCalibration | null {
    if (!anchors || !anchors.pixel1 || !anchors.pixel2) return null;
    if (Math.abs(anchors.pixel2.x - anchors.pixel1.x) < 1e-6
            || Math.abs(anchors.pixel2.y - anchors.pixel1.y) < 1e-6) {
        return null;
    }
    if (anchors.time2 === anchors.time1
            || anchors.price2 === anchors.price1) return null;
    return {
        p1: { x: anchors.pixel1.x, y: anchors.pixel1.y,
            time: anchors.time1, price: anchors.price1 },
        p2: { x: anchors.pixel2.x, y: anchors.pixel2.y,
            time: anchors.time2, price: anchors.price2 },
        ...(anchors.imageWidth ? { imageWidth: anchors.imageWidth } : {}),
        ...(anchors.imageHeight ? { imageHeight: anchors.imageHeight } : {}),
        createdAt: Date.now(),
    };
}
