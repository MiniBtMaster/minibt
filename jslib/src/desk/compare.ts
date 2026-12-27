/** 图表比较商品：新价格轴 / 蜡烛图 ✓
 *  纯逻辑 / 类型在 `compare-core.ts`（随核心包打包），本文件只保留
 *  `CompareSeries` 类，由 `desk-chart-compare.js` 按需加载。 */
import {
    CandlestickSeries, LineSeries, PriceScaleMode,
} from 'lightweight-charts';
import {
    DEFAULT_COMPARE_CANDLE_STYLE, candleColor, compareBarsSignature,
    normalizeCompareCandleStyle,
    type CompareCandleStyle, type CompareMode, type ComparePayload,
} from './compare-core';

export * from './compare-core';

export class CompareSeries {
    private handler: any = null;
    private series: any = null;
    /** 当前模式：same = 与主图共用右轴（显示比较商品真实价格）✓ */
    private mode: CompareMode = 'price';
    private borderColor?: string;
    private candleStyle: CompareCandleStyle = {...DEFAULT_COMPARE_CANDLE_STYLE};
    private barsSig = '';
    private candleSig = '';
    private borderSig = '';

    clear(): void {
        const chart = this.handler?.chart;
        (this.handler as {setLeftScaleVisible?: (v: boolean) => void})
            ?.setLeftScaleVisible?.(false);
        if (this.series) {
            try {
                this.series.priceScale().applyOptions({visible: false});
            } catch { /* ignore */ }
            try { chart?.removeSeries?.(this.series); } catch { /* ignore */ }
        }
        try {
            chart?.applyOptions?.({leftPriceScale: {visible: false}});
        } catch { /* ignore */ }
        (this.handler as {setLeftScaleVisible?: (v: boolean) => void})
            ?.setLeftScaleVisible?.(false);
        this.series = null;
        this.handler = null;
        this.barsSig = '';
        this.candleSig = '';
        this.borderSig = '';
    }

    setCandleStyle(style: CompareCandleStyle): void {
        const next = normalizeCompareCandleStyle(style);
        const sig = JSON.stringify(next);
        if (sig === this.candleSig) return;
        this.candleStyle = next;
        this.candleSig = sig;
        if (!this.series || (this.mode !== 'candles'
                && this.mode !== 'candles-same')) return;
        const value = this.candleStyle;
        const opacity = value.useDefault ? 0.6 : value.opacity;
        try {
            this.series.applyOptions({
                upColor: candleColor(value.bodyUp, opacity),
                downColor: candleColor(value.bodyDown, opacity),
                borderUpColor: candleColor(value.borderUp, opacity),
                borderDownColor: candleColor(value.borderDown, opacity),
                wickUpColor: candleColor(value.wickUp, opacity),
                wickDownColor: candleColor(value.wickDown, opacity),
            });
        } catch { /* ignore */ }
    }

    /** 同一 symbol / mode 的实时更新：只 setData，不重建 series ✓ */
    update(payload: ComparePayload): boolean {
        if (!this.series) return false;
        const mode: CompareMode = payload.mode === 'candles'
            ? 'candles' : payload.mode === 'candles-same'
                ? 'candles-same' : (payload.mode === 'same' ? 'same' : 'price');
        if (mode !== this.mode) return false;
        this.candleStyle = normalizeCompareCandleStyle(payload.candleStyle);
        if (mode === 'candles' || mode === 'candles-same') {
            this.setCandleStyle(this.candleStyle);
        }
        const bars = Array.isArray(payload.bars) ? payload.bars : [];
        const barsSig = compareBarsSignature(bars);
        if (barsSig !== this.barsSig) {
            this.barsSig = barsSig;
            if (mode === 'candles' || mode === 'candles-same') {
                this.series.setData(bars.map((bar) => ({
                    time: bar.time as never,
                    open: Number(bar.open), high: Number(bar.high),
                    low: Number(bar.low), close: Number(bar.close),
                })));
            } else {
                this.series.setData(bars.map((bar) => ({
                    time: bar.time as never,
                    value: Number(bar.close),
                })));
            }
        }
        const nextBorder = payload.borderColor || this.borderColor || '';
        this.borderColor = nextBorder || undefined;
        if (mode !== 'same' && mode !== 'candles-same'
                && nextBorder !== this.borderSig) {
            this.borderSig = nextBorder;
            this.setBorderColor(nextBorder);
        }
        return true;
    }

    setBorderColor(color?: string): void {
        if (!color) return;
        this.borderColor = color;
        try {
            this.series?.priceScale?.().applyOptions?.({
                borderColor: color, borderVisible: true,
            });
        } catch { /* ignore */ }
    }

