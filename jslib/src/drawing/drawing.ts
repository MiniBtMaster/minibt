import {
    ISeriesApi,
    Logical,
    MouseEventParams,
    SeriesType
} from 'lightweight-charts';

import { PluginBase } from '../plugin-base';
import { realTimeOf } from './time-map';
import { DiffPoint, Point } from './data-source';
import { DrawingOptions, defaultOptions } from './options';
import { DrawingPaneView } from './pane-view';

export enum InteractionState {
    NONE,
    HOVERING,
    DRAGGING,
    DRAGGINGP1,
    DRAGGINGP2,
    DRAGGINGP3,
    DRAGGINGP4,
}

export abstract class Drawing extends PluginBase {
    /** 主图 volume series（成交量统计用；由 DrawingTool 注入 ✓） */
    volumeSeries?: ISeriesApi<SeriesType>;
    _paneViews: DrawingPaneView[] = [];
    _options: DrawingOptions;

    abstract _type: string;
    /** 副图画线所属的 pane key（主图画线为空 ✓） */
    _paneKey?: string;
    protected _points: (Point|null)[] = [];

    protected _state: InteractionState = InteractionState.NONE;
    /** 隐藏时 paneViews() 返回空；画线对象和保存数据都保留 ✓ */
    protected _visible = true;
    protected _hidden = false;
    protected _replayHidden = false;
    protected _selected = false;
    protected _groupHidden = false;
    /** 宿主保存回调（拖动 / 级别调整后落盘）✓ */
    onChange?: () => void;
    /** 画线锁定：锁定后仍可悬停（打开样式条），但不能拖动 / 删除由菜单控制 ✓ */
    protected _locked = false;

    protected _startDragPoint: Point | null = null;
    protected _latestHoverPoint: any | null = null;

    protected static _mouseIsDown: boolean = false;

    public static hoveredObject: Drawing | null = null;
    public static lastHoveredObject: Drawing | null = null;
    /** O4 多选整体拖动钩子（ToolBox 注册；返回 true 表示已处理）✓ */
    public static _groupDragHooks: Array<
        (drawing: Drawing, diff: DiffPoint) => boolean> = [];
    public static _dragSnapHooks: Array<(drawing: Drawing, point: Point,
        param: MouseEventParams, series: ISeriesApi<SeriesType>,
        state: number) => Point | null> = [];
    public static _dragSnapEndHooks: Array<() => void> = [];
    public static _positionBracketHooks: Array<(drawing: Drawing) => void> = [];

    protected _listeners: any[] = [];

    constructor(
        options?: Partial<DrawingOptions>
    ) {
        super()
        this._options = {
            ...defaultOptions,
            ...options,
        };
    }

    updateAllViews() {
        this._paneViews.forEach(pw => pw.update());
    }

    paneViews() {
        return this._visible && !this._hidden && !this._groupHidden
            && !this._replayHidden ? this._paneViews : [];
    }

    /** Item 3：回放临时隐藏（不落盘，不污染 hidden 选项）✓ */
    setReplayHidden(hidden: boolean): void {
        const next = !!hidden;
        if (this._replayHidden === next) return;
        this._replayHidden = next;
        this.requestUpdate();
    }

    get replayHidden(): boolean {
        return this._replayHidden;
    }

    setGroupHidden(hidden: boolean): void {
        this._groupHidden = !!hidden;
        this.requestUpdate();
    }

    setVisible(visible: boolean) {
        this._visible = !!visible;
        this.requestUpdate();
    }

    setHidden(hidden: boolean) {
        this._hidden = !!hidden;
        this.requestUpdate();
    }

    refresh(): void {
        this.requestUpdate();
    }

    notifyChange(): void {
        try { this.onChange?.(); } catch { /* ignore */ }
    }

    /** Item 2：持久选中态（轮廓/控制柄常显，不依赖鼠标悬停）✓ */
    setSelected(selected: boolean): void {
        this._selected = !!selected;
        this.requestUpdate();
    }

    get selected(): boolean {
        return this._selected;
    }

