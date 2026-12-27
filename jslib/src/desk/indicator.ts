/**
 * IndicatorLayer — 7 个常用指标（MA/EMA/BOLL/MACD/KDJ/RSI）。
 *
 * 主图指标（overlay）→ 直接往蜡烛图上加 Line 序列；
 * 副图指标（MACD/KDJ/RSI）→ 图下方**各开一个小 LWC 图**（简单可靠，不依赖
 * lightweight-charts 的 pane API）。
 */
import type { IChartApi, ISeriesApi } from 'lightweight-charts';
// 图例图标（齿轮 / 眼睛）和 miniqt 共用同一套 SVG ✓
import { GEAR } from '../general/legend';
// `bandstyle`（两条线之间填充）用 pylightcharts 自己的 LineFill 原语 ✓
import { LineFill } from '../line-fill/line-fill';
import { normalizeIndicatorKey } from './indicator-key';
import { buildTimeAxis, type ChartTimeAxis } from './chart-time-axis';
import type { IndicatorStyleState } from './indicator-settings';

export interface IndicatorLine {
    key: string;
    label: string;
    overlay: boolean;
    /** `candles` = 蜡烛型指标（OHLC 四列，`candlestyle` 配色 ✓） */
    kind: 'line' | 'hist' | 'candles' | 'marker' | 'vp' | 'heatmap'
        | 'band' | 'table' | 'span'
        | 'watermark';
    color: string;
    /** 来自 `PlotInfo.linestyle[name]`（线宽 / 线型 ✓） */
    lineWidth?: number;
    /** Lightweight Charts 的 `LineStyle`：0 实线 / 1 点 / 2 虚 / 3 长虚 */
    lineStyle?: number;
    /** `line_dash='vbar'` 的柱状：基准价 + 涨跌配色 ✓ */
    base?: number;
    upColor?: string;
    downColor?: string;
    /** `bandstyle`：填充的两条线（item.key ✓） */
    lowerKey?: string;
    upperKey?: string;
    /** `LineStyle.price_line` / `price_label`：右侧价格线 / 价格标签 ✓ */
    priceLine?: boolean;
    priceLabel?: boolean;
    /** 十字线标记（设置菜单「坐标轴」✓） */
    crosshairMarker?: boolean;
    /**
     * ★ 指标线是否可见（`false` = 被图例眼睛 / 设置里的「显示该指标」
     *   隐藏）——**只影响指标线**，指标标签/图例行一直在 ✓
     */
    visible?: boolean;
    /** `PlotInfo.legend=False`：不显示图例行（线照画 ✓） */
    legend?: boolean;
    /** `spanstyle`：水平参考线（数值 + 颜色 + 线型 ✓） */
    spans?: Array<{
        price: number;
        color?: string;
        lineStyle?: number;
        lineWidth?: number;
    }>;
    /** `watermark`：图表大水印（`fontSize` 来自 `WaterMark.font_size` ✓） */
    fontSize?: number;
    /** `tablestyle`：表格内容 / 位置（top-right …）✓ */
    position?: string;
    headings?: string[];
    rows?: string[][];
    /** `PlotInfo` 里的线名（色带按名字找线 ✓） */
    seriesName?: string;
    /** 信号箭头（`kind: 'marker'` 时用 ✓） */
    markers?: Array<{
        time: number;
        position?: 'aboveBar' | 'belowBar' | 'inBar';
        shape?: 'arrowUp' | 'arrowDown' | 'circle' | 'square';
        color?: string;
        text?: string;
        price?: number;
    }>;
    pane?: string;
    data: Array<[number, number | null]>;
    /** 该指标的可调参数（图例 ⚙ 编辑用 ✓） */
    params?: Record<string, unknown>;
    /** 目录里的原始 key（编辑后用 `add_indicator` 重新加 ✓） */
    source?: string;
}

export interface IndicatorPayload {
    type: 'indicator';
    symbol: string;
    items?: IndicatorLine[];
    /** 完整库指标还在后台算（只为 builtin）→ 前端**只加不删** ✓ */
    pending?: boolean;
    /** `last` = 只更新每个指标最后一个点（同根 K 线增量）✓ */
    mode?: 'last';
    /** 第几格（多布局；0 = 主图 ✓） */
    cell?: number;
    /** 只替换策略线（保留该格原有指标）✓ */
    strategyOnly?: boolean;
    /** 策略名（图例显示 ✓） */
    strategy?: string;
    /** 研究图层描述（M4：快照 id / 品种 / 可见状态 ✓） */
    researchLayers?: Array<Record<string, unknown>>;
}

/** 缺口色：透明（LWC 按**线段起点**的颜色决定这段画不画 ✓） */
export const GAP_COLOR = 'rgba(0,0,0,0)';

/**
 * 指标行 `[time, value]` → LWC 折线数据：**裁首尾空点 + 中间缺口补透明点**。
 *
 * LWC v5 的 whitespace 只延长时间轴、并不会断开折线；所以用「缺口点补前值 +
 * 该点颜色透明」让引擎在缺口起点就不画线段，视觉上等价于断线，但始终只有一条
 * 序列（不会复制指标线 / 增加价格标签）✓。
 *
 * * **首尾空点必须裁掉**：策略只回放了一段时，前面成千上万个 NaN 会变成同样
 *   多的透明点，整条线会画不出来（副图 / 图例都在，就是没线 ✗）；
 * * **中间缺口一个都不能丢**：以前空点比例 > 20% 就“整段丢掉空点、用普通数据
 *   画”，于是 `Chandelier_Exit` / `SuperTrend_STRATEGY` 这类「一半 up 一半 dn」
 *   的线（缺口在中间、占一半）会被一条直线从缺口上连过去（用户实测 ✗）。
 */
export function gapLineData(
    rows: Array<[number, number | null | undefined]>,
    color?: string,
): Array<{ time: never; value: number; color?: string }> {
    const finite = (value: number | null | undefined): boolean =>
        value !== null && value !== undefined && Number.isFinite(Number(value));
    let start = 0;
    let end = rows.length;
    while (start < end && !finite(rows[start]?.[1])) start += 1;
    while (end > start && !finite(rows[end - 1]?.[1])) end -= 1;
    if (start >= end) return [];
    let last = Number(rows[start]?.[1]);
    const out: Array<{ time: never; value: number; color?: string }> = [];
    for (let index = start; index < end; index += 1) {
        const row = rows[index];
        const time = Number(row?.[0]) as never;
        if (!finite(row?.[1])) {
            out.push({ time, value: last, color: GAP_COLOR });
            continue;
        }
        last = Number(row?.[1]);
        // ⚠ **有效点不要逐点设色**：LWC 会拿逐点颜色覆盖序列的 `color`，
        //   于是设置卡里改的颜色永远不生效（用户实测：选颜色没反应 ✗）。
        //   缺口点仍然用透明色（引擎按**线段起点颜色**决定画不画）✓
        void color;
        out.push({ time, value: last });
    }
    return out;
}

interface PaneHandle {
    /** 在 `chart.panes()` 里的下标（0 = 主图 ✓） */
    index: number;
    series: Map<string, ISeriesApi<'Line' | 'Histogram'>>;
    height?: number;
    /** LWC 的 pane 包装对象（`chart.panes()` 里按身份找下标 ✓） */
    pane?: unknown;
}

export class IndicatorLayer {
    private readonly panes = new Map<string, PaneHandle>();
    /** 当前这一份 items 里**还有可见线**的副图（paneKey）✓ */
    private paneVisible = new Set<string>();
    private readonly overlaySeries = new Map<string, ISeriesApi<'Line'>>();
    private lastItems: IndicatorLine[] = [];
    /** 每个线条上一次的「显示区域」（主图 true / 副图 false ✓） */
    private readonly overlayState = new Map<string, boolean>();
    /** 信号箭头的载体序列 / markers 原语 ✓ */
    private readonly markerSeries = new Map<string, ISeriesApi<'Line'>>();
    private readonly markerPrimitive = new Map<string, { setMarkers: (m: unknown[]) => void }>();
    /** 交易信号的自定义序列（`kind: 'shapes'`）✓ */
    private readonly shapeSeries = new Map<string, unknown>();
    /** 箭头 / 自定义序列上一次写进去的内容指纹 → **没变就不重设**（不闪 ✓） */
    private readonly shapeSig = new Map<string, string>();
    private readonly markerSig = new Map<string, string>();
    /** 当前格的 K 线（由页面 `setBars()` 同步；保留给其它指标 ✓） */
    private bars: Array<{ time: number; low?: number; high?: number;
                          close?: number }> = [];
    protected readonly barsRef = () => this.bars;
    /** 蜡烛型指标的序列（**主图/副图**都可能；删除走 `chart.removeSeries` ✓） */
    private readonly candleSeries = new Map<string, {
        series: ISeriesApi<'Line'>; pane: number;
    }>();

    /** `bandstyle` 填充：key → 挂在上面那条线上的原语 ✓ */
    private readonly bands = new Map<string, { upper: unknown;
        fill: unknown }>();
    /** 拖动过的表格位置（key → 相对图表左上角的像素 ✓） */
    private readonly tableOffsets = new Map<string, { x: number; y: number }>();
    /** `watermark` 水印节点：key → 元素 ✓ */
    private readonly watermarks = new Map<string, HTMLDivElement>();
    /** `spanstyle` 水平参考线：key → 已画的线（重画前先删 ✓） */
    private readonly spans = new Map<string, Array<{
        series: { removePriceLine?: (line: unknown) => void };
        handle: unknown;
    }>>();
    /** 参考线内容签名（价格 / 颜色 / 线型变了要重画 ✓） */
    private readonly spanSig = new Map<string, string>();
    /** `tablestyle`：key → 覆盖在图上的小表格 ✓ */
    private readonly tables = new Map<string, HTMLDivElement>();

    /** 图例行（pylightcharts `Legend`，自带眼睛 SVG ✓） */
    private readonly legendRows = new Map<string, {
        row: HTMLDivElement; gear: HTMLButtonElement; series: unknown;
    }>();

    /** ⚙ 打开设置菜单（由 ChartPage 提供 ✓） */
    onSettings: ((item: IndicatorLine, anchor: HTMLElement) => void) | null
        = null;
    /** 原生图例眼睛 → 页面的 toggleIndicator（VP 画布也要跟着隐藏 ✓） */
    onToggle: ((item: IndicatorLine) => void) | null = null;

    /** ★ 图例设置里改过的样式（后端每次全量推送时重新套上去 ✓） */
    private readonly styleOverrides = new Map<string, Partial<IndicatorStyleState>>();

    constructor(
        private readonly hostElement: HTMLDivElement,
        private readonly getMainChart: () => IChartApi | null,
        private readonly theme: () => {
            background: string; text: string; up?: string; down?: string;
        },
        /** 该格主图的 `handler.legend`（pylightcharts 原生图例 ✓） */
        private readonly getLegend: () => {
            makeSeriesRow?: Function;
            _lines?: Array<{ row?: HTMLDivElement; series?: unknown }>;
        } | null = () => null,
        /** pylightcharts `Handler`（自定义序列：交易信号箭头 ✓） */
        private readonly getHandler: () => {
            createCustomSeries?: Function;
        } | null = () => null,
    ) {
        // 副图不再需要自己的 DOM 容器（pane 在主图里 ✓），这里只留个引用
        this.element = this.hostElement;
    }

    /** 面板宿主（旧副图容器；现在只做调试引用 ✓） */
    private readonly element: HTMLDivElement;

    /** 每条线的**最后一个有效值**：增量推空点时用它补「前值 + 透明色」✓ */
    private readonly lastValues = new Map<string, number>();

    /** 线 / 柱的 `setData` 数据（统一处理 NaN 缺口，见 {@link gapLineData} ✓） */
    private _lineDataFor(item: IndicatorLine, color?: string):
        Array<{ time: never; value: number; color?: string }> {
        const rows = item.data || [];
        // ★ 时间轴压缩：指标点的时间（真实）→ 画布时间，否则线和 K 线对不上 ✗
        const mapped = this._mapRows(rows) as Array<
            [number, number | null | undefined]>;
        return gapLineData(mapped, color);
    }

