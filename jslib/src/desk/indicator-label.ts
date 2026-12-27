/**
 * TradingView 风格指标标签（只用于指标行，不影响 OHLC / 策略行）
 *
 * 和经典图例的区别：
 *   - 一个**指标实例**一行（同一指标的 k/d/j 合在一起）；
 *   - 未悬停时：名称 + 参数 + 每条线的最新值；
 *   - 悬停时：名称 + 参数 + 操作按钮（眼睛 / 设置 / 删除 / 更多）。
 */
import { EYE_CLOSED, EYE_OPEN, GEAR } from '../general/legend';
import type { IndicatorLine } from './indicator';
import { ICON_TRASH } from './icons';
import { setHtmlIfChanged, setText } from './schedule-frame';

export interface IndicatorGroup {
    /** 目录 source（`tv:MACD` / `pta_adx` / `pi:cat/file`） */
    source: string;
    /** 实例标识（source#uid） */
    identity: string;
    label: string;
    params: Record<string, unknown>;
    lines: IndicatorLine[];
    /** 参数显示文本，例如 `(60, 14, 12, 26, 9)` */
    paramsText: string;
}

export interface GroupHelpers {
    lineSource: (item: IndicatorLine) => string;
    instanceSource: (item: IndicatorLine) => string;
    sourceLabel: (source: string, fallback?: string) => string;
}

export interface IndicatorLegendCallbacks {
    hidden: Set<string>;
    onToggleGroup: (group: IndicatorGroup, show: boolean) => void;
    onToggleLine: (line: IndicatorLine, show: boolean) => void;
    onSettings: (group: IndicatorGroup, anchor: HTMLElement) => void;
    onDelete: (group: IndicatorGroup) => void;
    onMore: (group: IndicatorGroup, anchor: HTMLElement) => void;
}

/** 一条线的显示名：`k` / `d` / `j` / 系列名 ✓ */
export function indicatorLineLabel(item: IndicatorLine, index = 0): string {
    const explicit = String(
        (item as unknown as { seriesName?: string }).seriesName || '');
    if (explicit) return explicit.split(':').pop() || explicit;
    const key = String(item.key || '');
    const tail = key.split(':').pop() || key;
    return tail || `line${index + 1}`;
}

/** 在升序指标数据里找时间点（小数组线性；大数组二分 O(log n) ✓） */
function pointAtTime(data: unknown[], time: number): unknown {
    if (data.length < 16) {
        return data.find((row) => Number((row as any)?.[0]) === time);
    }
    const first = Number((data[0] as any)?.[0]);
    const last = Number((data[data.length - 1] as any)?.[0]);
    if (!(Number.isFinite(first) && Number.isFinite(last) && first <= last)) {
        return data.find((row) => Number((row as any)?.[0]) === time);
    }
    let low = 0;
    let high = data.length - 1;
    while (low <= high) {
        const mid = (low + high) >>> 1;
        const stamp = Number((data[mid] as any)?.[0]);
        if (stamp === time) {
            // 与原 `find` 一致：重复时间取最前面那个
            let index = mid;
            while (index > 0
                    && Number((data[index - 1] as any)?.[0]) === time) {
                index -= 1;
            }
            return data[index];
        }
        if (stamp < time) low = mid + 1;
        else high = mid - 1;
    }
    return undefined;
}

/** 指标线最新值（没有 → `--`） */
export function indicatorLineValue(item: IndicatorLine,
                                  atTime?: number | null): string {
    // 信号线本身没有数值 → 用原始 marker 的箭头 / 圆点表示，不显示 `--` ✓
    if (item.kind === 'marker') {
        const markers = item.markers || [];
        const marker = markers[markers.length - 1];
        const shape = String(marker?.shape || '');
        if (shape === 'arrowUp') return '↑';
        if (shape === 'arrowDown') return '↓';
        if (shape === 'square') return '■';
        // 没有 markers / 兼容旧 payload → 按信号名判断方向 ✓
        const name = `${item.key || ''} ${item.label || ''}`.toLowerCase();
        if (name.includes('exitshort') || name.includes('exit_short')) {
            return '↑';
        }
        if (name.includes('exitlong') || name.includes('exit_long')) {
            return '↓';
        }
        if (name.includes('short') || name.includes('sell')) return '↓';
        if (name.includes('long') || name.includes('buy')) return '↑';
        return '●';
    }
    const data = item.data || [];
    let point = data[data.length - 1];
    const time = Number(atTime);
    if (Number.isFinite(time)) {
        const matched = pointAtTime(data, time);
        if (matched !== undefined) point = matched;
    }
    // ★ `null` 是「这一根没有值」（后端 NaN 序列化成 null）→ 不能当 0 显示
    //   （`Number(null)` = 0 → 图例永远 0.000 ✗ 用户 2026-12-17）
    const raw = point?.[1];
    if (raw === null || raw === undefined) return '--';
    const value = Number(raw);
    if (!Number.isFinite(value)) return '--';
    const text = value.toFixed(3);
    // 正数用不换行空格占住负号位置，负数 / 正数等宽，标签不会左右跳 ✓
    return value < 0 ? text : ` ${text}`;
}