    /** 宿主按屏幕坐标直接命中时立即激活悬停（不依赖上一次 crosshairMoved）✓ */
    activateHover(param: MouseEventParams): void {
        if (!param) return;
        this._latestHoverPoint = param.point;
        if (this._state === InteractionState.NONE) {
            this._moveToState(InteractionState.HOVERING);
        }
        const cursor = (this as any)._hoverCursorAt?.(param);
        if (cursor) document.body.style.cursor = String(cursor);
        Drawing.hoveredObject = Drawing.lastHoveredObject = this;
    }

    /** Esc / 取消拖动：把交互状态复位 ✓ */
    resetInteraction(): void {
        this._startDragPoint = null;
        Drawing._mouseIsDown = false;
        for (const hook of Drawing._dragSnapEndHooks) {
            try { hook(); } catch { /* ignore */ }
        }
        try { this._moveToState(InteractionState.NONE); }
        catch { /* ignore */ }
        finally { this._state = InteractionState.NONE; }
    }

    get hidden() {
        return this._hidden;
    }

    get visible() {
        return this._visible && !this._hidden && !this._groupHidden
            && !this._replayHidden;
    }

    get locked() {
        return this._locked;
    }

    setLocked(locked: boolean) {
        this._locked = !!locked;
        this.requestUpdate();
    }

    applyOptions(options: Partial<DrawingOptions>) {
        this._options = {
            ...this._options,
            ...options,
        }
        this.requestUpdate();
    }

    public updatePoints(...points: (Point | null)[]) {
        for (let i=0; i<this.points.length; i++) {
            if (points[i] == null) continue;
            this.points[i] = points[i] as Point;
        }
        this.requestUpdate();
    }

    detach() {
        this._options.lineColor = 'transparent';
        this.requestUpdate();
        // ★ 副图指标被删 / 重建时 series 可能已经先被 LWC 销毁 →
        //   这里不能因为取不到 series 抛异常（否则 clearDrawings 会中断 ✗）
        try {
            const series = this.attachedSeries();
            if (series) series.detachPrimitive(this);
        } catch { /* already detached */ }
        for (const s of this._listeners) {
            document.body.removeEventListener(s.name, s.listener);
        }
        this._listeners = [];
    }

    get points() {
        return this._points;
    }

    protected _subscribe(name: keyof DocumentEventMap, listener: any) {
        document.body.addEventListener(name, listener);
        this._listeners.push({name: name, listener: listener});
    }

    protected _unsubscribe(name: keyof DocumentEventMap, callback: any) {
        document.body.removeEventListener(name, callback);

        const toRemove = this._listeners.find((x) => x.name === name && x.listener === callback)
        this._listeners.splice(this._listeners.indexOf(toRemove), 1);
    }

    _handleHoverInteraction(param: MouseEventParams) {
        this._latestHoverPoint = param.point;
        if (Drawing._mouseIsDown) {
            this._handleDragInteraction(param);
        } else {
            if (this._mouseIsOverDrawing(param)) {
                if (this._state != InteractionState.NONE) {
                    const cursor = (this as any)._hoverCursorAt?.(param);
                    if (cursor) document.body.style.cursor = String(cursor);
                    return;
                }
                this._moveToState(InteractionState.HOVERING);
                const cursor = (this as any)._hoverCursorAt?.(param);
                if (cursor) document.body.style.cursor = String(cursor);
                Drawing.hoveredObject = Drawing.lastHoveredObject = this;
            } else {
                if (this._state == InteractionState.NONE) return;
                this._moveToState(InteractionState.NONE);
                if (Drawing.hoveredObject === this) Drawing.hoveredObject = null;
            }
        }
    }

    public static _eventToPoint(param: MouseEventParams,
                                series: ISeriesApi<SeriesType>,
                                chart?: unknown) {
        if (!series || !param.point || param.logical === undefined || param.logical === null) return null;
        const barPrice = series.coordinateToPrice(param.point.y);
        if (barPrice == null) return null;
        // 每个点都要有一个**时间**：跨周期靠它重新定位（保存下来的 logical 只是当前周期的
        // 缓存）。光标落在两根 bar 之间时 param.time 是 undefined，那时只能顶着旧周期的
        // bar 序号用，切周期后就会跑到看不见的地方（看起来像“丢失”）。所以这里总是
        // 吸附到最近的 bar 取一个时间。
        const rawTime = param.time
            ?? Drawing._nearestBarTime(series, param.logical as number);
        // ★ 时间轴压缩：图给的是**画布时间** → 落盘一律存真实时间 ✓
        const time = chart ? realTimeOf(chart, rawTime) : rawTime;
        return {
            time: time ?? null,
            logical: param.logical,
            price: barPrice.valueOf(),
        }
    }