    /** 增量更新：同一根 K 线内后端只推最后一个点 ✓ */
    applyLast(payload: IndicatorPayload): void {
        for (const item of payload.items || []) {
            const rows = item.data || [];
            const known = this.lastItems.find((entry) => entry.key === item.key);
            // ★ 信号箭头 / 自定义序列的**尾部增量**：只合并新点、只重画这一条
            //   （以前每次都整段 `setData` 全历史箭头 → 图上箭头一闪一闪 ✗）
            const sig = item as unknown as {
                markersTail?: unknown[]; shapeRowsTail?: unknown[];
            };
            if (known && (sig.markersTail?.length || sig.shapeRowsTail?.length)) {
                this._mergeSignalTail(known, sig.markersTail, sig.shapeRowsTail);
            }
            if (known && rows.length) {
                const data = known.data || (known.data = []);
                // 新 K 线 / 断线补齐时 rows 可能 >1，必须全部合并 ✓
                for (const row of rows) {
                    if (!row || row[0] === undefined) continue;
                    if (data.length && data[data.length - 1]?.[0] === row[0]) {
                        data[data.length - 1] = row;
                    } else if (!data.length
                        || row[0] > (data[data.length - 1]?.[0] ?? 0)) {
                        data.push(row);
                    } else {
                        const index = data.findIndex((entry) =>
                            entry?.[0] === row[0]);
                        if (index >= 0) data[index] = row;
                    }
                }
            }
            if (!rows.length) continue;
            for (const last of rows as unknown as Array<
                [number, number | number[]]>) {
                const rawTime = Number(last?.[0]);
                if (!Number.isFinite(rawTime)) continue;
                const time = this._chartTime(rawTime);
                if (item.kind === 'candles') {
                    const ohlc = (last[1] as number[]) || [];
                    if (ohlc.length < 4 || !Number.isFinite(Number(ohlc[3]))) {
                        continue;
                    }
                    const entry = this.candleSeries.get(item.key);
                    const series = entry?.series as unknown as {
                        update?: (row: unknown) => void;
                    } | undefined;
                    series?.update?.({
                        time: time as never,
                        open: Number(ohlc[0]),
                        high: Number(ohlc[1]),
                        low: Number(ohlc[2]),
                        close: Number(ohlc[3]),
                    });
                    continue;
                }
                // 线 / 柱：逐根 update（同根 1 根；新 K 线至少 2 根）
                const raw = last[1];
                const series = this._seriesOf(item.key) as unknown as {
                    update?: (row: unknown) => void;
                } | null;
                if (!series?.update) continue;
                const value = Number(raw);
                if (raw === null || raw === undefined
                    || !Number.isFinite(value)) {
                    // ★ 空点也要 update：补一个「前值 + 透明色」的缺口点。
                    //   以前这里直接 `continue`，下一根有效点会从**上一个有效点**
                    //   直接连过来（缺口两侧被一条直线连上 ✗，Chandelier_Exit 实测）：
                    //   LWC 的 `update()` 同样按**线段起点颜色**决定画不画，所以缺口点
                    //   必须是透明的，且必须真的写进序列数据里 ✓
                    const previous = this.lastValues.get(item.key);
                    if (previous !== undefined) {
                        series.update({
                            time: time as never, value: previous,
                            color: GAP_COLOR,
                        });
                    }
                    continue;
                }
                this.lastValues.set(item.key, value);
                const point: Record<string, unknown> = {
                    time: time as never, value,
                };
                if (item.kind === 'hist') {
                    point.color = value >= (Number(item.base) || 0)
                        ? (item.upColor || this.theme().up || item.color)
                        : (item.downColor || this.theme().down || item.color);
                }
                series.update(point);
            }
        }
    }

    /** 把「箭头尾部」并进指标项，然后只重画这一条 ✓ */
    private _mergeSignalTail(target: IndicatorLine, markersTail?: unknown[],
                             shapeRowsTail?: unknown[]): void {
        const timeOf = (row: unknown): number => {
            if (row && typeof row === 'object') {
                const object = row as { time?: unknown; 0?: unknown };
                const value = object.time !== undefined ? object.time : object[0];
                return Number(value);
            }
            return Number.NaN;
        };
        const merge = (current: unknown[] | undefined, tail: unknown[] | undefined):
            unknown[] | undefined => {
            if (!tail || !tail.length) return current;
            const rows = Array.isArray(current) ? current.slice() : [];
            for (const row of tail) {
                const time = timeOf(row);
                const index = Number.isFinite(time)
                    ? rows.findIndex((entry) => timeOf(entry) === time)
                    : -1;
                if (index >= 0) rows[index] = row;
                else rows.push(row);
            }
            return rows;
        };
        const item = target as unknown as {
            markers?: unknown[]; shapeRows?: unknown[] };
        const markers = merge(item.markers, markersTail);
        if (markers) item.markers = markers;
        const shapes = merge(item.shapeRows, shapeRowsTail);
        if (shapes) item.shapeRows = shapes;
        if (shapeRowsTail?.length && shapes) {
            this._applyShapeRows(target, shapes);
        } else if (markersTail?.length) {
            this._applyMarkers(target);
        }
    }

    /**
     * 全量数据只在**历史没变**时改成 `update(last)`。
     *
     * 后端每秒会重推整套线；如果每次都 `setData`，挂在序列上的 `LineFill`
     * 色带会跟着整段重绘，实时图上看起来一闪一闪。比较前面的点，只有最后
     * 一根变化时走 `update()`，色带保持连续 ✓
     */
    private _setSeriesData(series: {
        data?: () => unknown[];
        setData?: (rows: unknown[]) => void;
        update?: (row: unknown) => void;
    }, data: unknown[]): void {
        const current = (typeof series.data === 'function'
            ? series.data() : []) as Array<Record<string, unknown>>;
        if (current.length && current.length === data.length
            && typeof series.update === 'function') {
            let samePrefix = true;
            for (let index = 0; index < data.length - 1; index += 1) {
                const oldPoint = current[index] || {};
                const newPoint = (data[index] || {}) as Record<string, unknown>;
                if (oldPoint.time !== newPoint.time
                    || oldPoint.value !== newPoint.value) {
                    samePrefix = false;
                    break;
                }
            }
            if (samePrefix) {
                const oldLast = current[current.length - 1] || {};
                const newLast = (data[data.length - 1] || {}) as
                    Record<string, unknown>;
                const sameLast = oldLast.time === newLast.time
                    && oldLast.value === newLast.value
                    && oldLast.color === newLast.color;
                if (!sameLast) series.update(newLast);
                return;
            }
        }
        series.setData?.(data);
    }