/** 最后一个点的数值文本（`null` / NaN → `--` ✓ 经典图例行共用） */
export function latestValueText(data: unknown): string {
    const rows = Array.isArray(data) ? data : [];
    const point = rows[rows.length - 1];
    const raw = Array.isArray(point) ? point[1]
        : (point && typeof point === 'object'
            ? (point as { value?: unknown }).value : point);
    if (raw === null || raw === undefined) return '--';
    const value = Number(raw);
    return Number.isFinite(value) ? value.toFixed(3) : '--';
}

/** 参数 → `(60, 14, 12, 26, 9)`（值是对象时取可读文本） */
export function formatIndicatorParams(params?: Record<string, unknown>): string {
    if (!params || !Object.keys(params).length) return '';
    const values = Object.values(params).map((value) => {
        if (typeof value === 'number') {
            return Number.isInteger(value) ? String(value) : String(value);
        }
        if (typeof value === 'boolean') return value ? 'true' : 'false';
        if (value === null || value === undefined) return '';
        return String(value);
    }).filter((value) => value !== '');
    return values.length ? `(${values.join(', ')})` : '';
}

/** 按指标实例把线分组（同一 MACD 的 macd/signal/hist 合成一组 ✓） */
export function groupIndicatorLines(items: IndicatorLine[],
                                    helpers: GroupHelpers): IndicatorGroup[] {
    const groups = new Map<string, IndicatorGroup>();
    for (const item of items || []) {
        const raw = String(item.key || '');
        if (raw.startsWith('st:') || raw.startsWith('editor:')) continue;
        // ★ band/area 是上下轨填充，不是第三条独立数值线；否则会出现多余的
        //   `upper --` / `lower --` ✓
        if (item.kind === 'band' || item.kind === 'table'
                || item.kind === 'vp' || item.kind === 'watermark') {
            continue;
        }
        const source = helpers.lineSource(item);
        if (!source) continue;
        const identity = helpers.instanceSource(item);
        const existing = groups.get(identity);
        if (existing) {
            existing.lines.push(item);
            continue;
        }
        const params = (item.params || {}) as Record<string, unknown>;
        groups.set(identity, {
            source, identity,
            label: helpers.sourceLabel(source, item.label),
            params,
            lines: [item],
            paramsText: formatIndicatorParams(params),
        });
    }
    return [...groups.values()];
}

/** 某个 pane 上的指标组：
 *  - `paneKey = null`：主图（有任意 overlay 线的主图指标）；
 *  - `paneKey = 'xxx'`：副图（有任意非 overlay 线落在该 pane 的指标）。
 *  一个指标若同时有主图线和副图线，则主图、副图两边都会返回 ✓
 */
export function filterIndicatorGroupsForPane(
        groups: IndicatorGroup[],
        paneKey: string | null): IndicatorGroup[] {
    if (paneKey === null) {
        return groups.filter((group) =>
            group.lines.some((line) => line.overlay === true));
    }
    const key = String(paneKey || '');
    if (!key) return [];
    return groups.filter((group) => group.lines.some((line) =>
        !line.overlay && String(line.pane || line.key) === key));
}

function iconSvg(body: string): string {
    return `<svg width="13" height="13" viewBox="0 0 24 24" `
        + `aria-hidden="true">${body}</svg>`;
}

function rowHtml(group: IndicatorGroup, hidden: Set<string>): string {
    const anyHidden = group.lines.some((line) => hidden.has(line.key));
    const allHidden = group.lines.length > 0
        && group.lines.every((line) => hidden.has(line.key));
    const eye = iconSvg(allHidden ? EYE_CLOSED : EYE_OPEN);
    const params = group.paramsText
        ? `<span class="desk-tv-params">${escapeHtml(group.paramsText)}</span>`
        : '';
    const values = group.lines.map((line) => {
        const name = indicatorLineLabel(line,
            group.lines.indexOf(line));
        const value = indicatorLineValue(line);
        return `<span class="desk-tv-value" data-line-key="${escapeAttr(line.key)}"
            title="${escapeAttr(String(line.label || line.key))}">
            <i class="desk-tv-dot" style="background:${escapeAttr(line.color || '#90a4ae')}"></i>
            ${escapeHtml(name)} <b>${escapeHtml(value)}</b></span>`;
    }).join('');
    return `<span class="desk-tv-name">${escapeHtml(group.label)}</span>
        ${params}
        <span class="desk-tv-values">${values}</span>
        <span class="desk-tv-actions">
            <button type="button" class="desk-legend-icon desk-tv-eye${anyHidden ? ' off' : ''}"
                title="${allHidden ? '显示整个指标' : '隐藏整个指标'}">${eye}</button>
            <button type="button" class="desk-legend-icon desk-tv-gear"
                title="修改指标参数">${iconSvg(GEAR)}</button>
            <button type="button" class="desk-legend-icon desk-tv-delete"
                title="删除这个指标">${ICON_TRASH}</button>
            <button type="button" class="desk-legend-icon desk-tv-more"
                title="更多">⋯</button>
        </span>`;
}

