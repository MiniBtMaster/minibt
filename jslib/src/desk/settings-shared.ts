/** 设置页共享常量 / 画线默认样式（settings-page 与懒加载图表配置子页共用）✓ */
import { settingsT } from './i18n/settings-dict';

/** 设置页画线默认样式（测试 / 后端回推兼容 ✓） */
export function drawingDefaultsOf(raw: unknown): {
    lineColor: string; lineStyle: number; width: number;
    opacity?: number; fillOpacity?: number;
} {
    const data = raw && typeof raw === 'object'
        ? raw as Record<string, unknown> : {};
    const color = String(data.lineColor || '').trim();
    const lineColor = /^#[0-9a-f]{6}$/i.test(color) ? color : '#1E80F0';
    const style = Number(data.lineStyle);
    const lineStyle = Number.isFinite(style)
        ? Math.max(0, Math.min(4, Math.round(style))) : 0;
    const width = Number(data.width);
    const out: {
        lineColor: string; lineStyle: number; width: number;
        opacity?: number; fillOpacity?: number;
    } = {
        lineColor,
        lineStyle,
        width: Number.isFinite(width)
            ? Math.max(1, Math.min(12, Math.round(width))) : 4,
    };
    for (const key of ['opacity', 'fillOpacity'] as const) {
        if (data[key] === undefined || data[key] === null) continue;
        const number = Number(data[key]);
        if (Number.isFinite(number)) {
            out[key] = Math.max(0.05, Math.min(1,
                Math.round(number * 100) / 100));
        }
    }
    return out;
}

/** O9 画线工具默认值设置页：常见画线工具中文名 ✓ */
export const TOOL_DEFAULT_LABELS: Record<string, string> = {
    TrendLine: '趋势线', HorizontalLine: '水平线', VerticalLine: '垂直线',
    RayLine: '射线', TrendRay: '趋势射线', ExtendedLine: '延长线',
    ParallelChannel: '平行通道', PriceChannel: '价格通道',
    RegressionTrend: '回归趋势', AnchoredVwap: '锚定 VWAP',
    VolumeProfile: '成交量分布', Position: '仓位', LongPosition: '多头仓位',
    ShortPosition: '空头仓位', Measure: '测量', InfoLine: '信息线',
    Forecast: '预测', DateRange: '日期范围', DatePriceRange: '日期价格范围',
    FibonacciRetracement: '斐波那契回调',
    FibonacciExtension: '斐波那契扩展', FibChannel: '斐波那契通道',
    GannFan: '江恩扇形', Box: '矩形', Channel: '通道',
    Ellipse: '椭圆', Triangle: '三角形', PathDrawing: '路径',
    Polyline: '折线', Brush: '画笔', Highlighter: '荧光笔',
    TextDrawing: '文本', NoteDrawing: '笔记', CalloutDrawing: '标注',
    CommentDrawing: '评论', PriceLabelDrawing: '价格标签',
    AnchoredText: '锚定文本', ArrowMarker: '箭头标记',
    XABCDPattern: 'XABCD 形态', ABCDPattern: 'ABCD 形态',
    CypherPattern: 'Cypher 形态', GartleyPattern: 'Gartley 形态',
    BatPattern: 'Bat 形态', ButterflyPattern: 'Butterfly 形态',
    CrabPattern: 'Crab 形态', SharkPattern: 'Shark 形态',
    MultiMeasure: '多段测量', FibTimeExtension: '斐波那契时间延伸',
    ModifiedSchiffPitchfork: '修正希夫干草叉', InsidePitchfork: '内部干草叉',
    WolfeWave: 'Wolfe Wave', ThreeDrive: 'Three-Drive',
    FiveZeroPattern: '5-0 形态', SharkVariantPattern: 'Shark 变体',
    NenStarPattern: 'Nen Star', OrderBlock: 'Order Block',
    FairValueGap: 'Fair Value Gap', SupplyDemandZone: '供需区',
    LiquiditySweep: '流动性扫单',
    HeadShoulders: '头肩形态',
    ElliottImpulse: '艾略特推动浪', ElliottCorrection: '艾略特调整浪',
    ElliottTriangle: '艾略特三角形', CrossLine: '十字线',
};

export function toolDefaultLabel(type: string): string {
    const key = String(type || '');
    return settingsT(TOOL_DEFAULT_LABELS[key] || key || '画线');
}