    /** 全量替换（后端每次推整套线 ✓） */
    apply(payload: IndicatorPayload): void {
        let items = payload.items || [];
        // ★ v1.3.7-111：补丁的合约变了（切合约的迟到 / 漏清路径）→ 先把
        //   旧序列整体拆掉，否则旧合约的停止线 / 指标会留在新图上 ✗
        const symbol = String((payload as unknown as { symbol?: string })
            .symbol || '');
        if (symbol && this.payloadSymbol && symbol !== this.payloadSymbol) {
            this._dropEverything();
        }
        if (symbol) this.payloadSymbol = symbol;
        // ★ 价格闸门：主图叠加线上如果**没有一个点**落在当前 K 线价格带里，
        //   那它一定不属于当前标的（用户实测：旧合约 800 的线把 9000 的图压扁 ✗）
        const before = items.length;
        items = items.filter((item) => this._fitsBand(item));
        if (items.length !== before) {
            const dropped = (payload.items || []).filter(
                (item) => !items.includes(item)).map((item) => item.key);
            console.info(`[indicator] 丢弃不属于当前标的的序列：${dropped.join(',')}`);
        }
        // ★ 先把用户隐藏 / 颜色等覆盖套上，再判断副图是否有可见线
        //   （后端每秒全量推送的 item 默认 visible=true，不能提前判断 ✗）
        for (const item of items) this._applyStyleOverride(item);
        // ★ 只有**本次确实有 shapeRows** 的信号项才保留自定义序列；
        //   否则旧的箭头/旧锚点会一直留在图上并把价格轴拉回旧尺度 ✗
        const shapeFamilies = new Set(items.filter((item) =>
            item.kind === 'marker'
            && ((item as unknown as {shapeRows?: unknown[]}).shapeRows || [])
                .length > 0).map((item) => this._family(item.key)));
        // ★ 副图显示条件：该 pane 里至少有一条**可见**的指标线
        this.paneVisible = new Set();
        for (const item of items) {
            if (item.overlay) continue;
            if (item.visible === false) continue;
            this.paneVisible.add(item.pane || item.key);
        }
        // 后台还在算（custom 指标）→ 这一拍**不要删**已有的副图/序列，
        // 否则“删了又加”会让副图无限增长（用户实测 ✗）
        const keepMissing = !!payload.pending;
        this.lastItems = items;
        void this.element;                 // 保留宿主引用（调试用 ✓）
        const overlayKeys = new Set(items.filter((item) => item.overlay)
            .map((item) => item.key));
        // ★ 显示区域变了（主图 ↔ 副图）→ 先把旧序列拆掉，下面重建 ✓
        for (const item of items) {
            const before = this.overlayState.get(item.key);
            if (before !== undefined && before !== item.overlay) {
                if (before) {
                    const series = this.overlaySeries.get(item.key);
                    if (series) {
                        try {
                            this.getMainChart()?.removeSeries(series);
                        } catch { /* ignore */ }
                        this.overlaySeries.delete(item.key);
                    }
                } else {
                    const paneKey = item.pane || item.key;
                    const handle = this.panes.get(paneKey);
                    const series = handle?.series.get(item.key);
                    if (series && handle) {
                        try {
                            this.getMainChart()?.removeSeries(series as never);
                        } catch { /* ignore */ }
                        handle.series.delete(item.key);
                    }
                }
                this._dropLegendRow(item.key);
            }
            this.overlayState.set(item.key, !!item.overlay);
        }
        const paneKeys = new Set(items.filter((item) => !item.overlay)
            .map((item) => item.pane || item.key));

        // ★ `pending`（完整库还在后台算）→ **副图不删**（否则每秒删了又加会疯长）；
        //   但**序列要按 `items + pending_keys` 清理** —— 否则已删掉的指标会一直
        //   留在图上（用户实测：格 1 还挂个大写 `tqta_MACD`，菜单里又没有 ✗）
        const pendingKeys = new Set(
            ((payload as unknown as { pending_keys?: string[] }).pending_keys
                || []).filter(Boolean));
        const aliveKeys = new Set(items.map((item) => item.key));
        const aliveFamilies = new Set(items.map((item) => this._family(item.key)));
        if (keepMissing) {
            for (const key of pendingKeys) aliveKeys.add(key);
        }
        {
        // 删掉不再需要的（主图 + 副图）
        for (const [key, series] of this.overlaySeries) {
            if (!overlayKeys.has(key)) {
                try {
                    this.getMainChart()?.removeSeries(series);
                } catch { /* ignore */ }
                this.overlaySeries.delete(key);
                this._dropLegendRow(key);
            }
        }
        // ★ 图例行是按**家族名**存的（`ma20` / `adaptivetrendtrailtrend`）→
        //   和 `aliveFamilies` 比，不能拿原始 key 比（否则每拍都全删再重建 ✗）
        for (const key of [...this.legendRows.keys()]) {
            if (!aliveFamilies.has(key)) this._dropLegendRow(key);
        }
        for (const [key, entry] of [...this.candleSeries]) {
            if (aliveKeys.has(key)) continue;
            try {
                this.getMainChart()?.removeSeries(entry.series as never);
            } catch { /* ignore */ }
            this.candleSeries.delete(key);
        }
        for (const key of [...this.shapeSeries.keys()]) {
            if (aliveFamilies.has(key) && shapeFamilies.has(key)) continue;
            this._dropShapeSeries(key);
        }
        for (const [key, series] of [...this.markerSeries]) {
            if (aliveKeys.has(key) || aliveFamilies.has(key)) continue;
            try {
                this.getMainChart()?.removeSeries(series);
            } catch { /* ignore */ }
            this.markerSeries.delete(key);
            this.markerPrimitive.delete(key);
        }
        // ★ 原生图例清扫（见 `_pruneNativeLegend`）
        this._pruneNativeLegend();
        // 删掉不再需要的副图：**从后往前**删（后面的下标不受前面影响 ✓）
        // ★ 以前直接 `removePane(handle.index)`：LWC 在「pane 里的序列被删光」
        //   时会**自己**把空 pane 收掉 → 下标整体前移，再按旧下标删就会删掉
        //   **下一个副图**（用户实测：删第一个副图，另一个跟着消失 ✗）
        // ★ v1.3.7-109：pending 时也允许删**只剩残留线的副图** ——
        //   判断标准改看「pane 里的序列是否全都不是本次要的」
        //   （`aliveKeys` = items + pending_keys），这样被删掉的 `tqta_MACD`
        //   不会连副图带线一起赖在图上 ✗
        const dropped = [...this.panes.entries()]
            .filter(([pane, handle]) => {
                const keys = [...(handle.series?.keys?.() || [])];
                const staleOnly = keys.length === 0
                    || keys.every((key) => !aliveKeys.has(key));
                return staleOnly || (!keepMissing && !paneKeys.has(pane));
            })
            .map(([pane]) => pane);
        dropped.sort((left, right) => this._paneIndex(
            this.panes.get(right) as PaneHandle)
            - this._paneIndex(this.panes.get(left) as PaneHandle));
        for (const pane of dropped) {
            const handle = this.panes.get(pane);
            if (handle) this._removePane(pane, handle);
        }
        }   // ← 序列清理（panic: pending 时按 items + pending_keys 保留）

        void this.theme;
        // ★ 色带必须等**两条线都建好**后再挂 LineFill：
        //   以前在循环前调用 `_applyBands()`，此时 `_seriesOf(lowerKey)`
        //   还是 null → ScalpingPullBackTool 的 pacU/pacL 灰色带永远不显示 ✗。
        for (const item of items) {
            if (item.kind === 'band' || item.kind === 'table'
                || item.kind === 'span' || item.kind === 'watermark') continue;
            const lineData = this._lineDataFor(item, item.color);
            // 记住最后一个有效值：实时增量推空点时用它补缺口点 ✓
            const tail = lineData[lineData.length - 1];
            if (tail && Number.isFinite(tail.value)) {
                this.lastValues.set(item.key, tail.value);
            } else {
                this.lastValues.delete(item.key);
            }
            // ★ 信号箭头：不需要线条数据，只要一个「载体序列」挂 markers ✓
            // ★ 信号箭头：有 `rows` 且拿到 Handler → 用**自定义序列**
            //   （原生 marker 不计入缩放、回放截不掉 ✗）
            const rows = (item as unknown as { shapeRows?: unknown[] }).shapeRows || [];
            if (item.kind === 'marker' && rows.length
                && this._applyShapeRows(item, rows)) {
                continue;
            }
            if (item.kind === 'marker') {
                // ★ 新补丁没有 shapeRows（例如切到实际对数后该指标不再产生信号）
                //   → 必须把旧的 custom series 真正删掉；否则旧信号的价格锚点
                //   还参与主图自动缩放，新 K 线会被压扁在底部 ✗
                this._dropShapeSeries(this._family(item.key));
                if (!item.overlay && !this.paneVisible.has(
                        item.pane || item.key)) continue;
                this._applyMarkers(item);
                continue;
            }
            // ★ 蜡烛型指标**自己管理序列**（主图叠加 / 副图都支持）：
            //   以前的 overlay 分支固定建 LineSeries → 蜡烛叠主图什么也看不到 ✗
            if (item.kind === 'candles') {
                if (!item.overlay && !this.paneVisible.has(
                        item.pane || item.key)) continue;
                this._applyCandleSeries(item);
                continue;
            }
            // ★ 成交量分布：**改由 `vp-overlay.ts` 的 canvas 层绘制** ✓
            //   （custom series 的锚点只能挂在真实 K 线上 → 永远贴最后一根 ✗）
            if (item.kind === 'vp' || item.kind === 'heatmap') {
                this._applyVpAnchorValues(item);
                // ★ canvas 层绘制；但**图例行**仍要建（左上角要有指标名 ✓）
                this._syncLegendRow(item, this._vpAnchorSeries());
                continue;
            }
            if (!lineData.length) continue;
            if (item.overlay) {
                let series = this.overlaySeries.get(item.key);
                const chart = this.getMainChart();
                if (!chart) continue;
                if (!series) {
                    series = chart.addSeries(
                        (window as never as {
                            LightweightCharts: { LineSeries: never },
                        }).LightweightCharts.LineSeries as never,
                        {
                            color: item.color,
                            // ★ 线宽 / 线型来自 `PlotInfo.linestyle`（副图早就用了，
                            //   主图以前写死 1 + 实线 → 虚线和线宽全丢 ✗）
                            lineWidth: Math.min(4, Math.max(1,
                                Number(item.lineWidth) || 1)),
                            lineStyle: Number(item.lineStyle) || 0,
                            // `LineStyle.price_line/price_label`（minibt 默认开 ✓）
                            priceLineVisible: item.priceLine !== false,
                            lastValueVisible: item.priceLabel !== false,
                            crosshairMarkerVisible: item.crosshairMarker !== false,
                            // ★ 被「显示该指标 / 眼睛」隐藏过的线：重建后仍是隐藏 ✓
                            visible: item.visible !== false,
                        } as never,
                    ) as unknown as ISeriesApi<'Line'>;
                    this.overlaySeries.set(item.key, series);
                }
                // 同一指标重加（换参数 / 主题）时线宽线型也要刷新 ✓
                (series as unknown as { applyOptions?: Function })
                    .applyOptions?.({
                        color: item.color,
                        lineWidth: Math.min(4, Math.max(1,
                            Number(item.lineWidth) || 1)),
                        lineStyle: Number(item.lineStyle) || 0,
                        visible: item.visible !== false,
                    });
                this._setSeriesData(series as never, lineData as never);
                this._syncLegendRow(item, series);
                continue;
            }
            // ★ 一个指标一个副图：`pane` 相同就复用（没有 pane 才退回 key ✓）
            const paneKey = item.pane || item.key;
            // 这个副图的线**全部隐藏** → 不建副图（标签 / 眼睛仍保留 ✓）
            if (!this.paneVisible.has(paneKey)) continue;
            let handle = this.panes.get(paneKey);
            if (!handle) {
                handle = this._addPane();
                this.panes.set(paneKey, handle);
            }
            let series = handle.series.get(item.key);
            if (!series) {
                series = this._addSeriesToPane(handle, item);
                handle.series.set(item.key, series);
            } else {
                // ★ 设置卡改过的样式（颜色 / 线宽 / 线型）在后端每次全量
                //   推送后都要重新套上：以前只有「建序列那一次」用 item.color，
                //   副图序列重建 / 改参数后就回到默认色（用户实测：颜色不生效 ✗）
                (series as unknown as { applyOptions?: Function })
                    .applyOptions?.({
                        color: item.color,
                        lineWidth: Math.min(4, Math.max(1,
                            Number(item.lineWidth) || 1)),
                        lineStyle: Number(item.lineStyle) || 0,
                        priceLineVisible: item.priceLine !== false,
                        lastValueVisible: item.priceLabel !== false,
                        crosshairMarkerVisible: item.crosshairMarker !== false,
                        // ★ 隐藏状态要跟着走，否则副图线“自己又出来” ✗
                        visible: item.visible !== false,
                        // 柱底基线（`LineStyle.vbar_base`，改了参数要跟着变 ✓）
                        ...(item.kind === 'hist' && item.base !== undefined
                            && item.base !== null
                            && Number.isFinite(Number(item.base))
                            ? { base: Number(item.base) } : {}),
                    } as never);
            }
            // 柱状（`line_dash='vbar'`）：基准价上下颜色不同（MACD 柱 ✓）
            const histData = item.kind === 'hist'
                ? lineData.map((point) => (point.color
                    ? point          // 缺口点：保留透明色（否则缺口里冒出平值柱子 ✗）
                    : {
                        ...point,
                        // 涨/跌两色：指标自己配了就用它，否则跟主题 ✓
                        color: point.value >= (Number(item.base) || 0)
                            ? (item.upColor || this.theme().up || item.color)
                            : (item.downColor || this.theme().down || item.color),
                    }))
                : lineData;
            this._setSeriesData(
                series as never,
                (item.kind === 'hist' ? histData : lineData) as never);
            this._syncLegendRow(item, series);
        }
        // ★ 线都建好后再挂色带（此时 upper/lower series 才存在 ✓）
        this._applyBands(items);
        // ★ 表格 / 参考线最后画：
        //   * 表格要让开图例行 → 得等 `legendRows` 建好；
        //   * 参考线要挂到**对应 pane** 的序列上 → 得等副图序列建好 ✓
        this._applyTables(items);
        this._applySpans(items);
        this._applyWatermarks(items);
        // ★ 最后一个可见线被眼睛 / 设置关掉 → 立刻收起空副图
        //   （`pending` 时后端只是暂时没算完，不能误删副图 ✓）
        if (!keepMissing) this._syncPaneVisibility();
        // ★ 最后一道防线：同名图例行只留一行（历史残留 / 自动建的都清掉 ✓）
        this._dedupeNativeLegend();
    }

    /** 副图里没有可见线了 → `removePane`（标签 / 眼睛状态仍保留 ✓） */
    private _syncPaneVisibility(): void {
        // 从后往前删：删前面的 pane 会让后面的下标整体前移 ✓
        const targets = [...this.panes.entries()]
            .filter(([paneKey]) => !this.paneVisible.has(paneKey))
            .sort((left, right) => this._paneIndex(right[1])
                - this._paneIndex(left[1]));
        for (const [paneKey, handle] of targets) {
            this.panes.delete(paneKey);       // 先摘掉，避免重入时重复删 ✓
            this._removePane(paneKey, handle);
        }
    }

    /** 副图下标 → pane key（主图返回 null；找不到时给稳定兜底 key ✓） */
    paneKeyAt(index: number): string | null {
        const at = Number(index);
        if (!Number.isFinite(at) || at <= 0) return null;
        for (const [key, handle] of this.panes) {
            if (this._paneIndex(handle) === at) return key;
        }
        return `#pane:${Math.round(at)}`;
    }

    /** pane key → 该副图里的第一条可用序列（副图画线挂载用 ✓） */
    paneSeries(paneKey: string): ISeriesApi<'Line' | 'Histogram'> | null {
        const key = String(paneKey || '');
        if (!key) return null;
        const fallback = /^#pane:(\d+)$/.exec(key);
        if (fallback) return this.paneSeriesAt(Number(fallback[1]));
        const handle = this.panes.get(key);
        if (!handle) return null;
        const list = [...handle.series.values()];
        if (!list.length) return null;
        return list.find((series) => {
            try {
                return series.options?.().visible !== false;
            } catch { return true; }
        }) || list[0];
    }

    /** 副图下标 → 该副图里的第一条可用序列 ✓ */
    paneSeriesAt(index: number): ISeriesApi<'Line' | 'Histogram'> | null {
        const at = Number(index);
        if (!Number.isFinite(at) || at <= 0) return null;
        for (const handle of this.panes.values()) {
            if (this._paneIndex(handle) !== at) continue;
            const list = [...handle.series.values()];
            if (list.length) return list[0];
        }
        try {
            const pane = this.getMainChart()?.panes?.()?.[at] as unknown as {
                getSeries?: () => ISeriesApi<'Line' | 'Histogram'>[];
            } | undefined;
            const list = pane?.getSeries?.() || [];
            return list[0] || null;
        } catch { return null; }
    }

    private _removePane(paneKey: string, handle: PaneHandle): void {
        const chart = this.getMainChart();
        const count = (): number => {
            try {
                return chart?.panes?.()?.length ?? 0;
            } catch { return 0; }
        };
        const index = this._paneIndex(handle);
        const before = count();
        for (const series of handle.series.values()) {
            try {
                chart?.removeSeries(series);
            } catch { /* ignore */ }
        }
        handle.series.clear();
        this.panes.delete(paneKey);
        // ★ 副图被删掉时，**挂在它里面的蜡烛型指标**（CumulativeDeltaVolume 等
        //   `kind:'candles'`）的序列已经被 chart 一并删掉了，但 `candleSeries`
        //   缓存还留着"死序列" → 眼睛再次打开时走"已存在"分支，往死序列上
        //   setData 静默失败 → 副图在、蜡烛不见了（用户实测 2026-11-18 ✗）
        //   → 这里把该副图的蜡烛缓存清掉，下次 apply 会重新创建 ✓
        for (const [key, entry] of [...this.candleSeries]) {
            if (entry.pane === index) {
                // ⚠ 只清**序列缓存**，绝不能删图例行 —— 眼睛就是"隐藏副图、
                //   标签留着"，删了标签就再也点不回来了（用户实测 2026-11-18 ✗）
                this.candleSeries.delete(key);
            }
        }
        // ★ 序列删光后 LWC 可能**已经自己**把空 pane 收掉（`preserveEmpty=false`）
        //   → 这时再 `removePane(旧下标)` 会删掉**下一个**副图（用户实测 ✗）。
        //   ⚠ `count() >= before` 不够：`removeSource()` 在调用本方法**之前**
        //   已经把序列删掉，pane 可能已自动回收，此时 count 恰好等于 before
        //   → 仍然会误删下一个副图。必须按 handle.pane **身份**确认它还在！
        let stillPresent = count() >= before;
        if (handle.pane) {
            try {
                stillPresent = (chart?.panes?.() || []).indexOf(
                    handle.pane as never) >= 0;
            } catch { /* ignore */ }
        }
        if (stillPresent) {
            try {
                (chart as unknown as {
                    removePane?: (index: number) => void;
                })?.removePane?.(index);
            } catch { /* ignore */ }
        }
        for (const other of this.panes.values()) {
            // 有 pane 对象 → `_paneIndex()` 会按实际位置重算 ✓；
            // 没有（老版本 / 测试桩）才手动前移一位 ✓
            if (other.pane) this._paneIndex(other);
            else if (other.index > index) other.index -= 1;
        }
        void paneKey;
    }