    /** 离 logical 最近的 bar 时间（超出数据范围时吸附到首/末根） */
    protected static _nearestBarTime(series: ISeriesApi<SeriesType>, logical: number) {
        const data = series.data();
        if (!data.length) return null;
        const index = Math.min(data.length - 1, Math.max(0, Math.round(logical)));
        return data[index]?.time ?? null;
    }

    protected static _getDiff(p1: Point, p2: Point): DiffPoint {
        const diff: DiffPoint = {
            logical: p1.logical-p2.logical,
            price: p1.price-p2.price,
        }
        return diff;
    }

    /** O4 整体平移（多选对齐 / 等距分布 / 整体拖动）✓ */
    translateBy(logicalDiff: number, priceDiff: number): void {
        if (!Number.isFinite(Number(logicalDiff))) logicalDiff = 0;
        if (!Number.isFinite(Number(priceDiff))) priceDiff = 0;
        if (!logicalDiff && !priceDiff) return;
        for (const point of this.points) {
            if (point) this._addDiffToPoint(point, logicalDiff, priceDiff);
        }
        this.requestUpdate();
    }

    protected _addDiffToPoint(point: Point | null, logicalDiff: number, priceDiff: number) {
        if (!point) return;
        point.logical = point.logical + logicalDiff as Logical;
        point.price = point.price+priceDiff;
        // 拖动后重新取时间。超出数据范围时 dataByIndex 是 undefined，不要因此把已有的
        // 时间抹成 null —— 那会让这个点失去跨周期的锚。
        const bar = this.series.dataByIndex(Math.round(point.logical));
        // ★ 画布时间 → 真实时间（压缩后 `series.data()` 的时间是虚拟的 ✓）
        const mapped = bar?.time
            ? realTimeOf((this as any).chart, bar.time) : null;
        point.time = (mapped ?? point.time) as any;
    }

    protected _handleMouseDownInteraction = () => {
        // if (Drawing._mouseIsDown) return;
        if (this._locked) return;
        Drawing._mouseIsDown = true;
        this._onMouseDown();
    }

    protected _handleMouseUpInteraction = () => {
        // if (!Drawing._mouseIsDown) return;
        Drawing._mouseIsDown = false;
        this._moveToState(InteractionState.HOVERING);
    }

    private _handleDragInteraction(param: MouseEventParams): void {
        if (this._locked) return;
        if (this._state != InteractionState.DRAGGING &&
            this._state != InteractionState.DRAGGINGP1 &&
            this._state != InteractionState.DRAGGINGP2 &&
            this._state != InteractionState.DRAGGINGP3 &&
            this._state != InteractionState.DRAGGINGP4) {
            return;
        }
        let mousePoint = Drawing._eventToPoint(
            param, this.series, (this as any).chart);
        if (!mousePoint) return;
        for (const hook of Drawing._dragSnapHooks) {
            try {
                const snapped = hook(this, mousePoint, param,
                    this.series, Number(this._state));
                if (snapped) { mousePoint = snapped; break; }
            } catch { /* ignore */ }
        }
        this._startDragPoint = this._startDragPoint || mousePoint;

        const diff = Drawing._getDiff(mousePoint, this._startDragPoint);
        let handled = false;
        for (const hook of Drawing._groupDragHooks) {
            try {
                if (hook(this, diff)) { handled = true; break; }
            } catch { /* ignore */ }
        }
        if (!handled) this._onDrag(diff);
        this.requestUpdate();

        this._startDragPoint = mousePoint;
    }

    protected abstract _onMouseDown(): void;
    protected abstract _onDrag(diff: DiffPoint): void;
    protected abstract _moveToState(state: InteractionState): void;
    protected abstract _mouseIsOverDrawing(param: MouseEventParams): boolean;
}