const valueNodeCache = new WeakMap<HTMLElement, Map<string, HTMLElement>>();

/** 指标行里 `lineKey → <b>值节点` 的映射缓存（DOM 不变时不重复 querySelectorAll ✓） */
export function indicatorValueNodes(host: HTMLElement): Map<string, HTMLElement> {
    let nodes = valueNodeCache.get(host);
    if (nodes) return nodes;
    nodes = new Map();
    for (const node of Array.from(host.querySelectorAll<HTMLElement>(
        '.desk-tv-value'))) {
        const key = String(node.dataset.lineKey || '');
        const value = node.querySelector('b');
        if (key && value) nodes.set(key, value as HTMLElement);
    }
    valueNodeCache.set(host, nodes);
    return nodes;
}

function collectValueNodes(row: HTMLElement, nodes: Map<string, HTMLElement>): void {
    for (const node of Array.from(row.querySelectorAll<HTMLElement>(
        '.desk-tv-value'))) {
        const key = String(node.dataset.lineKey || '');
        const value = node.querySelector('b');
        if (key && value && !nodes.has(key)) {
            nodes.set(key, value as HTMLElement);
        }
    }
}

/** 渲染 / 原地更新新风格指标标签 ✓ */
export function renderIndicatorLegend(
        host: HTMLElement, groups: IndicatorGroup[], callbacks: IndicatorLegendCallbacks): void {
    const hidden = callbacks.hidden;
    const signature = groups.map((group) => [
        group.identity, group.label, group.paramsText,
        group.lines.map((line) => line.key + ':' + (hidden.has(line.key) ? '0' : '1')).join(','),
    ].join('|')).join('||');
    // 比较商品行也在这个 host 里，但它不是指标 group，不能影响指标行数判断 ✓
    const rows = Array.from(host.children).filter((node) => {
        const element = node as HTMLElement;
        return element.classList?.contains('desk-legend-tv')
            && !element.classList?.contains('desk-legend-compare');
    }) as HTMLElement[];
    if (host.dataset.tvSignature === signature
            && rows.length === groups.length) {
        const valueNodes = indicatorValueNodes(host);
        groups.forEach((group, index) => {
            const row = rows[index];
            if (!row) return;
            for (const line of group.lines) {
                const value = valueNodes.get(String(line.key || ''));
                if (value) setText(value, indicatorLineValue(line));
            }
            const eye = row.querySelector('.desk-tv-eye') as HTMLButtonElement | null;
            const allHidden = group.lines.length > 0
                && group.lines.every((line) => hidden.has(line.key));
            if (eye) {
                eye.classList.toggle('off', allHidden);
                setHtmlIfChanged(eye, iconSvg(allHidden ? EYE_CLOSED : EYE_OPEN));
                eye.title = allHidden ? '显示整个指标' : '隐藏整个指标';
            }
        });
        return;
    }
    host.dataset.tvSignature = signature;
    host.textContent = '';
    const valueNodes = new Map<string, HTMLElement>();
    valueNodeCache.set(host, valueNodes);
    for (const group of groups) {
        const row = document.createElement('div');
        row.className = 'desk-legend-row desk-legend-tv';
        row.dataset.identity = group.identity;
        row.innerHTML = rowHtml(group, hidden);
        collectValueNodes(row, valueNodes);
        const eye = row.querySelector('.desk-tv-eye') as HTMLButtonElement;
        eye?.addEventListener('click', (event) => {
            event.stopPropagation();
            const allHidden = group.lines.every((line) => hidden.has(line.key));
            callbacks.onToggleGroup(group, allHidden);
        });
        const gear = row.querySelector('.desk-tv-gear') as HTMLButtonElement;
        gear?.addEventListener('click', (event) => {
            event.stopPropagation();
            callbacks.onSettings(group, gear);
        });
        const del = row.querySelector('.desk-tv-delete') as HTMLButtonElement;
        del?.addEventListener('click', (event) => {
            event.stopPropagation();
            callbacks.onDelete(group);
        });
        const more = row.querySelector('.desk-tv-more') as HTMLButtonElement;
        more?.addEventListener('click', (event) => {
            event.stopPropagation();
            callbacks.onMore(group, more);
        });
        host.appendChild(row);
    }
}

function escapeHtml(value: string): string {
    return String(value).replace(/[&<>"]/g, (char) => ({
        '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;',
    }[char] || char));
}
function escapeAttr(value: string): string {
    return escapeHtml(value).replace(/'/g, '&#39;');
}