    /** pane 的**实际**下标（LWC 的 pane 包装对象是缓存的 → 按身份找 ✓） */
    private _paneIndex(handle: PaneHandle): number {
        const chart = this.getMainChart();
        if (chart && handle.pane) {
            try {
                const at = chart.panes?.()?.indexOf(
                    handle.pane as never) ?? -1;
                if (at >= 0) {
                    handle.index = at;
                    return at;
                }
            } catch { /* ignore */ }
        }
        return handle.index;
    }

    /** 删除某指标家族的自定义信号序列（旧信号不能继续参与价格轴缩放 ✓） */
    private _dropShapeSeries(id: string): void {
        const entry = this.shapeSeries.get(id);
        this.shapeSig.delete(id);
        if (!entry) return;
        try {
            const handler = this.getHandler?.() as unknown as {
                removeSeries?: Function } | null;
            if (handler?.removeSeries) {
                handler.removeSeries(entry as never);
            } else {
                const series = (entry as { series?: unknown }).series
                    || entry;
                this.getMainChart()?.removeSeries(series as never);
            }
        } catch { /* ignore */ }
        this.shapeSeries.delete(id);
    }

    /**
     * 交易信号 → **自定义序列**（`custom-series` 的 `marker` 图形 ✓）
     *
     * 返回 false 表示环境不支持（没有 handler）→ 调用方退回原生 marker。
     */
    private _applyShapeRows(item: IndicatorLine, rows: unknown[]): boolean {
        const handler = this.getHandler?.();
        if (!handler || typeof handler.createCustomSeries !== 'function') {
            return false;
        }
        rows = this._clipToBars(rows);          // ★ 不许画未来的箭头 ✓
        // ★ 时间轴压缩（去休市缺口）：自定义序列的 `time` 也要换成**画布时间**！
        //   不然箭头按真实时间落到压缩轴上 → K 线挤在左边、箭头铺满全屏（用户 2026-12-26 ✗）
        rows = this._mapRows(rows);
        const clipId = this._family(item.key);
        let nextSig = '';
        try {
            nextSig = JSON.stringify(rows);
        } catch { /* 循环引用 → 照常重设 */ }
        // ★ 内容没变 → **不重设数据**：以前每秒全量补丁都 `setData` 全历史
        //   箭头，前端整段重绘 → 图上买卖点一闪一闪（用户 2026-11-22 实测 ✗）
        //   （`visible` / 颜色仍要在下面同步，眼睛关掉得能变灰 ✓）
        const unchanged = !!nextSig && this.shapeSig.get(clipId) === nextSig;
        // ★ 按**家族名**存：key 口径在 `tv:X:line` / `X.line` 之间切换时，
        //   以前会各建一条自定义序列 → 图例多一行、箭头画两套 ✗
        const id = this._family(item.key);
        let entry = this.shapeSeries.get(id);
        if (!entry) {
            const handle = `shape${Math.round(Math.random() * 1e9)}`;
            const paneIndex = item.overlay ? 0 : this._markerPaneIndex(item);
            try {
                // ⚠ `createCustomSeries()` 返回的是 **wrapper**
                //   `{name, series, priceScale, paneView}`，不是系列本身 →
                //   数据要 `wrapper.series.setData()`（以前直接 `setData` 失败，
                //   于是静默退回原生 marker ✗）
                // ★ 名字传空串：**不要**让 pylightcharts 自动建图例行
                //   （自动建的行不归我们管 → 回放反复进出会一组组累积 ✗）
                entry = handler.createCustomSeries(
                    '', {}, handle, paneIndex) as never;
            } catch (error) {
                console.error('[desk] 信号自定义序列创建失败', error);
                return false;
            }
            if (!entry) return false;
            this.shapeSeries.set(id, entry);
            // 信号自己补一行图例（和我们管的其他指标一致：带 ⚙ / 眼睛 ✓）
            this._syncLegendRow(item, (entry as unknown as {
                series?: unknown }).series);
        }
        try {
            const wrapper = entry as unknown as {
                series?: { setData?: (rows: unknown[]) => void;
                           applyOptions?: Function };
                setData?: (rows: unknown[]) => void;
            };
            const series = wrapper.series || wrapper;
            const setter = (series as { setData?: (rows: unknown[]) => void })
                .setData || wrapper.setData;
            if (!setter) return false;
            if (!unchanged) setter.call(series, rows);
            if (nextSig && !unchanged) this.shapeSig.set(clipId, nextSig);
            (series as { applyOptions?: Function }).applyOptions?.({
                color: item.color || '#26a69a',
                // ★ 图例眼睛关掉 → 箭头也要跟着消失
                //   （以前只传 color，隐藏后图上还留着一套箭头，用户实测 ✗）
                visible: item.visible !== false,
            });
        } catch (error) {
            console.error('[desk] 信号自定义序列写数据失败', error);
            return false;
        }
        return true;
    }

    /**
     * 成交量分布（`kind='vp'`）：横条贴**可视范围右边缘** ✓
     *
     * 自定义序列的数据点是按 `time` 定位的，所以每次可视范围变化都要把
     * `time` 改成"可视范围最后一根"再 `setData`（拖动/缩放/主题都跟着走）。
     */
    /**
     * 蜡烛型指标（`kind='candles'`）：**主图叠加 / 副图**都能画 ✓
     */
    private _applyCandleSeries(item: IndicatorLine, retry = true): void {
        const chart = this.getMainChart();
        if (!chart) return;
        const rows = (item.data || []).map((row) => {
            const value = row as unknown as { 0?: number; 1?: number[] } |
                [number, number[]];
            const time = Number((value as unknown as { 0: number })[0]);
            const ohlc = (value as unknown as { 1: number[] })[1] || [];
            return {
                time: time as never,
                open: Number(ohlc[0]),
                high: Number(ohlc[1]),
                low: Number(ohlc[2]),
                close: Number(ohlc[3]),
            };
        }).filter((row) => Number.isFinite(row.open));
        if (!rows.length) return;
        const lwc = (window as unknown as {
            LightweightCharts?: { CandlestickSeries?: never };
        }).LightweightCharts;
        const options = {
            upColor: item.upColor || this.theme().up || '#26a69a',
            downColor: item.downColor || this.theme().down || '#ef5350',
            borderVisible: false,
            wickUpColor: item.upColor || this.theme().up || '#26a69a',
            wickDownColor: item.downColor || this.theme().down || '#ef5350',
            priceLineVisible: false,
            lastValueVisible: item.priceLabel === true,
            // ★ 眼睛 / 「显示该指标」隐藏后重建也要保持隐藏 ✓
            visible: item.visible !== false,
        } as never;
        const paneIndex = item.overlay ? 0 : this._markerPaneIndex(item);
        let entry = this.candleSeries.get(item.key);
        let series = entry?.series as unknown as {
            setData?: (rows: unknown[]) => void;
            applyOptions?: Function;
        } | undefined;
        if (!entry || entry.pane !== paneIndex) {
            if (entry) {
                try { chart.removeSeries(entry.series as never); } catch { /* ignore */ }
                this.candleSeries.delete(item.key);
            }
            let created: ISeriesApi<'Line'> | null = null;
            try {
                created = (chart.addSeries as unknown as (
                    d: never, o: never, p?: number) => ISeriesApi<'Line'>)(
                    lwc?.CandlestickSeries as never, options, paneIndex);
            } catch {
                return;
            }
            if (!created) return;
            entry = { series: created, pane: paneIndex };
            this.candleSeries.set(item.key, entry);
            series = created as unknown as typeof series;
        } else if (series) {
            const colors = options as unknown as Record<string, unknown>;
            series.applyOptions?.({
                upColor: colors.upColor, downColor: colors.downColor,
                wickUpColor: colors.wickUpColor,
                wickDownColor: colors.wickDownColor,
                visible: item.visible !== false,
            } as never);
        }
        try {
            series?.setData?.(rows as never);
        } catch {
            // ★ 序列已经被删掉（副图被清 / 眼睛关过一轮）→ 缓存是死的：
            //   扔掉重建一次，否则"副图还在、蜡烛没了"（用户实测 2026-11-18 ✗）
            if (retry) {
                this.candleSeries.delete(item.key);
                this._applyCandleSeries(item, false);
            }
            return;
        }
        // 数据空也不能把图例行漏掉（否则眼睛/齿轮没了 ✓）
        if (rows.length) this._syncLegendRow(item, (series || entry?.series) as never);
    }

    /**
     * 剪掉「还没走到」的信号（`time > 本格最后一根 K 线`）✓
     *
     * ★ 回放时格 2 的交易信号会**提前**出现在图上、随着回放往后挪，等走到那
     *   根 K 线才真正落到 K 线上（用户实测 2026-11-17 ✗）——源头是迟到 / 上一
     *   段回放残留的完整历史信号。页面已经按可见段裁过一遍，这里再用图层自己
     *   的 K 线时间兜一道底，任何链路漏裁都不会画出"未来"的箭头。
     */
    private _clipToBars(rows: unknown[]): unknown[] {
        if (!rows.length) return rows;
        const bars = this.bars || [];
        const tail = bars[bars.length - 1];
        const last = tail ? Number((tail as { time?: unknown }).time) : 0;
        if (!Number.isFinite(last) || last <= 0) return rows;
        return rows.filter((row) => {
            const time = Number((row as { time?: unknown })?.time);
            return !Number.isFinite(time) || time <= last;
        });
    }

    /** 页面把 K 线交给图层（保留给其它指标用 ✓；VP 由 canvas 层负责） */
    /** 当前 K 线的价格带（主图叠加线的**价格闸门**用，v1.3.7-111 ✓） */
    private priceBand: [number, number] | null = null;
    /** 上一个补丁的合约（换合约时先整体清空旧序列 ✓） */
    private payloadSymbol = '';

    /** ★ 时间轴压缩（去休市缺口）：和 K 线用**同一套**映射 ✓ */
    private gapAxis: ChartTimeAxis | null = null;
    /**
     * ★ 压缩开不开（页面「去掉 K 线的休市空档」开关 / 砖形图等
     *   typedSeries 先不压 → 指标线也必须跟着**别压**，否则线和 K 线错位 ✗）
     */
    private compressGaps = true;

    /** 按当前 K 线重算映射（没压缩 / 条数对不上 → null ✓） */
    private _refreshGapAxis(): void {
        if (!this.compressGaps) {
            this.gapAxis = null;
            return;
        }
        try {
            const axis = buildTimeAxis(
                this.bars.map((bar) => Number(bar.time)));
            this.gapAxis = (axis.compressed
                && axis.count === this.bars.length) ? axis : null;
        } catch {
            this.gapAxis = null;
        }
    }

    /** 页面注入开关：变了才重算映射并重画 ✓ */
    setCompressGaps(on: boolean): void {
        const next = !!on;
        if (next === this.compressGaps) return;
        this.compressGaps = next;
        this._refreshGapAxis();
        if (!this.lastItems.length) return;
        try {
            this.apply({ type: 'indicator', symbol: this.payloadSymbol,
                items: this.lastItems });
        } catch { /* ignore */ }
    }

    /** 现在压不压（测试用 ✓） */
    compressGapsOn(): boolean {
        return this.compressGaps;
    }

    /** 真实时间 → 画布时间（没压缩 → 原样）✓ */
    private _chartTime(time: number): number {
        const axis = this.gapAxis;
        return axis ? axis.toVirtual(Number(time)) : Number(time);
    }

    /**
     * 统一写入侧时间换算：LWC 的每一行（`[time, value]` 或 `{ time, ... }`）
     * 在压缩开启时都过同一张映射表；没压缩原样返回（零开销）✓
     */
    private _mapRows(rows: unknown[]): unknown[] {
        if (!this.gapAxis) return rows;
        return (Array.isArray(rows) ? rows : []).map((row) => {
            if (Array.isArray(row)) {
                if (!row.length) return row;
                return [this._chartTime(Number(row[0])), ...row.slice(1)];
            }
            if (row && typeof row === 'object' && 'time' in row) {
                const entry = row as Record<string, unknown>;
                if (entry.time === undefined || entry.time === null) return row;
                return { ...entry, time: this._chartTime(Number(entry.time)) };
            }
            return row;
        });
    }

