/** Item 7：几何级精确命中（线段距离 / 多边形内 / 折线容差）✓ */
export interface HitPoint { x: number; y: number }

export function pointSegmentDistance(
    p: HitPoint, a: HitPoint, b: HitPoint,
): number {
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const len2 = dx * dx + dy * dy;
    if (len2 < 1e-12) return Math.hypot(p.x - a.x, p.y - a.y);
    let t = ((p.x - a.x) * dx + (p.y - a.y) * dy) / len2;
    t = Math.max(0, Math.min(1, t));
    return Math.hypot(p.x - (a.x + dx * t), p.y - (a.y + dy * t));
}

export function pointNearSegment(
    p: HitPoint, a: HitPoint, b: HitPoint, tolerance = 5,
): boolean {
    return pointSegmentDistance(p, a, b) <= tolerance;
}

export function pointNearPolyline(
    p: HitPoint, points: HitPoint[], tolerance = 5,
): boolean {
    if (!points.length) return false;
    if (points.length === 1) {
        return Math.hypot(p.x - points[0].x, p.y - points[0].y) <= tolerance;
    }
    for (let i = 0; i < points.length - 1; i += 1) {
        if (pointNearSegment(p, points[i], points[i + 1], tolerance)) {
            return true;
        }
    }
    return false;
}

export function pointInPolygon(p: HitPoint, polygon: HitPoint[]): boolean {
    if (polygon.length < 3) return false;
    let inside = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
        const xi = polygon[i].x, yi = polygon[i].y;
        const xj = polygon[j].x, yj = polygon[j].y;
        const intersect = ((yi > p.y) !== (yj > p.y))
            && (p.x < (xj - xi) * (p.y - yi) / ((yj - yi) || 1e-12) + xi);
        if (intersect) inside = !inside;
    }
    return inside;
}

export function pointNearPolygon(
    p: HitPoint, polygon: HitPoint[], tolerance = 5,
): boolean {
    if (pointInPolygon(p, polygon)) return true;
    if (!polygon.length) return false;
    for (let i = 0; i < polygon.length; i += 1) {
        const a = polygon[i];
        const b = polygon[(i + 1) % polygon.length];
        if (pointNearSegment(p, a, b, tolerance)) return true;
    }
    return false;
}