/** 图表数据长度候选 ✓ */
export const LENGTHS: Array<{ value: number; label: string }> = [
    { value: 500, label: '500' },
    { value: 1000, label: '1000' },
    { value: 2000, label: '2000' },
    { value: 3000, label: '3000（默认）' },
    { value: 5000, label: '5000' },
    { value: 6000, label: '6000' },
    { value: 10000, label: '10000' },
    { value: 20000, label: '20000' },
    { value: 30000, label: '30000' },
];

/** 图表历史长度候选（要 ≥ 数据长度 ✓） */
export const HISTORIES: Array<{ value: number; label: string }> = [
    { value: 1000, label: '1000' },
    { value: 2000, label: '2000' },
    { value: 3000, label: '3000' },
    { value: 5000, label: '5000' },
    { value: 6000, label: '6000（默认）' },
    { value: 10000, label: '10000' },
    { value: 20000, label: '20000' },
    { value: 30000, label: '30000' },
];

/** 初始现金预设（下拉选了直接填进输入框，也可以手动填任意值 ✓） */
export const CASH_PRESETS: Array<{ value: number; label: string }> = [
    { value: 100000, label: '10 万' },
    { value: 200000, label: '20 万' },
    { value: 300000, label: '30 万' },
    { value: 500000, label: '50 万' },
    { value: 800000, label: '80 万' },
    { value: 1000000, label: '100 万' },
];

/** 手续费模式（只能设置其中之一 ✓） */
export const FEE_MODES: Array<{ value: string; label: string }> = [
    { value: 'fixed', label: '固定手续费用（每手）' },
    { value: 'percent', label: '百分比手续费用（成交额 %）' },
];

export const ICONS: Record<string, string> = {
    bell: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M6 16V11a6 6 0 '
        + '0 1 12 0v5l2 2H4z"/><path d="M10 20a2 2 0 0 0 4 0"/></svg>',
    folder: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M3 7h6l2 2h10v10H3z"/>'
        + '</svg>',
    theme: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8"/>'
        + '<path d="M12 4v16"/></svg>',
    money: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8"/>'
        + '<path d="M12 8v8"/><path d="M9 10h4a1.5 1.5 0 010 3h-3"/></svg>',
    palette: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8"/>'
        + '<circle cx="9" cy="10" r="1.2"/><circle cx="15" cy="10" r="1.2"/>'
        + '<circle cx="12" cy="15" r="1.2"/></svg>',
    zoom: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><rect x="4" y="5" width="16" '
        + 'height="14" rx="2"/><path d="M9 12h6M12 9v6"/></svg>',
    chart: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M4 19V5M4 19h16"/>'
        + '<path d="M8 15l3-4 3 3 4-6"/></svg>',
    reset: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M4 12a8 8 0 1 1 3 6"/>'
        + '<path d="M4 5v5h5"/></svg>',
    up: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M12 20V4"/>'
        + '<path d="M6 10l6-6 6 6"/></svg>',
    down: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M12 4v16"/>'
        + '<path d="M6 14l6 6 6-6"/></svg>',
    cursor: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M5 3l14 8-6 1-2 6z"/>'
        + '</svg>',
    help: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8"/>'
        + '<path d="M9.5 9.5a2.5 2.5 0 1 1 3.6 2.3c-.7.4-.6 1.2-.6 1.7"/>'
        + '<circle cx="12" cy="16.6" r=".8" fill="currentColor"/></svg>',
    feedback: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><path d="M4 5h16v11H9l-5 4z"/>'
        + '</svg>',
    info: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7"><circle cx="12" cy="12" r="8"/>'
        + '<path d="M12 11v6"/><circle cx="12" cy="7.6" r=".9" fill="currentColor"/>'
        + '</svg>',
    keyboard: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.6"><rect x="3" y="6" width="18" '
        + 'height="12" rx="2"/><path d="M7 10h.01M11 10h.01M15 10h.01M7 14h10"/>'
        + '</svg>',
    assistant: '<svg width="18" height="18" viewBox="0 0 24 24" fill="none" '
        + 'stroke="currentColor" stroke-width="1.7">'
        + '<rect x="4" y="7" width="16" height="12" rx="3"/>'
        + '<path d="M12 3v4"/><circle cx="9" cy="13" r="1.1" fill="currentColor"/>'
        + '<circle cx="15" cy="13" r="1.1" fill="currentColor"/>'
        + '<path d="M9 16.5h6"/></svg>',
};