    setBars(bars: Array<{ time: number; low?: number; high?: number;
                         close?: number }>): void {
        const oldBand = this.priceBand;
        this.bars = Array.isArray(bars) ? bars : [];
        this._refreshGapAxis();
        let low = Number.POSITIVE_INFINITY;
        let high = Number.NEGATIVE_INFINITY;
        for (const bar of this.bars.slice(-300)) {
            for (const value of [bar.low, bar.high, bar.close]) {
                const price = Number(value);
                if (Number.isFinite(price) && price > 0) {
                    low = Math.min(low, price);
                    high = Math.max(high, price);
                }
            }
        }
        this.priceBand = (Number.isFinite(low) && Number.isFinite(high)
            && high > 0) ? [low, high] : null;
        // ★ 价格带整体跳到另一个量级（切换实际对数 / 换标的）→ 旧的叠加线、
        //   旧信号锚点都落在新价格带之外，立即按新带重过滤，别等下一拍指标
        //   才清理（否则旧信号把新 K 线压扁在底部 ✗）
        if (oldBand && this.priceBand && this.lastItems.length) {
            const disjoint = oldBand[1] < this.priceBand[0]
                || oldBand[0] > this.priceBand[1];
            if (disjoint) {
                this.apply({
                    type: 'indicator', symbol: this.payloadSymbol,
                    items: this.lastItems,
                });
            }
        }
    }

    /** 主图叠加线（画在价格轴上）的价格是否落在当前标的区间里 ✓ */
    private _fitsBand(item: IndicatorLine): boolean {
        if (!item.overlay || !this.priceBand) return true;
        if (String(item.kind || '') === 'table'
            || String(item.kind || '') === 'span'
            || String(item.kind || '') === 'heatmap') return true;
        const [low, high] = this.priceBand;
        const fits = (value: number): boolean => Number.isFinite(value)
            && value >= low * 0.5 && value <= high * 1.5;
        let seen = 0;
        const visit = (value: unknown): boolean => {
            // ★ `null` = 这一根没有值（空白点）→ 不算「有值」（以前 Number(null)
            //   = 0 → 被当成一个 0 值，把不属于本标的的判断也带偏 ✗）
            if (value === null || value === undefined) return false;
            const number = Number(value);
            if (!Number.isFinite(number)) return false;
            seen += 1;
            return fits(number);
        };
        for (const point of (item.data || []) as unknown[]) {
            if (Array.isArray(point)) {
                const raw = point[1];
                if (Array.isArray(raw)) {
                    if (raw.some((entry) => visit(entry))) return true;
                } else if (visit(raw)) {
                    return true;
                }
            } else if (point && typeof point === 'object') {
                const row = point as {value?: unknown; price?: unknown};
                if (visit(row.value ?? row.price)) return true;
            } else if (visit(point)) {
                return true;
            }
        }
        // 信号自定义序列的锚点价格也要检查（data 是空的，只有 shapeRows）✓
        const shapeRows = (item as unknown as {
            shapeRows?: Array<{ value?: number; price?: number }>;
        }).shapeRows || [];
        for (const point of shapeRows) {
            if (visit(point?.value ?? point?.price)) return true;
        }
        // 一个点都不在区间里（且确实有值）→ 判定为旧合约残留 ✗
        return seen === 0;
    }

    /** 按 key 找序列（主图叠加 + 各副图都查 ✓） */
    private _seriesOf(key: string): unknown {
        const overlay = this.overlaySeries.get(key);
        if (overlay) return overlay;
        for (const handle of this.panes.values()) {
            const series = handle.series.get(key);
            if (series) return series;
        }
        return null;
    }

    /**
     * `PlotInfo.spanstyle`：水平参考线（0 / 30 / 70 这种 ✓）
     *
     * 用 LWC 的 `createPriceLine` 挂在**同一个 pane 的线**上；
     * 该 pane 一根线都没有时，先建一条隐形载体序列 ✓
     */
    private _applySpans(items: IndicatorLine[]): void {
        const alive = new Set(items.map((item) => item.key));
        for (const [key, drawn] of [...this.spans]) {
            if (alive.has(key)) continue;
            for (const line of drawn) {
                try {
                    line.series.removePriceLine?.(line.handle);
                } catch { /* ignore */ }
            }
            this.spans.delete(key);
        }
        for (const item of items) {
            if (item.kind !== 'span') continue;
            const spans = item.spans || [];
            if (!spans.length) continue;
            // ★ 参考线内容变了（价格 / 颜色 / 线型）→ 先删旧的再画：
            //   以前 `this.spans.has(key)` 直接 continue → 动态参考线永远不更新 ✗
            const signature = JSON.stringify(spans);
            const drawnNow = this.spans.get(item.key);
            // ★ 载体序列被重建（换合约 / 进出回放）→ 旧参考线已经跟着死序列消失，
            //   只比 signature 会永远 continue → `spanstyle` 参考线丢失 ✗
            const live = this._liveCarrier();
            const carrierAlive = !drawnNow || !drawnNow.length || !live
                || drawnNow[0]?.series === live;
            if (this.spans.has(item.key)
                && carrierAlive
                && this.spanSig.get(item.key) === signature) continue;
            const old = this.spans.get(item.key);
            if (old) {
                for (const line of old) {
                    try {
                        line.series.removePriceLine?.(line.handle);
                    } catch { /* ignore */ }
                }
                this.spans.delete(item.key);
            }
            const carrier = this._paneCarrier();
            if (!carrier) continue;
            const drawn: Array<{
                series: { removePriceLine?: (line: unknown) => void };
                handle: unknown;
            }> = [];
            for (const span of spans) {
                const price = Number(span.price);
                if (!Number.isFinite(price)) continue;
                try {
                    const handle = carrier.createPriceLine({
                        price,
                        color: span.color || '#666666',
                        lineWidth: (Number(span.lineWidth) || 1) as never,
                        lineStyle: (Number(span.lineStyle) || 0) as never,
                        axisLabelVisible: false,
                        title: '',
                    });
                    drawn.push({ series: carrier, handle });
                } catch { /* ignore */ }
            }
            if (drawn.length) {
                this.spans.set(item.key, drawn);
                this.spanSig.set(item.key, signature);
            }
        }
    }

    /** 现有载体（**不新建**，只用来判断参考线是不是挂在死序列上 ✓） */
    private _liveCarrier(): unknown {
        for (const handle of this.panes.values()) {
            for (const series of handle.series.values()) return series;
        }
        for (const series of this.overlaySeries.values()) return series;
        return null;
    }

    /** 参考线的落点：副图第一条线 → 主图叠加线 → 新建一条隐形载体 ✓ */
    private _paneCarrier(): {
        createPriceLine: (options: unknown) => unknown;
        removePriceLine?: (line: unknown) => void;
    } | null {
        for (const handle of this.panes.values()) {
            for (const series of handle.series.values()) {
                return series as never;
            }
        }
        for (const series of this.overlaySeries.values()) {
            return series as never;
        }
        const chart = this.getMainChart();
        const lwc = (window as unknown as {
            LightweightCharts?: { LineSeries?: never };
        }).LightweightCharts;
        if (!chart || !lwc?.LineSeries) return null;
        return (chart.addSeries as unknown as
            (d: never, o: never) => unknown)(lwc.LineSeries as never, {
            color: 'rgba(0,0,0,0)',
            lineWidth: 1,
            priceLineVisible: false,
            lastValueVisible: false,
            crosshairMarkerVisible: false,
        } as never) as never;
    }

    /** `PlotInfo.watermark`：图表中央的大水印（半透明，不挡操作 ✓） */
    private _applyWatermarks(items: IndicatorLine[]): void {
        const alive = new Set(items.map((item) => item.key));
        for (const [key, node] of [...this.watermarks]) {
            if (alive.has(key)) continue;
            node.remove();
            this.watermarks.delete(key);
        }
        // ★ 表格要贴在**图表区**里（`.desk-chart-host`，`position: relative`）：
        //   以前挂在分层容器 `.desk-ind-host`（副图下方、没有定位）→
        //   绝对定位会一路找到 `.desk-stack`（整个页面）→ 表格能跑到图表外面、
        //   右侧二级报价一出现就把它盖住 / 跑到报价下面 ✗
        //   （用户实测 2026-11-03）
        const cell = this._tableHost();
        if (!cell) return;
        for (const item of items) {
            if (item.kind !== 'watermark') continue;
            let node = this.watermarks.get(item.key);
            if (!node) {
                node = document.createElement('div');
                node.className = 'desk-ind-watermark';
                cell.appendChild(node);
                this.watermarks.set(item.key, node);
            }
            node.textContent = item.label || '';
            node.style.fontSize = `${Math.max(12, Number(item.fontSize) || 44)}px`;
        }
    }

    /** `PlotInfo.bandstyle`：两条线之间填充（上沿线挂 LineFill 原语 ✓） */
    private _applyBands(items: IndicatorLine[]): void {
        const alive = new Set(items.map((item) => item.key));
        for (const [key, entry] of [...this.bands]) {
            if (alive.has(key)) continue;
            try {
                (entry.upper as unknown as {
                    detachPrimitive?: (p: unknown) => void;
                }).detachPrimitive?.(entry.fill);
            } catch { /* ignore */ }
            this.bands.delete(key);
        }
        for (const item of items) {
            if (item.kind !== 'band' || !item.lowerKey || !item.upperKey) {
                continue;
            }
            // ★ 序列被重建过（换合约 / 进出回放 / 切布局）→ 旧填充挂在死序列上，
            //   以前 `bands.has(key)` 直接 continue → `bandstyle` 色带消失
            //   （用户实测 2026-11-17 ✗）→ 发现挂的对象变了就重画 ✓
            const cached = this.bands.get(item.key);
            if (cached) {
                const current = this._seriesOf(item.upperKey);
                if (!current || current === cached.upper) continue;
                try {
                    (cached.upper as unknown as {
                        detachPrimitive?: (p: unknown) => void;
                    }).detachPrimitive?.(cached.fill);
                } catch { /* ignore */ }
                this.bands.delete(item.key);
            }
            const upper = this._seriesOf(item.upperKey) as unknown as {
                attachPrimitive?: (p: unknown) => void;
            } | null;
            const lower = this._seriesOf(item.lowerKey);
            if (!upper || !lower || typeof upper.attachPrimitive !== 'function') {
                continue;
            }
            try {
                const fill = new LineFill(lower as never, {
                    fillColor: item.color,
                    opacity: null,
                });
                upper.attachPrimitive(fill);
                this.bands.set(item.key, { upper, fill });
            } catch { /* 原语不可用 → 少一层填充，不影响线 ✓ */ }
        }
    }

    /** `PlotInfo.tablestyle`：在图上盖一个小表格（pos 决定角 ✓） */
    private _applyTables(items: IndicatorLine[]): void {
        const alive = new Set(items.map((item) => item.key));
        for (const [key, node] of [...this.tables]) {
            if (alive.has(key)) continue;
            node.remove();
            this.tables.delete(key);
        }
        const cell = this.element.parentElement;
        if (!cell) return;
        for (const item of items) {
            if (item.kind !== 'table') continue;
            let node = this.tables.get(item.key);
            if (!node) {
                node = document.createElement('div');
                node.className = 'desk-ind-table';
                node.style.position = 'absolute';
                node.style.zIndex = '6';
                node.style.pointerEvents = 'auto';
                node.style.cursor = 'move';
                node.title = '拖动可以移动这张表';
                this._makeTableDraggable(node, item.key);
                const pos = String(item.position || 'top-right');
                if (pos.includes('left')) node.style.left = '8px';
                else node.style.right = '76px';
                if (pos.includes('bottom')) node.style.bottom = '26px';
                else node.style.top = '8px';
                if (node.parentElement !== cell) cell.appendChild(node);
                this.tables.set(item.key, node);
            }
            // ★ 拖动过就用用户拖的位置（`TableStyle.draggable` 默认 True ✓）
            const moved = this.tableOffsets.get(item.key);
            if (moved) {
                node.style.left = `${moved.x}px`;
                node.style.top = `${moved.y}px`;
                node.style.right = 'auto';
                node.style.bottom = 'auto';
            }
            // ★ 顶部表格要让开**指标图例行**（原生图例占着左上角，否则叠一起 ✗）
            const legendRows = this.legendRows.size;
            if (moved) {
                /* 已经拖过了 → 不再按 position 重置 ✓ */
            } else if (String(item.position || 'top-right').includes('bottom')) {
                node.style.top = '';
                node.style.bottom = '26px';
            } else {
                node.style.bottom = '';
                node.style.top = `${12 + Math.max(0, legendRows) * 19}px`;
            }
            const rows = item.rows || [];
            const headings = item.headings || [];
            // ★ 用户正把鼠标停在历史某根上（`mouseRow`）→ **不能**用每秒的
            //   全量推送把它盖掉，否则表格看起来"不跟随鼠标"（用户实测 ✗）。
            //   鼠标离开时页面会再推一次 `index=null`（清掉这个标记 ✓）
            const hovering = node.dataset.mouseRow === '1';
            if (!hovering) node.innerHTML = [
                item.label ? `<div class="desk-ind-table-title">${item.label}</div>` : '',
                '<table>',
                headings.length
                    ? `<thead><tr>${headings.map((text) =>
                        `<th>${text}</th>`).join('')}</tr></thead>` : '',
                '<tbody>',
                rows.map((row) => `<tr>${row.map((text) =>
                    `<td>${text}</td>`).join('')}</tr>`).join(''),
                '</tbody></table>',
            ].join('');
        }
    }

