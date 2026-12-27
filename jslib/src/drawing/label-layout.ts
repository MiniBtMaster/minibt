/** 第 6 轮 Item 8：标签布局（避让 / 自动旋转 / 表格 / 链接 / 图标解析）✓ */
export interface LabelRect {
    x: number; y: number; width: number; height: number;
}

export interface LabelBounds {
    left: number; top: number; right: number; bottom: number;
}

export interface LabelTable {
    rows: string[][];
    columns: number;
}

/** 解析类似 `| 指标 | 值 |\n| RSI | 56 |` 的表格文本 ✓ */
export function parseTableText(text: string): LabelTable | null {
    const lines = String(text || '').split(/\r?\n/)
        .map((line) => line.trim()).filter((line) => line.length > 0);
    if (lines.length < 2) return null;
    const tableLines = lines.filter((line) => line.includes('|'));
    if (tableLines.length !== lines.length && tableLines.length < 2) {
        return null;
    }
    const rows = tableLines.map((line) => line
        .replace(/^\|/, '').replace(/\|$/, '')
        .split('|').map((cell) => cell.trim()))
        .filter((row) => row.some((cell) =>
            cell && !/^:?-{2,}:?$/.test(cell)));
    if (rows.length < 1) return null;
    const columns = Math.max(...rows.map((row) => row.length));
    if (columns < 2) return null;
    return { rows, columns };
}

export interface LabelLink {
    label: string;
    url: string;
}

/** 解析 `[文字](https://...)` 链接（可和其它文本混排）✓ */
export function parseLinkText(text: string): {
    plain: string; links: LabelLink[];
} {
    const links: LabelLink[] = [];
    const plain = String(text || '').replace(
        /\[([^\]]+)\]\(([^)]+)\)/g,
        (_full, label: string, url: string) => {
            links.push({ label: label.trim(), url: url.trim() });
            return label.trim();
        },
    );
    return { plain, links };
}

/** 解析前缀图标：`▲ 突破` / `⚠ 风险` / `[icon:bell] 提醒` ✓ */
export function parseIconPrefix(text: string): {
    icon: string; text: string;
} {
    const source = String(text || '');
    const tag = /^\[icon:([^\]]+)\]\s*(.*)$/i.exec(source);
    if (tag) return { icon: tag[1].trim(), text: tag[2] || '' };
    const first = Array.from(source)[0] || '';
    if (first && /[\u2190-\u21ff\u2300-\u27bf\uf000-\uf8ff\u{1F300}-\u{1FAFF}]/u
            .test(first)) {
        return { icon: first, text: source.slice(first.length).trim() };
    }
    return { icon: '', text: source };
}

export function estimateLabelSize(
    text: string, fontSize = 11, maxWidth = 0,
): { width: number; height: number; lines: number } {
    const lines = String(text || '').split(/\r?\n/);
    const widthPerChar = Math.max(1, Number(fontSize) || 11) * 0.58;
    let maxWidthPx = 0;
    let count = 0;
    for (const line of lines) {
        const chars = Array.from(line).length || 1;
        const raw = chars * widthPerChar;
        if (maxWidth > 0 && raw > maxWidth) {
            const parts = Math.ceil(raw / maxWidth);
            count += parts;
            maxWidthPx = Math.max(maxWidthPx, maxWidth);
        } else {
            count += 1;
            maxWidthPx = Math.max(maxWidthPx, raw);
        }
    }
    const lineHeight = Math.max(1, Number(fontSize) || 11) * 1.45;
    return {
        width: Math.ceil(maxWidthPx + 10),
        height: Math.ceil(count * lineHeight + 6),
        lines: count,
    };
}

function overlapArea(a: LabelRect, b: LabelRect): number {
    const left = Math.max(a.x, b.x);
    const right = Math.min(a.x + a.width, b.x + b.width);
    const top = Math.max(a.y, b.y);
    const bottom = Math.min(a.y + a.height, b.y + b.height);
    if (right <= left || bottom <= top) return 0;
    return (right - left) * (bottom - top);
}