    /** 指标标签重建后确保左轴可见（probe 已提前建好左轴）✓ */
    refreshLeftScale(): void {
        if (this.mode === 'same' || this.mode === 'candles-same') {
            (this.handler as {setLeftScaleVisible?: (v: boolean) => void})
                ?.setLeftScaleVisible?.(false);
            return;
        }
        (this.handler as {setLeftScaleVisible?: (v: boolean) => void})
            ?.setLeftScaleVisible?.(true);
        try {
            this.series?.priceScale?.().applyOptions?.({
                visible: true,
                autoScale: true,
                mode: PriceScaleMode.Normal,
                scaleMargins: {top: 0.1, bottom: 0.1},
                ...(this.borderColor ? {
                    borderColor: this.borderColor,
                    borderVisible: true,
                } : {}),
            });
        } catch { /* ignore */ }
    }

    /** 比较商品左侧价格轴宽度（用于指标标签避让；无 series = 0 ✓） */
    leftWidth(): number {
        if (this.mode === 'same' || this.mode === 'candles-same') return 0;
        try {
            const width = Number(this.series?.priceScale?.()?.width?.() || 0);
            return Number.isFinite(width) && width > 0 ? width : 0;
        } catch {
            return 0;
        }
    }

    attach(handler: unknown, payload: ComparePayload): void {
        this.clear();
        const target = handler as { chart?: any; series?: any } | null;
        const chart = target?.chart;
        if (!chart?.addSeries) return;
        this.handler = target;
        const mode: CompareMode = payload.mode === 'candles'
            ? 'candles' : payload.mode === 'candles-same'
                ? 'candles-same' : (payload.mode === 'same' ? 'same' : 'price');
        this.mode = mode;
        this.borderColor = payload.borderColor;
        this.candleStyle = normalizeCompareCandleStyle(payload.candleStyle);
        const bars = Array.isArray(payload.bars) ? payload.bars : [];
        this.barsSig = compareBarsSignature(bars);
        this.candleSig = JSON.stringify(this.candleStyle);
        this.borderSig = String(payload.borderColor || this.borderColor || '');
        const sameScale = mode === 'same' || mode === 'candles-same';
        const candle = mode === 'candles' || mode === 'candles-same';
        // ★ 加第二组 series 不能把原 K 线 / 指标一起藏掉（用户实测 ✗）
        try {
            target?.series?.applyOptions?.({visible: true});
        } catch { /* ignore */ }
        // ★ 必须在 addSeries **之前**重新显示左轴；先挂 series 再显示，
        //   多 pane 下 LWC 会得到 null priceScale（用户实测 ✗）
        (target as {setLeftScaleVisible?: (v: boolean) => void})
            ?.setLeftScaleVisible?.(!sameScale);
        const options = {
            // same：用**隐藏的 overlay 价格轴**自动缩放比较商品，共用窗格但
            // 不把主 K 线压扁，也不显示左轴（用户要求）✓
            priceScaleId: sameScale ? 'compare' : 'left',
            lastValueVisible: !sameScale,
            priceLineVisible: false,
            crosshairMarkerVisible: true,
            title: payload.symbol,
        };
        if (candle) {
            const style = this.candleStyle;
            const opacity = style.useDefault ? 0.6 : style.opacity;
            this.series = chart.addSeries(CandlestickSeries, {
                ...options,
                upColor: candleColor(style.bodyUp, opacity),
                downColor: candleColor(style.bodyDown, opacity),
                borderUpColor: candleColor(style.borderUp, opacity),
                borderDownColor: candleColor(style.borderDown, opacity),
                wickUpColor: candleColor(style.wickUp, opacity),
                wickDownColor: candleColor(style.wickDown, opacity),
            });
            this.series.setData(bars.map((bar) => ({
                time: bar.time as never,
                open: Number(bar.open),
                high: Number(bar.high),
                low: Number(bar.low),
                close: Number(bar.close),
            })));
        } else {
            this.series = chart.addSeries(LineSeries, {
                ...options,
                color: '#2196f3',
                lineWidth: 2,
            });
            this.series.setData(bars.map((bar) => ({
                time: bar.time as never,
                value: Number(bar.close),
            })));
        }
        if (sameScale) {
            // 隐藏 overlay 轴：只让比较线 / 蜡烛按自己的可视范围自适应，
            // 右轴仍属于主 K 线；这样价格差很大时主图也不会被压缩 ✓
            try {
                this.series.priceScale().applyOptions({
                    visible: false,
                    autoScale: true,
                });
            } catch { /* ignore */ }
            return;
        }
        // ★ 不能走 `chart.priceScale('left')`：有副图（多 pane）时 LWC 5.2
        //   会抛 `Value is null`。先让 chart 重新显示左轴，再挂 series 自己的
        //   priceScale（多 pane 下这是唯一可靠的组合 ✓）
        (target as {setLeftScaleVisible?: (v: boolean) => void})
            ?.setLeftScaleVisible?.(true);
        try {
            this.series.priceScale().applyOptions({
                visible: true,
                autoScale: true,
                mode: PriceScaleMode.Normal,
                scaleMargins: {top: 0.1, bottom: 0.1},
                ...(this.borderColor ? {
                    borderColor: this.borderColor,
                    borderVisible: true,
                } : {}),
            });
        } catch { /* ignore */ }
    }
}