    /** 表格的定位容器：图表区（不含右侧二级报价）✓ */
    private _tableHost(): HTMLElement | null {
        const base = this.element.parentElement;
        if (!base) return null;
        const probe = base as unknown as {
            closest?: (selector: string) => HTMLElement | null;
            querySelector?: (selector: string) => HTMLElement | null;
        };
        let cell: HTMLElement | null = null;
        try {
            cell = probe.closest?.('.desk-chart-cell')
                || probe.closest?.('.desk-chart-main') || null;
        } catch { /* ignore */ }
        // 格内：图表区是 `.desk-cell-main`（主图 + 原生副图）；
        // 页面级（没有格的旧结构）：`.desk-chart-host`。
        const host = (cell?.querySelector?.('.desk-cell-main')
            || cell?.querySelector?.('.desk-chart-host')) as
            HTMLElement | null | undefined;
        return host || base;
    }

    /** 只刷新表格的 tbody（表格跟随鼠标时每帧都调 ✓）
     *
     * `mouse=true`（默认）= 这一份是**鼠标所在那根**的行 → 打标记，
     * 之后的实时全量推送不会覆盖它；`mouse=false` = 回到实时（清标记 ✓）。
     */
    updateTableRows(key: string, rows: string[][], mouse = true): void {
        const node = this.tables.get(key);
        if (!node) return;
        const body = node.querySelector('tbody');
        if (!body) return;
        body.innerHTML = (rows || []).map((row) => `<tr>${row.map((text) =>
            `<td>${text}</td>`).join('')}</tr>`).join('');
        if (mouse) node.dataset.mouseRow = '1';
        else delete node.dataset.mouseRow;
    }

    /** 恢复实时（鼠标离开 → 让页面重新推最后一根 ✓） */
    clearTableMouseRow(key: string): void {
        const node = this.tables.get(key);
        if (node) delete node.dataset.mouseRow;
    }

    /** 让指标表格可以**拖动**（`TableStyle.draggable=True` 默认就是可拖 ✓） */
    private _makeTableDraggable(node: HTMLDivElement, key: string): void {
        node.addEventListener('mousedown', (event: MouseEvent) => {
            if (event.button !== 0) return;
            if ((event.target as HTMLElement)
                .closest('input,button,a,select,textarea')) {
                return;                      // 表里的控件不吃拖动 ✓
            }
            event.preventDefault();
            event.stopPropagation();
            const rect = node.getBoundingClientRect();
            const hostElement = node.parentElement
                || this.element.parentElement;
            const host = hostElement?.getBoundingClientRect();
            const maxX = host ? Math.max(0, host.width - rect.width) : 1e9;
            const maxY = host ? Math.max(0, host.height - rect.height) : 1e9;
            const startX = event.clientX;
            const startY = event.clientY;
            const baseX = rect.left - (host?.left || 0);
            const baseY = rect.top - (host?.top || 0);
            const move = (moveEvent: MouseEvent) => {
                const x = Math.max(0, Math.min(maxX,
                    baseX + moveEvent.clientX - startX));
                const y = Math.max(0, Math.min(maxY,
                    baseY + moveEvent.clientY - startY));
                node.style.left = `${x}px`;
                node.style.top = `${y}px`;
                node.style.right = 'auto';
                node.style.bottom = 'auto';
                this.tableOffsets.set(key, { x, y });
            };
            const up = () => {
                document.removeEventListener('mousemove', move);
                document.removeEventListener('mouseup', up);
            };
            document.addEventListener('mousemove', move);
            document.addEventListener('mouseup', up);
        });
    }

    /** 信号箭头（买卖点）：挂在一条**隐形 LineSeries** 上 ✓ */
    private _applyMarkers(item: IndicatorLine): void {
        const chart = item.overlay ? this.getMainChart() : null;
        const id = this._family(item.key);
        let host = this.markerSeries.get(id);
        // ★ 箭头要挂在**同一 pane 里已经有数据的序列**上：
        //   新建一条没有任何数据的空序列时，LWC 不会把 markers 画出来 ✗
        if (!host) {
            host = this._paneSeries(item) as never;
            if (host) this.markerSeries.set(id, host);
        }
        const lwc = (window as unknown as {
            LightweightCharts?: {
                LineSeries?: never;
                createSeriesMarkers?: (series: unknown, markers: unknown[]) =>
                    { setMarkers: (markers: unknown[]) => void };
            };
        }).LightweightCharts;
        if (!host) {
            if (!chart || !lwc?.LineSeries) return;
            const paneIndex = this._markerPaneIndex(item);
            const addMarker = chart.addSeries.bind(chart) as unknown as (
                d: never, o: never, p?: number) => ISeriesApi<'Line'>;
            host = addMarker(lwc.LineSeries as never, {
                color: 'rgba(0,0,0,0)',
                lineWidth: 1,
                priceLineVisible: false,
                lastValueVisible: false,
                crosshairMarkerVisible: false,
                // 载体序列本身不画线，只用来放箭头 ✓
                lineVisible: false,
            } as never, paneIndex);
            this.markerSeries.set(id, host);
            this._syncLegendRow(item, host);
        }
        const clipped = this._clipToBars(item.markers || []) as NonNullable<
            IndicatorLine['markers']>;
        const mapped = this._mapRows(clipped) as NonNullable<
            IndicatorLine['markers']>;
        // ★ 隐藏状态（图例眼睛 / 设置里关掉）→ 一条箭头都不画
        const visible = item.visible !== false;
        const markers = (visible ? mapped : []).map((marker) => ({
            // ★ 时间轴压缩：箭头时间已由 `_mapRows` 换成**画布时间** ✓
            time: marker.time as never,
            position: marker.position || 'belowBar',
            shape: marker.shape || 'circle',
            color: marker.color || item.color,
            text: marker.text || '',
        }));
        // ★ 箭头内容没变 → 不重设（否则每秒重画一次，视觉上闪 ✗）
        let nextSig = '';
        try {
            nextSig = JSON.stringify(markers);
        } catch { /* ignore */ }
        if (nextSig && this.markerSig.get(id) === nextSig) return;
        void nextSig;
        try {
            if (lwc?.createSeriesMarkers) {
                const cached = this.markerPrimitive.get(id);
                if (cached) cached.setMarkers(markers as never);
                else {
                    this.markerPrimitive.set(
                        id,
                        lwc.createSeriesMarkers(host, markers as never));
                }
            } else {
                (host as unknown as {
                    setMarkers?: (markers: unknown[]) => void;
                }).setMarkers?.(markers as never);
            }
            if (nextSig) this.markerSig.set(id, nextSig);
        } catch { /* 箭头失败不影响主图 */ }
    }

    /** 箭头落点：同 pane 的第一条线 → 主图叠加线 → 主图 K 线 ✓ */
    private _paneSeries(item: IndicatorLine): unknown {
        // ★ 信号箭头要挂**主图**（`overlay`）—— 以前先找 `item.pane` 的副图，
        //   于是交易信号画在 CMO 副图里（用户实测 ✗）
        if (item.overlay) {
            for (const series of this.overlaySeries.values()) return series;
            const mainLegend = this.getLegend?.() as unknown as {
                _lines?: Array<{ series?: unknown }>;
            } | undefined;
            for (const row of mainLegend?._lines || []) {
                if (row.series) return row.series;
            }
        }
        const paneKey = item.pane || item.key;
        const handle = this.panes.get(paneKey);
        if (handle) {
            for (const series of handle.series.values()) return series;
        }
        for (const series of this.overlaySeries.values()) return series;
        const legend = this.getLegend?.() as unknown as {
            _lines?: Array<{ series?: unknown }>;
        } | undefined;
        for (const row of legend?._lines || []) {
            if (row.series) return row.series;
        }
        void item;
        return null;
    }

    /** 箭头缺落点时才建副图（普通情况都复用已有序列 ✓） */
    private _markerPaneIndex(item: IndicatorLine): number {
        if (item.overlay) return 0;
        const paneKey = item.pane || item.key;
        let handle = this.panes.get(paneKey);
        if (!handle) {
            handle = this._addPane();
            this.panes.set(paneKey, handle);
        }
        return this._paneIndex(handle);
    }

    /** VP 的图例**锚定序列**（隐形折线，只为了让 `makeSeriesRow` 有东西可挂 ✓） */
    private vpAnchor: unknown = null;

    private _vpAnchorSeries(): unknown {
        if (this.vpAnchor) return this.vpAnchor;
        try {
            const chart = this.getMainChart();
            const lwc = (window as unknown as {
                LightweightCharts?: { LineSeries?: never };
            }).LightweightCharts;
            if (!chart || !lwc?.LineSeries) return null;
            // ★ 关键：**不能挂在主价格轴**上！
            //   图例数值用的是成交量（如 11690），挂在主轴上会被当成"价格"参与
            //   自动缩放 → 价格轴被拉到 14000，K 线全压在底部（用户实测
            //   2026-11-16 截图 ✗）。这里给它一条**独立且隐藏**的价格轴，
            //   并声明 `autoscaleInfoProvider: () => null`（不参与任何自动缩放）✓
            this.vpAnchor = chart.addSeries(lwc.LineSeries as never, {
                color: 'transparent',
                lineVisible: false,
                priceLineVisible: false,
                lastValueVisible: false,
                crosshairMarkerVisible: false,
                priceScaleId: 'desk-vp-legend',
                autoscaleInfoProvider: () => null,
                // 图例上的数值 = 该 BAR 最高那根柱（橙色 POC）的成交量（整数 ✓）
                priceFormat: { type: 'price', precision: 0, minMove: 1 },
            } as never);
            try {
                (chart as unknown as {
                    priceScale?: (id: string) => { applyOptions?: (o: unknown) => void };
                }).priceScale?.('desk-vp-legend')?.applyOptions?.({
                    visible: false,
                    borderVisible: false,
                    scaleMargins: { top: 0, bottom: 0 },
                });
            } catch { /* 老版本没有 priceScale() → 忽略 ✓ */ }
        } catch { /* ignore */ }
        return this.vpAnchor;
    }

    /**
     * 图例行：用 pylightcharts 的 `Legend.makeSeriesRow`（**真·眼睛图标** ✓），
     * 再在后面加一个更大的 ⚙ 打开设置菜单。
     */
    /**
     * 成交量分布（VP）图例的**数值**：该 BAR 所有柱体里最高的那根（橙色 POC）✓
     *
     * 用户要求 2026-11-16：VP 的左上角标签只有名字、没有数值（其它指标都有）。
     * 做法：VP 的"锚定序列"本来就只是为了挂图例（隐形折线），这里把**每根
     * K 线的峰值成交量**灌进去 → 原生图例自动按 `priceFormat` 显示数值，
     * 悬停历史 K 线时也会跟着变（和柱体高度一一对应 ✓）。
     */
    private _applyVpAnchorValues(item: IndicatorLine): void {
        const raw = item as unknown as {
            vpMatrix?: number[][];
            vpTimes?: number[];
            heatMatrix?: number[][];
            heatTimes?: number[];
        };
        const matrix = raw.vpMatrix || raw.heatMatrix || [];
        const times = raw.vpTimes || raw.heatTimes || [];
        const anchor = this._vpAnchorSeries() as unknown as {
            setData?: (rows: unknown[]) => void;
        } | null;
        if (!anchor?.setData) return;
        const rows: Array<{ time: number; value: number }> = [];
        const count = Math.min(matrix.length, times.length);
        for (let index = 0; index < count; index += 1) {
            const buckets = matrix[index] || [];
            let peak = 0;
            for (const value of buckets) {
                const number = Number(value) || 0;
                if (number > peak) peak = number;
            }
            const time = Number(times[index]) || 0;
            if (time && peak > 0) rows.push({ time: time, value: peak });
        }
        try {
            anchor.setData(rows as never);
        } catch { /* 序列已被移除（切布局）→ 忽略 ✓ */ }
    }

    /** 指标「家族名」：`tv:X:line` 与 `X.line` 是同一个指标 ✓
     *
     *  ★ 图例行 / 信号箭头载体 / 原生图例的清理都用它做 key ——
     *  以前按**原始 key** 存，回放（`tv:…`）和实时（`X.line`）两种口径
     *  各建一份行 / 序列 → 每进一次回放、每退一次回放就多一组标签
     *  （用户实测 2026-11-17 三组 ✗）。
     */
    private _family(key: string): string {
        return normalizeIndicatorKey(key) || String(key || '');
    }