function clampRect(rect: LabelRect, bounds?: LabelBounds): LabelRect {
    if (!bounds) return rect;
    const x = Math.max(bounds.left, Math.min(rect.x,
        Math.max(bounds.left, bounds.right - rect.width)));
    const y = Math.max(bounds.top, Math.min(rect.y,
        Math.max(bounds.top, bounds.bottom - rect.height)));
    return { ...rect, x, y };
}

export interface PlacedLabel extends LabelRect {
    text: string;
}

/** 简单标签避让：与已有矩形重叠时向下 / 向上偏移，限制最大尝试次数 ✓ */
export function placeLabelBoxes(
    labels: Array<{ text: string; rect: LabelRect }>,
    bounds?: LabelBounds,
    gap = 3,
): Array<PlacedLabel & { moved: boolean }> {
    const placed: Array<PlacedLabel & { moved: boolean }> = [];
    for (const item of labels || []) {
        let rect = clampRect({ ...item.rect }, bounds);
        let moved = false;
        for (let attempt = 0; attempt < 10; attempt += 1) {
            const hit = placed.find((other) =>
                overlapArea(rect, other) > 0);
            if (!hit) break;
            moved = true;
            const below = { ...rect, y: hit.y + hit.height + gap };
            const above = { ...rect, y: hit.y - rect.height - gap };
            const inBoundsBelow = !bounds
                || below.y + below.height <= bounds.bottom;
            rect = clampRect(inBoundsBelow ? below : above, bounds);
        }
        placed.push({ ...rect, text: item.text ?? '', moved });
    }
    return placed;
}

/** 计算文本沿画线 / 线段的角度（度）；超过阈值时翻转避免倒置 ✓ */
export function labelRotationAngle(
    p1: { x: number; y: number }, p2: { x: number; y: number },
    maxAngle = 45,
): number {
    let angle = Math.atan2(p2.y - p1.y, p2.x - p1.x) * 180 / Math.PI;
    if (angle > 90) angle -= 180;
    if (angle < -90) angle += 180;
    if (Math.abs(angle) > maxAngle) return 0;
    return angle;
}

/** 整帧标签碰撞缓存：按帧标志自动清理 ✓ */
let frameLabels: Array<{ x: number; y: number; width: number; height: number }> = [];
let frameStamp = 0;
export function beginLabelFrame(stamp?: number): void {
    const next = stamp === undefined ? Date.now() : Number(stamp);
    if (next !== frameStamp) {
        frameStamp = next;
        frameLabels = [];
    }
}

export function registerLabelRect(rect: LabelRect,
    bounds?: LabelBounds): LabelRect {
    const placed = placeLabelBoxes([
        ...frameLabels.map((row, index) => ({
            text: `_${index}`, rect: {
                x: row.x - 100000, y: row.y, width: row.width,
                height: row.height,
            },
        })).slice(0, 0),
        { text: '', rect },
    ], bounds, 2)[0];
    // 手动与已有帧内矩形避让（向下 / 向上尝试）
    let adjusted = { ...rect };
    for (let attempt = 0; attempt < 12; attempt += 1) {
        const hit = frameLabels.find((other) => {
            const left = Math.max(adjusted.x, other.x);
            const right = Math.min(adjusted.x + adjusted.width,
                other.x + other.width);
            const top = Math.max(adjusted.y, other.y);
            const bottom = Math.min(adjusted.y + adjusted.height,
                other.y + other.height);
            return right > left && bottom > top;
        });
        if (!hit) break;
        adjusted = { ...adjusted, y: hit.y + hit.height + 2 };
    }
    frameLabels.push({ x: adjusted.x, y: adjusted.y,
        width: adjusted.width, height: adjusted.height });
    return { ...placed, x: adjusted.x, y: adjusted.y,
        width: adjusted.width, height: adjusted.height };
}

export function resetLabelFrame(): void {
    frameLabels = [];
}