    private _syncLegendRow(item: IndicatorLine, series: unknown): void {
        const id = this._family(item.key);
        const existing = this.legendRows.get(id);
        if (existing) {
            // ★ 副图被收起后重新显示时会新建 series：图例行不能还绑着
            //   已经 removeSeries 掉的旧对象，否则眼睛 / 齿轮作用不到线上 ✗
            if (existing.series !== series) {
                existing.series = series;
                const legend = this.getLegend?.();
                const line = (legend?._lines || []).find(
                    (row) => row.row === existing.row);
                if (line) line.series = series;
                try {
                    (legend as unknown as {
                        setSeriesVisible?: (s: unknown, v: boolean) => unknown;
                    } | null)?.setSeriesVisible?.(
                        series, item.visible !== false);
                } catch { /* ignore */ }
            }
            return;
        }
        // `PlotInfo.legend=False` → 只画线、不显示标签（minibt 同款语义 ✓）
        if (item.legend === false) return;
        const legend = this.getLegend?.();
        if (!legend || typeof legend.makeSeriesRow !== 'function') return;
        try {
            legend.makeSeriesRow!(item.label || item.key,
                                  series as never, true, true);
            const lines = legend._lines || [];
            const last = lines[lines.length - 1] as {
                row?: HTMLDivElement } | undefined;
            const row = last?.row;
            if (!row) return;
            row.classList.add('desk-legend-native-row');
            const gear = document.createElement('button');
            gear.className = 'desk-legend-gear';
            gear.title = '指标设置（参数 / 线型 / 颜色 / 删除）';
            // 和 miniqt 看盘窗口**完全同一个**齿轮（原生 Legend 的 GEAR ✓）
            // 和 MiniQT 的 `legend-settings-switch` 一样 16×16（以前 13×13
            // 放在 16px 容器里 → 视觉上明显小一圈 ✗）
            gear.innerHTML = `<svg width="16" height="16" viewBox="0 0 24 24"
                aria-hidden="true">${GEAR}</svg>`;
            gear.addEventListener('click', (event) => {
                event.stopPropagation();
                this.onSettings?.(item, gear);
            });
            row.appendChild(gear);
            // ★ pylightcharts 原生眼睛只隐藏 series；VP 是 canvas 覆盖层，
            //   不经过 series → 还要通知页面 toggleIndicator 清 VP ✓。
            const nativeEye = row.querySelector<HTMLElement>(
                '.legend-toggle-switch');
            if (nativeEye) {
                nativeEye.addEventListener('click', () => this.onToggle?.(item));
            }
            this.legendRows.set(id, {
                row, gear, series,
            });
            // ★ 这一行是隐藏的（眼睛 / 设置里关掉的）→ 建行时就把眼睛切成闭眼，
            //   否则图标看着是“显示”，线却不在，用户要双击两下才回来 ✗
            if (item.visible === false) {
                const sync = (legend as unknown as {
                    setSeriesVisible?: (s: unknown, v: boolean) => unknown;
                }).setSeriesVisible;
                try {
                    sync?.call(legend, series, false);
                } catch { /* ignore */ }
            }
        } catch {
            /* 图例不可用也不影响画线 ✓ */
        }
    }

    /** 删除某个指标的图例行（👁 眼睛由 pylightcharts 自己管 ✓） */
    private _dropLegendRow(key: string): void {
        const id = this._family(key);
        const entry = this.legendRows.get(id);
        if (!entry) return;
        entry.row.remove();
        const legend = this.getLegend?.();
        if (legend && Array.isArray(legend._lines)) {
            legend._lines = legend._lines.filter(
                (row) => row.series !== entry.series
                    && row.row !== entry.row);
        }
        this.legendRows.delete(id);
    }

    /**
     * **同名图例行去重**（最后一道防线）
     *
     * 以前 `handler.createCustomSeries(name, …)`（信号箭头）会自动建行，那些行
     * 不归我们管；一旦漏删，同一个指标就会在图例里出现 2~3 行（用户实测
     * 2026-11-17：进回放 2 组、退出后 3 组 ✗）。
     *
     * 这里按 **label** 去重：同名多行时保留「归我们管」的那行（有 ⚙ 的），
     * 其余（历史残留的自动行）摘掉。两个**不同**指标恰好同名但都归我们管时
     * 不会被误删（它们的家族名不同，各自一行 ✓）。
     */
    private _dedupeNativeLegend(): void {
        const legend = this.getLegend?.();
        const lines = (legend?._lines || []) as Array<{
            row?: HTMLDivElement; name?: string }>;
        if (!Array.isArray(lines) || lines.length < 2) return;
        const ours = new Map<HTMLDivElement, string>();
        for (const [id, entry] of this.legendRows) {
            if (entry.row) ours.set(entry.row, id);
        }
        const ownedLabels = new Set<string>();
        for (const line of lines) {
            if (line?.row && ours.has(line.row)) {
                const label = normalizeIndicatorKey(
                    String(line.name || ''));
                if (label) ownedLabels.add(label);
            }
        }
        const seen = new Map<string, { line: typeof lines[number];
                                       owned: boolean }>();
        const drop: Array<typeof lines[number]> = [];
        // 从后往前：最后建的那行是当前在用的 ✓
        for (let index = lines.length - 1; index >= 0; index -= 1) {
            const line = lines[index];
            const label = normalizeIndicatorKey(String(line?.name || ''));
            if (!label) continue;           // K 线 / 成交量等无名行 → 不动 ✓
            const owned = !!line.row && ours.has(line.row);
            // ★ 同 key 不同参数 → 两个**家族 id**不同，但 label 相同：
            //   归我们管的两行都要保留；只有历史残留行才按 label 去重 ✓
            if (!owned && ownedLabels.has(label)) {
                drop.push(line);
                continue;
            }
            const id = owned ? `owned:${ours.get(line.row!)}` : `label:${label}`;
            const prev = seen.get(id);
            if (!prev) { seen.set(id, { line, owned }); continue; }
            if (owned && !prev.owned) {
                drop.push(prev.line);       // 留我们管的、丢残留的 ✓
                seen.set(id, { line, owned });
            } else {
                drop.push(line);
            }
        }
        if (!drop.length) return;
        for (const line of drop) {
            if (!line?.row) continue;
            try { line.row.remove(); } catch { /* ignore */ }
        }
        try {
            (legend as { _lines?: unknown[] })._lines =
                lines.filter((line) => !drop.includes(line));
        } catch { /* ignore */ }
    }

    /**
     * **原生图例清扫**：任何一行只要它挂的 series 已经不在 chart 的序列
     * 清单里，就把它从图例里删掉 ✓
     *
     * `handler.createCustomSeries(name, …)`（信号箭头）会**自动**建一行原生
     * 图例，那一行不在我们的 `legendRows` 里 → 以前删序列时它不会被清掉，
     * 回放反复进出就一组一组地累积（用户实测 2026-11-17 ✗）。
     */
    private _pruneNativeLegend(): void {
        const legend = this.getLegend?.();
        const lines = (legend?._lines || []) as Array<{
            row?: HTMLDivElement; series?: unknown }>;
        if (!Array.isArray(lines) || !lines.length) return;
        const handler = this.getHandler?.() as unknown as {
            _seriesList?: unknown[] } | null;
        const liveList = handler?._seriesList;
        if (!Array.isArray(liveList)) return;           // 没有清单 → 不动 ✓
        const live = new Set<unknown>(liveList);
        const ours = new Map<HTMLDivElement, string>();
        for (const [id, entry] of this.legendRows) {
            if (entry.row) ours.set(entry.row, id);
        }
        const keep: typeof lines = [];
        for (const line of lines) {
            const row = line?.row;
            const series = line?.series;
            // 拿不到 series（环境 / 测试 stub）→ 判断不了，**不要动** ✓
            if (!row || !series) { keep.push(line); continue; }
            // 我们自己的行：交给「按家族清」那一套（见 apply 里的 aliveFamilies），
            // 这里再判一次会把还在用的行删掉、下一拍又重建（闪 + 顺序乱 ✗）
            if (ours.has(row) || live.has(series)) { keep.push(line); continue; }
            try { row.remove(); } catch { /* ignore */ }
        }
        if (keep.length !== lines.length) {
            try { (legend as { _lines?: unknown[] })._lines = keep; } catch {
                /* ignore */
            }
        }
    }

    /** 取某个线条保存过的样式（设置菜单重新打开时用 ✓） */
    styleOf(key: string): Partial<IndicatorStyleState> {
        return { ...(this.styleOverrides.get(key) || {}) };
    }

    /** 把保存过的样式套到后端新推来的 item 上（重连 / 新 K 线 / 参数重算 ✓） */
    private _applyStyleOverride(item: IndicatorLine): void {
        const saved = this.styleOverrides.get(item.key);
        if (!saved) return;
        if (saved.color !== undefined) item.color = saved.color;
        if (saved.lineWidth !== undefined) item.lineWidth = saved.lineWidth;
        if (saved.lineStyle !== undefined) item.lineStyle = saved.lineStyle;
        if (saved.priceLine !== undefined) item.priceLine = saved.priceLine;
        if (saved.priceLabel !== undefined) item.priceLabel = saved.priceLabel;
        if (saved.crosshairMarker !== undefined) {
            item.crosshairMarker = saved.crosshairMarker;
        }
        // ★ 隐藏状态也要记住：后端每秒全量推送时 item 是新的（visible 默认
        //   true）→ 不补这一行的话隐藏的指标线会“自己又出来”（用户实测 ✗）
        if (saved.visible !== undefined) item.visible = saved.visible;
    }

    /** 眼睛：与设置菜单的「显示该指标」共用同一份状态 ✓
     *
     * ⚠ **只改指标线的可见性**（`applyOptions({visible})`）：
     * 图例行 / 指标标签 / 齿轮都不动（用户反复强调的要求 ✓）。
     */
    setVisible(key: string, visible: boolean): void {
        const saved = { ...(this.styleOverrides.get(key) || {}), visible };
        this.styleOverrides.set(key, saved);
        const item = this.lastItems.find((row) => row.key === key);
        if (item) item.visible = visible;
        const entry = this.legendRows.get(key);
        const series = (entry?.series || this._seriesOf(key)) as
            unknown as { applyOptions?: Function } | undefined;
        // ★ 默认图例（pylightcharts `Legend`）负责把**眼睛图标**也切成
        //   开 / 闭眼；找不到就算了（不影响指标线）✓
        const legend = this.getLegend?.() as unknown as {
            setSeriesVisible?: (series: unknown, visible: boolean) => unknown;
        } | null;
        if (series) {
            try {
                series.applyOptions?.({ visible });
            } catch { /* ignore */ }
            try {
                legend?.setSeriesVisible?.(series, visible);
            } catch { /* ignore */ }
        }
        // ★ 副图：最后一条线隐藏 → 收起 pane；重新显示 → 重建 pane ✓
        try {
            this.apply({ type: 'indicator', symbol: '', items: this.lastItems });
        } catch { /* ignore */ }
    }

    /** 设置菜单「应用」：样式 / 可见性直接作用到序列 + 记住 ✓ */
    applyStyle(key: string, state: IndicatorStyleState): void {
        const before = this.lastItems.find((row) => row.key === key)?.visible;
        const saved: Partial<IndicatorStyleState> = {
            lineStyle: state.lineStyle,
            lineWidth: state.lineWidth,
            color: state.color,
            priceLine: state.priceLine,
            priceLabel: state.priceLabel,
            visible: state.visible,
            crosshairMarker: state.crosshairMarker,
        };
        this.styleOverrides.set(key, saved);
        const entry = this.legendRows.get(key);
        const series = (entry?.series || this._seriesOf(key)) as
            unknown as { applyOptions?: Function } | undefined;
        if (!series?.applyOptions) {
            // ★ 蜡烛 / 信号这类序列不在 `_seriesOf` 里 → 至少把颜色刷到
            //   图例色点上，否则用户会以为“选了颜色没反应”（用户实测 ✗）
            this._paintLegend(key, state.color);
            return;
        }
        try {
            series.applyOptions({
                color: state.color,
                lineColor: state.color,
                lineWidth: state.lineWidth,
                lineStyle: state.lineStyle,
                priceLineVisible: state.priceLine,
                lastValueVisible: state.priceLabel,
                crosshairMarkerVisible: state.crosshairMarker,
                visible: state.visible,
            });
        } catch {
            /* ignore */
        }
        if (state.visible !== undefined && state.visible !== before) {
            try {
                this.apply({ type: 'indicator', symbol: '',
                             items: this.lastItems });
            } catch { /* ignore */ }
        }
        // ★ 折线的每个点可能带着**旧的逐点颜色**（`_lineDataFor` 只在缺口点
        //   设透明色了，但已经画上去的数据还是老颜色）→ 这里用新颜色重设一遍，
        //   否则在「本地图表」这种没有后续推送的页面上选了颜色也不变 ✗
        try {
            const item = this.lastItems.find((row) => row.key === key);
            if (item && item.kind !== 'candles' && item.kind !== 'hist'
                    && (item.kind === 'line' || !item.kind)) {
                const target = series as unknown as {
                    setData?: (rows: unknown[]) => void };
                if (target.setData && Array.isArray(item.data)) {
                    target.setData(this._lineDataFor(item, state.color) as never);
                }
            }
        } catch {
            /* ignore */
        }
        // ★ 左上角图例的色点也是“跟随颜色”的一部分（以前永远停在旧色 ✗）
        this._paintLegend(key, state.color);
    }

    /** 把某个指标在图例里的色点改成新颜色（原生图例 + 页面自定义图例 ✓） */
    private _paintLegend(key: string, color?: string): void {
        if (!color) return;
        const entry = this.legendRows.get(key);
        const row = entry?.row as HTMLElement | undefined;
        try {
            row?.querySelectorAll?.('.legend-swatch')
                .forEach((node) => {
                    const swatch = node as HTMLElement;
                    swatch.style.background = color;
                    swatch.dataset.color = color;
                });
        } catch {
            /* ignore */
        }
    }

    /** 跟随主题：副图现在是主图的 pane，**主图 applyOptions 就够了** ✓ */
    applyTheme(_theme: 'light' | 'dark'): void {
        // 副图 = 主图的 pane（同一个 chart）→ 主题由主图统一应用 ✓
    }

    /** 主图 resize 时副图自动跟着变（同一个 chart ✓） */
    resize(_width: number): void {
        // 无需处理：pane 跟 chart 同宽
    }

    get keys(): string[] {
        return this.lastItems.map((item) => item.key);
    }

    /** 图例里的指标标签 key（测试用：验证隐藏时标签不会消失 ✓） */
    get legendKeys(): string[] {
        return [...this.legendRows.keys()];
    }

    /** 线条 key → 指标 source（`tv:MACD:trend` → `tv:MACD`）✓
     *
     * 不能简单 `split(':')[0]`：`tv:` / `pi:` 的 key 本身带冒号，
     * 否则删 `tv:MACD` 会把 `tv:RSI` 一起物理删掉（用户 2026-11-24 实测：
     * 副图删一个，另一个副图消失但左上角标签还在 ✗）。
     */
    private static _sourceOf(value: unknown): string {
        const text = String(value || '').trim();
        const lower = text.toLowerCase();
        if (lower.startsWith('tv:')) {
            return text.split(':').slice(0, 2).join(':').toLowerCase();
        }
        if (lower.startsWith('pi:')) {
            return (text.split(':').length >= 3
                ? text.slice(0, text.lastIndexOf(':')) : text).toLowerCase();
        }
        return text.split(':')[0].toLowerCase();
    }

    /** 删掉某个**指标**的全部线（`source` = 目录 key；不等后端补丁也行 ✓） */
    removeSource(source: string): void {
        const base = IndicatorLayer._sourceOf(source);
        const hit = (key: unknown): boolean =>
            IndicatorLayer._sourceOf(key) === base;
        // ★ v1.3.7-109：**先物理删掉注册表里的残留序列**（不管它在不在
        //   `lastItems` 里）—— 用户实测：图上还挂着一个大写 `tqta_MACD`，
        //   删除菜单里看不到它，点删除也没反应 ✗
        let removed = false;
        for (const [key, series] of [...this.overlaySeries]) {
            if (!hit(key)) continue;
            try {
                this.getMainChart()?.removeSeries(series);
            } catch { /* ignore */ }
            this.overlaySeries.delete(key);
            this._dropLegendRow(key);
            removed = true;
        }
        for (const [paneKey, handle] of [...this.panes]) {
            for (const [key, series] of [...handle.series]) {
                if (!hit(key)) continue;
                try {
                    this.getMainChart()?.removeSeries(series as never);
                } catch { /* ignore */ }
                handle.series.delete(key);
                this._dropLegendRow(key);
                removed = true;
            }
            if (!handle.series.size) {
                this.panes.delete(paneKey);
                this._removePane(paneKey, handle);
            }
        }
        for (const key of [...this.legendRows.keys()]) {
            if (hit(key)) this._dropLegendRow(key);
        }
        const keep = this.lastItems.filter((item) =>
            !hit(item.source || item.key));
        if (keep.length !== this.lastItems.length) {
            this.apply({ type: 'indicator', symbol: '', items: keep });
        } else if (removed) {
            // 后端列表里本来就没有它 → 只清理残留，不用再 apply ✓
            this.lastItems = keep;
        }
    }

    clear(): void {
        this.apply({ type: 'indicator', symbol: '', items: [] });
    }

    /** 物理清空：所有序列 / 副图 / 图例 / 缓存（换合约用 ✓ v1.3.7-111） */
    private _dropEverything(): void {
        for (const series of this.overlaySeries.values()) {
            try {
                this.getMainChart()?.removeSeries(series as never);
            } catch { /* ignore */ }
        }
        this.overlaySeries.clear();
        for (const [paneKey, handle] of [...this.panes.entries()]) {
            for (const series of handle.series.values()) {
                try {
                    this.getMainChart()?.removeSeries(series as never);
                } catch { /* ignore */ }
            }
            handle.series.clear();
            this.panes.delete(paneKey);
            this._removePane(paneKey, handle);
        }
        for (const [key, entry] of [...this.candleSeries]) {
            try {
                this.getMainChart()?.removeSeries(entry.series as never);
            } catch { /* ignore */ }
            this.candleSeries.delete(key);
        }
        // ★ 交易信号（自定义序列）必须**真删**：以前只清 Map，序列还留在
        //   handler 里继续画箭头 → 回到实时后图上多出一套信号，图例眼睛也
        //   管不到它（用户实测 2026-11-17 ✗）。
        const handler = this.getHandler?.() as unknown as {
            removeSeries?: Function } | null;
        for (const entry of [...this.shapeSeries.values()]) {
            try {
                if (handler?.removeSeries) {
                    handler.removeSeries(entry as never);
                } else {
                    const series = (entry as { series?: unknown }).series
                        || entry;
                    this.getMainChart()?.removeSeries(series as never);
                }
            } catch { /* ignore */ }
        }
        // ★ 这些「挂在序列上的样式」缓存必须一起清：留着的话下面重建序列时
        //   `bands.has(key)` / `spanSig` 会认为已经画过 → **bandstyle / spanstyle /
        //   tablestyle / watermark 在进出回放后消失**（用户实测 2026-11-17 ✗）
        for (const entry of this.bands.values()) {
            try {
                (entry.upper as unknown as {
                    detachPrimitive?: (p: unknown) => void;
                }).detachPrimitive?.(entry.fill);
            } catch { /* ignore */ }
        }
        this.bands.clear();
        this.spans.clear();
        this.spanSig.clear();
        // ★ 箭头 / 自定义序列的内容指纹也要清：留着的话重建序列时会误判
        //   "内容没变" → **图例行和箭头都建不出来了**（换合约 / 进出回放 ✗）
        this.shapeSig.clear();
        this.markerSig.clear();
        for (const node of this.tables.values()) {
            try { node.remove(); } catch { /* ignore */ }
        }
        this.tables.clear();
        this.tableOffsets.clear();
        for (const node of this.watermarks.values()) {
            try { node.remove(); } catch { /* ignore */ }
        }
        this.watermarks.clear();
        this.shapeSeries.clear();
        for (const series of [...this.markerSeries.values()]) {
            try {
                this.getMainChart()?.removeSeries(series as never);
            } catch { /* ignore */ }
        }
        this.markerSeries.clear();
        this.markerPrimitive.clear();
        this.lastItems = [];
        // ★ 图例行也必须**真删**：以前只清 Map，行留在图例里不归任何人管
        //   → 换合约 / 进回放时每清一次就多一组标签（用户实测 2026-11-17 ✗）
        const owned = new Set<HTMLDivElement>();
        for (const entry of this.legendRows.values()) {
            if (!entry.row) continue;
            owned.add(entry.row);
            try { entry.row.remove(); } catch { /* ignore */ }
        }
        const legend = this.getLegend?.();
        if (legend && Array.isArray(legend._lines)) {
            const lines = legend._lines as Array<{ row?: HTMLDivElement }>;
            (legend as { _lines?: unknown[] })._lines = lines.filter(
                (line) => !owned.has(line?.row as HTMLDivElement));
        }
        this.legendRows.clear();
        this.lastValues.clear();
        this.overlayState.clear();
        this.paneVisible.clear();
    }

    /** 在主图 chart 里**新增一个 pane**（不是新建 chart ✓） */
    private _addPane(): PaneHandle {
        const chart = this.getMainChart();
        if (!chart) return { index: 0, series: new Map() };
        const add = (chart as unknown as { addPane?: Function }).addPane;
        let index = Math.max(1, chart.panes().length);
        if (typeof add === 'function') {
            // `preserveEmpty=false`：删光序列的 pane 会自动消失（配合 removePane ✓）
            add.call(chart, false);
            index = Math.max(1, chart.panes().length - 1);
        }
        let pane: unknown;
        try {
            const list = chart.panes?.() || [];
            pane = list[index];
        } catch { /* ignore */ }
        const handle: PaneHandle = { index, series: new Map(), height: 96,
                                     pane };
        this._setPaneHeight(handle, 96);
        return handle;
    }

    /** 往指定 pane 加序列（`addSeries(type, opts, paneIndex)` ✓） */
    private _addSeriesToPane(handle: PaneHandle, item: IndicatorLine):
        ISeriesApi<'Line' | 'Histogram'> {
        const chart = this.getMainChart();
        const lwc = (window as unknown as {
            LightweightCharts?: { LineSeries?: never; HistogramSeries?: never;
                                  CandlestickSeries?: never };
        }).LightweightCharts;
        // ★ `candles` = 蜡烛型指标（`candlestyle` 的 bull/bear 配色 ✓）
        const definition = (item.kind === 'candles'
            ? lwc?.CandlestickSeries
            : (item.kind === 'hist'
                ? lwc?.HistogramSeries : lwc?.LineSeries)) as never;
        if (item.kind === 'candles') {
            const options = {
                upColor: item.upColor || '#26a69a',
                downColor: item.downColor || '#ef5350',
                borderVisible: false,
                wickUpColor: item.upColor || '#26a69a',
                wickDownColor: item.downColor || '#ef5350',
                priceLineVisible: false,
                lastValueVisible: false,
            } as never;
            const addCandle = chart?.addSeries.bind(chart) as unknown as (
                d: never, o: never, p?: number) => ISeriesApi<'Line'>;
            if (!chart) return null as never;
            return addCandle(definition, options, this._paneIndex(handle));
        }
        // 线宽 / 线型都来自 `PlotInfo.linestyle`（和 miniqt 显示一致 ✓）
        const options = {
            color: item.color,
            lineWidth: Math.min(4, Math.max(1, Number(item.lineWidth) || 1)),
            lineStyle: Number(item.lineStyle) || 0,
            priceLineVisible: item.priceLine !== false,
            lastValueVisible: item.priceLabel !== false,
            crosshairMarkerVisible: item.crosshairMarker !== false,
            // ★ 隐藏的指标线（眼睛 / 设置里的「显示该指标」）重建后仍隐藏 ✓
            visible: item.visible !== false,
        } as never;
        // ★ 柱状指标的**柱底基线**（`LineStyle.vbar_base`）：LWC 的选项叫 `base`
        //   以前没传 → 柱子永远从 0 画起（如 RSI 想绕 50 振荡就画不出来 ✗）
        if (item.kind === 'hist' && item.base !== undefined
            && item.base !== null && Number.isFinite(Number(item.base))) {
            (options as Record<string, unknown>).base = Number(item.base);
        }
        if (!chart) return null as never;
        const add = chart.addSeries.bind(chart) as unknown as (
            d: never, o: never, p?: number) =>
            ISeriesApi<'Line' | 'Histogram'>;
        return add(definition, options, this._paneIndex(handle));
    }

    /** 副图高度（`pane.setHeight`；拖分隔条时 LWC 自己会改 ✓） */
    private _setPaneHeight(handle: PaneHandle, height: number): void {
        const chart = this.getMainChart();
        if (!chart || handle.height === height) return;
        handle.height = height;
        try {
            const pane = chart.panes()[this._paneIndex(handle)] as unknown as {
                setHeight?: (value: number) => void;
            } | undefined;
            pane?.setHeight?.(height);
        } catch { /* 老版本 LWC 没有 setHeight → 平均拉伸 ✓ */ }
    }
}
