/**
 * 画线工具注册表：工具栏 / 分组菜单 / 持久化恢复共用一份定义 ✓
 *
 * `DrawingTool` 只关心 `requiredPoints` + 构造函数；这里把分类、按钮名、
 * 恢复用的 `_type` 统一起来，后面加工具只改这一处。
 */
import type { Drawing } from '../drawing/drawing';
import { TrendLine } from '../trend-line/trend-line';
import { HorizontalLine } from '../horizontal-line/horizontal-line';
import { RayLine } from '../horizontal-line/ray-line';
import { VerticalLine } from '../vertical-line/vertical-line';
import { Box } from '../box/box';
import { FibonacciRetracement } from '../fibonacci/fibonacci';
import { Measure } from '../measure/measure';
import { MultiMeasure } from '../measure/multi-measure';
import {
    FairValueGap, LiquiditySweep, OrderBlock, SupplyDemandZone,
} from '../shapes/smc-tools';
import { ParallelChannel } from '../channel/channel';
import { Position } from '../position/position';
import { AndrewsPitchfork } from '../pitchfork/pitchfork';
import { Triangle } from '../triangle/triangle';
import { FibonacciExtension } from '../fib-extension/fibonacci-extension';
import { GannFan } from '../gann-fan/gann-fan';
import {
    Arrow, Circle, DatePriceRange, DateRange, Ellipse, ExtendedLine,
    FibArcs, FibCircles, FibSpeedFan, FibTimeZone, FlatTopBottom,
    GannBox, GannSquare,
} from '../shapes/two-point-shapes';
import { FibChannel } from '../shapes/fib-channel';
import { FibTimeExtension } from '../shapes/two-point-shapes';
import { CrossLine } from '../shapes/cross-line';
import { VolumeProfile } from '../volume-profile/volume-profile';
import {
    ABCDPattern, AnchoredText, AnchoredVwap, ArrowMarker, BatPattern,
    FiveZeroPattern, InsidePitchfork, ModifiedSchiffPitchfork,
    NenStarPattern, SharkVariantPattern, ThreeDrivePattern,
    WolfeWavePattern,
    BrushDrawing, ButterflyPattern, CalloutDrawing, CommentDrawing,
    CrabPattern, CypherPattern, ElliottCorrection, ElliottImpulse,
    ElliottTriangle, ExtraArc, Forecast, GartleyPattern, HeadShouldersPattern,
    SharkPattern,
    HighlighterDrawing, InfoLine, LineBrush, LongPosition, NoteDrawing,
    PathDrawing, PolylineDrawing, PriceChannel, PriceLabelDrawing,
    RegressionTrend, RotatedRectangle, SchiffPitchfork, ShortPosition,
    TextDrawing, TrendAngle, TrendRay, XABCDPattern,
} from '../shapes/extra-tools';

export type DrawingCategory = 'line' | 'channel' | 'fib' | 'gann'
    | 'pattern' | 'forecast' | 'measure' | 'shape' | 'volume'
    | 'annotation';

export interface DrawingToolDef {
    id: string;
    label: string;
    category: DrawingCategory;
    type: new (...args: any[]) => Drawing;
    /** 菜单按钮的简易 SVG（24×24，currentColor） */
    icon: string;
}

export const DRAWING_CATEGORY_LABEL: Record<DrawingCategory, string> = {
    line: '线',
    channel: '通道',
    fib: '斐波那契',
    gann: '江恩',
    pattern: '形态',
    forecast: '预测 / 仓位',
    measure: '测量',
    shape: '形状',
    volume: '成交量',
    annotation: '文本和笔记',
};

/** TalyxTerminal 风格画线工具栏分组：每一类一个按钮（主按钮 = 上次工具，箭头 = 组内菜单）✓ */
export type DrawingToolbarGroupId = 'lines' | 'channels' | 'fib_gann'
    | 'geometry' | 'patterns' | 'measurement_position' | 'annotation'
    | 'volume';

export interface DrawingToolbarGroup {
    id: DrawingToolbarGroupId;
    label: string;
    categories: DrawingCategory[];
    defaultTool: string;
}

export const DRAWING_TOOLBAR_GROUPS: DrawingToolbarGroup[] = [
    {id: 'lines', label: '线', categories: ['line'], defaultTool: 'trend'},
    {id: 'channels', label: '通道和叉形', categories: ['channel'],
        defaultTool: 'channel'},
    {id: 'fib_gann', label: '斐波那契和江恩', categories: ['fib', 'gann'],
        defaultTool: 'fib'},
    {id: 'geometry', label: '形状', categories: ['shape'], defaultTool: 'box'},
    {id: 'patterns', label: '形态', categories: ['pattern'],
        defaultTool: 'triangle'},
    {id: 'measurement_position', label: '预测和测量',
        categories: ['forecast', 'measure'], defaultTool: 'measure'},
    {id: 'annotation', label: '文本和笔记', categories: ['annotation'],
        defaultTool: 'anchored_text'},
    {id: 'volume', label: '成交量', categories: ['volume'],
        defaultTool: 'volume_profile'},
];

/** Talyx 风格快捷键提示（平铺在分类菜单行尾）✓ */
export const DRAWING_TOOL_SHORTCUTS: Record<string, string> = {
    lines: 'Alt+D',    channels: 'Alt+E',    fib_gann: 'Alt+I',    geometry: 'Alt+J',
    patterns: 'Alt+K',    measurement_position: 'Alt+L',    annotation: 'Alt+O',    volume: 'Alt+Q',
    trend: 'Alt+T',    ray: 'Alt+R',    horizontal: 'Alt+H',    vertical: 'Alt+V',
    cross: 'Alt+S',    extended: 'Alt+U',    flat: 'Alt+W',    channel: 'Alt+C',
    pitchfork: 'Alt+A',    fib: 'Alt+F',    fib_ext: 'Alt+X',    fib_time: 'Alt+Y',
    fib_time_ext: 'Alt+Shift+F1',    fib_channel: 'Alt+Z',    fib_speed: 'Alt+0',    fib_arcs: 'Alt+1',
    fib_circles: 'Alt+2',    gann: 'Alt+N',    gann_square: 'Alt+3',    gann_box: 'Alt+4',
    triangle: 'Alt+G',    position: 'Alt+P',    measure: 'Alt+M',    multi_measure: 'Alt+Shift+F2',
    date_range: 'Alt+5',    date_price_range: 'Alt+6',    box: 'Alt+B',    order_block: 'Alt+Shift+F3',
    fair_value_gap: 'Alt+Shift+F4',    supply_demand: 'Alt+Shift+F5',    liquidity_sweep: 'Alt+Shift+F6',    arrow: 'Alt+7',
    circle: 'Alt+8',    ellipse: 'Alt+9',    info_line: 'Alt+Shift+A',    trend_angle: 'Alt+Shift+B',
    trend_ray: 'Alt+Shift+C',    path: 'Alt+Shift+D',    price_channel: 'Alt+Shift+E',    regression_trend: 'Alt+Shift+F',
    schiff_pitchfork: 'Alt+Shift+G',    modified_schiff: 'Alt+Shift+F7',    inside_pitchfork: 'Alt+Shift+F8',    rotated_rect: 'Alt+Shift+H',
    arc: 'Alt+Shift+I',    brush: 'Alt+Shift+J',    line_brush: 'Alt+Shift+K',    highlighter: 'Alt+Shift+L',
    polyline: 'Alt+Shift+M',    text: 'Alt+Shift+N',    note: 'Alt+Shift+O',    callout: 'Alt+Shift+P',
    comment: 'Alt+Shift+Q',    price_label: 'Alt+Shift+R',    anchored_text: 'Alt+Shift+S',    arrow_marker: 'Alt+Shift+T',
    xabcd: 'Alt+Shift+U',    abcd: 'Alt+Shift+V',    cypher: 'Alt+Shift+W',    gartley: 'Alt+Shift+X',
    bat: 'Alt+Shift+Y',    butterfly: 'Alt+Shift+Z',    crab: 'Alt+Shift+0',    shark: 'Alt+Shift+1',
    wolfe: 'Alt+Shift+F9',    three_drive: 'Alt+Shift+F10',    five_zero: 'Alt+Shift+F11',    shark_variant: 'Alt+Shift+F12',
    nen_star: 'Alt+Shift+Escape',    head_shoulders: 'Alt+Shift+2',    elliott_impulse: 'Alt+Shift+3',    elliott_correction: 'Alt+Shift+4',
    elliott_triangle: 'Alt+Shift+5',    forecast: 'Alt+Shift+6',    long_position: 'Alt+Shift+7',    short_position: 'Alt+Shift+8',
    anchored_vwap: 'Alt+Shift+9',    volume_profile: 'Alt+Q',
};



const _line = (d: string) => `<svg width="16" height="16" viewBox="0 0 24 24"
    fill="none" stroke="currentColor" stroke-width="1.6"
    stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;

const ICON = {
    trend: _line('<path d="M4 19L20 5"/><circle cx="4" cy="19" r="1.4"/><circle cx="20" cy="5" r="1.4"/>'),
    ray: _line('<path d="M4 18L20 6"/><path d="M17 5l3 1-1 3"/>'),
    horizontal: _line('<path d="M3 12h18"/><path d="M7 9l-3 3 3 3M17 9l3 3-3 3"/>'),
    vertical: _line('<path d="M12 3v18"/><path d="M9 7l3-3 3 3M9 17l3 3 3-3"/>'),
    box: _line('<rect x="4" y="6" width="16" height="12" rx="1"/>'),
    ext: _line('<path d="M3 19L21 5"/><path d="M3 19L6 15M21 5l-3 4"/>'),
    flat: _line('<path d="M3 8h18M3 16h18"/>'),
    channel: _line('<path d="M4 17L20 7M4 21L20 11"/>'),
    pitchfork: _line('<path d="M4 21L18 5M4 15L18 2M4 21L16 2"/>'),
    fib: _line('<path d="M4 6h16M4 12h16M4 18h16"/><path d="M7 4v16"/>'),
    fibTime: _line('<path d="M4 3v18M8 3v18M13 3v18M19 3v18"/>'),
    gann: _line('<path d="M4 20L20 4M4 20L20 12M4 20L16 4"/>'),
    tri: _line('<path d="M4 19L12 5l8 14z"/>'),
    pos: _line('<rect x="4" y="5" width="16" height="6"/><rect x="4" y="13" width="16" height="6"/>'),
    measure: _line('<path d="M5 19L19 5M5 19h5M19 5v5"/>'),
    arrow: _line('<path d="M4 19L20 5M20 5l-4 1M20 5l-1 4"/>'),
    circle: _line('<circle cx="12" cy="12" r="8"/>'),
    ellipse: _line('<ellipse cx="12" cy="12" rx="9" ry="6"/>'),
    dateRange: _line('<path d="M5 5v14M19 5v14M5 12h14"/>'),
    gannSquare: _line('<rect x="4" y="4" width="16" height="16"/><path d="M8 4v16M12 4v16M16 4v16M4 8h16M4 12h16M4 16h16"/>'),
    volumeProfile: _line('<path d="M4 4v16"/><path d="M6 6h10M6 10h6M6 14h8M6 18h4"/>'),
    infoLine: _line('<path d="M3 18L21 6"/><path d="M4 20h6M14 4h6"/>'),
    trendAngle: _line('<path d="M3 18h14"/><path d="M3 18L19 5"/><path d="M10 18a8 8 0 0 0 1.6-4.4"/>'),
    trendRay: _line('<path d="M4 19L20 5"/><path d="m16 5 4 0 0 4"/>'),
    priceChannel: _line('<path d="M3 9L17 4M7 20L21 15"/><path d="M5 15L19 10" stroke-dasharray="2 2"/>'),
    regression: _line('<path d="M3 17 21 7"/><path d="M4 21 20 11M4 13 20 3" stroke-dasharray="3 2"/><circle cx="12" cy="12" r="1"/>'),
    schiff: _line('<path d="M6 20 18 5M6 14 17 2M6 20 17 12"/>'),
    rotatedRect: _line('<path d="M5 8 16 4 20 15 9 19z"/>'),
    arc: _line('<path d="M4 19Q12 2 20 19"/>'),
    brush: _line('<path d="M3 18c3-7 5 2 8-4s5 3 10-7"/>'),
    lineBrush: _line('<path d="M4 18L19 5"/><path d="m16 4 4 1-1 4"/>'),
    highlighter: _line('<path d="M4 17 16 5l3 3L7 20H4z"/><path d="M14 3l4 4" stroke-width="3"/>'),
    polyline: _line('<path d="M3 17 8 8 13 15 21 5"/>'),
    anchoredText: _line('<path d="M5 19 18 6"/><path d="M10 8h9M14 8v9"/>'),
    arrowMarker: _line('<path d="M12 20V5"/><path d="m7 10 5-5 5 5"/>'),
    forecast: _line('<path d="M3 18 10 12"/><path d="M10 12 20 6" stroke-dasharray="3 2"/><path d="m16 5 5-1-2 5"/>'),
    longPosition: _line('<rect x="4" y="4" width="16" height="6"/><rect x="4" y="10" width="16" height="6"/>'),
    shortPosition: _line('<rect x="4" y="4" width="16" height="6"/><rect x="4" y="10" width="16" height="6"/><path d="M12 5v9"/>'),
    anchoredVwap: _line('<path d="M3 17c4-8 7 2 12-7"/><circle cx="3" cy="17" r="1.2"/><path d="M3 20h18"/>'),
    pattern: _line('<path d="M3 17 8 5 13 15 19 7"/><circle cx="8" cy="5" r="1"/><circle cx="13" cy="15" r="1"/>'),
    text: _line('<path d="M5 6h14M12 6v13"/>'),
    note: _line('<path d="M5 4h14v13l-4 4H5z"/><path d="M9 9h7M9 12h5"/>'),
    callout: _line('<path d="M4 5h16v10H12l-4 4v-4H4z"/>'),
    comment: _line('<path d="M5 5h14v9H9l-4 4z"/>'),
    priceLabel: _line('<path d="M4 12h12"/><rect x="14" y="8" width="6" height="8"/>'),
};

export const DRAWING_TOOLS: DrawingToolDef[] = [
    // 线
    {id: 'trend', label: '趋势线', category: 'line', type: TrendLine, icon: ICON.trend},
    {id: 'ray', label: '射线（水平）', category: 'line', type: RayLine, icon: ICON.ray},
    {id: 'horizontal', label: '水平线', category: 'line', type: HorizontalLine, icon: ICON.horizontal},
    {id: 'vertical', label: '垂直线', category: 'line', type: VerticalLine, icon: ICON.vertical},
    {id: 'cross', label: '十字线', category: 'line', type: CrossLine, icon: ICON.horizontal},
    {id: 'extended', label: '延长线', category: 'line', type: ExtendedLine, icon: ICON.ext},
    {id: 'flat', label: '平顶 / 平底', category: 'line', type: FlatTopBottom, icon: ICON.flat},
    // 通道 / 叉形
    {id: 'channel', label: '平行通道', category: 'channel', type: ParallelChannel, icon: ICON.channel},
    {id: 'pitchfork', label: '安德鲁斯干草叉', category: 'channel', type: AndrewsPitchfork, icon: ICON.pitchfork},
    // 斐波那契 / 江恩
    {id: 'fib', label: '斐波那契回撤', category: 'fib', type: FibonacciRetracement, icon: ICON.fib},
    {id: 'fib_ext', label: '斐波那契扩展', category: 'fib', type: FibonacciExtension, icon: ICON.fib},
    {id: 'fib_time', label: '斐波那契时区', category: 'fib', type: FibTimeZone, icon: ICON.fibTime},
    {id: 'fib_time_ext', label: '斐波那契时间延伸', category: 'fib', type: FibTimeExtension, icon: ICON.fibTime},
    {id: 'fib_channel', label: '斐波那契通道', category: 'fib', type: FibChannel, icon: ICON.channel},
    {id: 'fib_speed', label: '斐波那契速度阻力扇', category: 'fib', type: FibSpeedFan, icon: ICON.fib},
    {id: 'fib_arcs', label: '斐波那契弧', category: 'fib', type: FibArcs, icon: ICON.fib},
    {id: 'fib_circles', label: '斐波那契圈', category: 'fib', type: FibCircles, icon: ICON.fib},
    {id: 'gann', label: '江恩扇形', category: 'gann', type: GannFan, icon: ICON.gann},
    {id: 'gann_square', label: '江恩正方', category: 'gann', type: GannSquare, icon: ICON.gannSquare},
    {id: 'gann_box', label: '江恩箱', category: 'gann', type: GannBox, icon: ICON.gannSquare},
    // 形态 / 仓位
    {id: 'triangle', label: '三角形', category: 'pattern', type: Triangle, icon: ICON.tri},
    {id: 'position', label: '仓位（多 / 空）', category: 'forecast', type: Position, icon: ICON.pos},
    // 测量 / 形状
    {id: 'measure', label: '价格范围', category: 'measure', type: Measure, icon: ICON.measure},
    {id: 'multi_measure', label: '多段测量', category: 'measure', type: MultiMeasure, icon: ICON.measure},
    {id: 'date_range', label: '日期范围', category: 'measure', type: DateRange, icon: ICON.dateRange},
    {id: 'date_price_range', label: '日期和价格范围', category: 'measure', type: DatePriceRange, icon: ICON.measure},
    {id: 'box', label: '矩形', category: 'shape', type: Box, icon: ICON.box},
    {id: 'order_block', label: 'Order Block', category: 'shape', type: OrderBlock, icon: ICON.box},
    {id: 'fair_value_gap', label: 'Fair Value Gap', category: 'shape', type: FairValueGap, icon: ICON.box},
    {id: 'supply_demand', label: '供需区', category: 'shape', type: SupplyDemandZone, icon: ICON.box},
    {id: 'liquidity_sweep', label: '流动性扫单', category: 'shape', type: LiquiditySweep, icon: ICON.box},
    {id: 'arrow', label: '箭头', category: 'shape', type: Arrow, icon: ICON.arrow},
    {id: 'circle', label: '圆', category: 'shape', type: Circle, icon: ICON.circle},
    {id: 'ellipse', label: '椭圆', category: 'shape', type: Ellipse, icon: ICON.ellipse},
    // Talyx 复刻：线 / 通道 / 形状 / 形态 / 测量 / 注解
    {id: 'info_line', label: '信息线', category: 'line', type: InfoLine, icon: ICON.infoLine},
    {id: 'trend_angle', label: '趋势角度', category: 'line', type: TrendAngle, icon: ICON.trendAngle},
    {id: 'trend_ray', label: '射线', category: 'line', type: TrendRay, icon: ICON.trendRay},
    {id: 'path', label: '路径', category: 'line', type: PathDrawing, icon: ICON.polyline},
    {id: 'price_channel', label: '价格通道', category: 'channel', type: PriceChannel, icon: ICON.priceChannel},
    {id: 'regression_trend', label: '回归趋势', category: 'channel', type: RegressionTrend, icon: ICON.regression},
    {id: 'schiff_pitchfork', label: '希夫干草叉', category: 'channel', type: SchiffPitchfork, icon: ICON.schiff},
    {id: 'modified_schiff', label: '修正希夫干草叉', category: 'channel', type: ModifiedSchiffPitchfork, icon: ICON.schiff},
    {id: 'inside_pitchfork', label: '内部干草叉', category: 'channel', type: InsidePitchfork, icon: ICON.schiff},
    {id: 'rotated_rect', label: '旋转矩形', category: 'shape', type: RotatedRectangle, icon: ICON.rotatedRect},
    {id: 'arc', label: '弧线', category: 'shape', type: ExtraArc, icon: ICON.arc},
    {id: 'brush', label: '画笔', category: 'shape', type: BrushDrawing, icon: ICON.brush},
    {id: 'line_brush', label: '直线画笔', category: 'shape', type: LineBrush, icon: ICON.lineBrush},
    {id: 'highlighter', label: '荧光笔', category: 'shape', type: HighlighterDrawing, icon: ICON.highlighter},
    {id: 'polyline', label: '折线', category: 'shape', type: PolylineDrawing, icon: ICON.polyline},
    {id: 'text', label: '文本', category: 'annotation', type: TextDrawing, icon: ICON.text},
    {id: 'note', label: '笔记', category: 'annotation', type: NoteDrawing, icon: ICON.note},
    {id: 'callout', label: '标注', category: 'annotation', type: CalloutDrawing, icon: ICON.callout},
    {id: 'comment', label: '评论', category: 'annotation', type: CommentDrawing, icon: ICON.comment},
    {id: 'price_label', label: '价格标签', category: 'annotation', type: PriceLabelDrawing, icon: ICON.priceLabel},
    {id: 'anchored_text', label: '锚定文本', category: 'annotation', type: AnchoredText, icon: ICON.anchoredText},
    {id: 'arrow_marker', label: '箭头标记', category: 'annotation', type: ArrowMarker, icon: ICON.arrowMarker},
    {id: 'xabcd', label: 'XABCD 形态', category: 'pattern', type: XABCDPattern, icon: ICON.pattern},
    {id: 'abcd', label: 'ABCD 形态', category: 'pattern', type: ABCDPattern, icon: ICON.pattern},
    {id: 'cypher', label: 'Cypher 形态', category: 'pattern', type: CypherPattern, icon: ICON.pattern},
    {id: 'gartley', label: 'Gartley 形态', category: 'pattern', type: GartleyPattern, icon: ICON.pattern},
    {id: 'bat', label: 'Bat 形态', category: 'pattern', type: BatPattern, icon: ICON.pattern},
    {id: 'butterfly', label: 'Butterfly 形态', category: 'pattern', type: ButterflyPattern, icon: ICON.pattern},
    {id: 'crab', label: 'Crab 形态', category: 'pattern', type: CrabPattern, icon: ICON.pattern},
    {id: 'shark', label: 'Shark 形态', category: 'pattern', type: SharkPattern, icon: ICON.pattern},
    {id: 'wolfe', label: 'Wolfe Wave', category: 'pattern', type: WolfeWavePattern, icon: ICON.pattern},
    {id: 'three_drive', label: 'Three-Drive', category: 'pattern', type: ThreeDrivePattern, icon: ICON.pattern},
    {id: 'five_zero', label: '5-0 形态', category: 'pattern', type: FiveZeroPattern, icon: ICON.pattern},
    {id: 'shark_variant', label: 'Shark 变体', category: 'pattern', type: SharkVariantPattern, icon: ICON.pattern},
    {id: 'nen_star', label: 'Nen Star', category: 'pattern', type: NenStarPattern, icon: ICON.pattern},
    {id: 'head_shoulders', label: '头肩形态', category: 'pattern', type: HeadShouldersPattern, icon: ICON.pattern},
    {id: 'elliott_impulse', label: '艾略特推动浪', category: 'pattern', type: ElliottImpulse, icon: ICON.pattern},
    {id: 'elliott_correction', label: '艾略特调整浪', category: 'pattern', type: ElliottCorrection, icon: ICON.pattern},
    {id: 'elliott_triangle', label: '艾略特三角形', category: 'pattern', type: ElliottTriangle, icon: ICON.pattern},
    {id: 'forecast', label: '预测', category: 'forecast', type: Forecast, icon: ICON.forecast},
    {id: 'long_position', label: '多头仓位', category: 'forecast', type: LongPosition, icon: ICON.longPosition},
    {id: 'short_position', label: '空头仓位', category: 'forecast', type: ShortPosition, icon: ICON.shortPosition},
    {id: 'anchored_vwap', label: '锚定 VWAP', category: 'measure', type: AnchoredVwap, icon: ICON.anchoredVwap},
    // 成交量（Talyx volume_profile 同款 ✓）
    {id: 'volume_profile', label: '成交量分布', category: 'volume',
        type: VolumeProfile, icon: ICON.volumeProfile},
];

/** 按 `_type` 恢复（新增工具要同时进这里 ✓） */
/** 删除菜单里显示的画线中文名（按 `_type` ✓） */
export const DRAWING_TYPE_LABELS: Record<string, string> = {
    TrendLine: '趋势线', HorizontalLine: '水平线', RayLine: '射线',
    VerticalLine: '垂直线', Box: '矩形',
    FibonacciRetracement: '斐波那契回撤',
    FibonacciExtension: '斐波那契扩展',
    Measure: '价格范围', ParallelChannel: '平行通道',
    Position: '仓位', AndrewsPitchfork: '安德鲁斯干草叉',
    Triangle: '三角形', GannFan: '江恩扇形',
    ExtendedLine: '延长线', FlatTopBottom: '平顶 / 平底',
    FibTimeZone: '斐波那契时区', FibChannel: '斐波那契通道',
    FibSpeedFan: '斐波那契速度阻力扇', FibArcs: '斐波那契弧',
    FibCircles: '斐波那契圈', GannSquare: '江恩正方',
    GannBox: '江恩箱', CrossLine: '十字线',
    DateRange: '日期范围', DatePriceRange: '日期 + 价格范围',
    Arrow: '箭头', Circle: '圆', Ellipse: '椭圆',
    VolumeProfile: '成交量分布', InfoLine: '信息线', TrendAngle: '趋势角度',
    TrendRay: '射线', PathDrawing: '路径',
    PriceChannel: '价格通道', RegressionTrend: '回归趋势',
    SchiffPitchfork: '希夫干草叉', RotatedRectangle: '旋转矩形',
    Arc: '弧线', Brush: '画笔', LineBrush: '直线画笔',
    Highlighter: '荧光笔', Polyline: '折线',
    TextDrawing: '文本', NoteDrawing: '笔记', CalloutDrawing: '标注',
    CommentDrawing: '评论', PriceLabelDrawing: '价格标签',
    AnchoredText: '锚定文本', ArrowMarker: '箭头标记',
    XABCDPattern: 'XABCD 形态', ABCDPattern: 'ABCD 形态',
    CypherPattern: 'Cypher 形态', GartleyPattern: 'Gartley 形态',
    BatPattern: 'Bat 形态', ButterflyPattern: 'Butterfly 形态',
    CrabPattern: 'Crab 形态', SharkPattern: 'Shark 形态',
    HeadShoulders: '头肩形态',
    ElliottImpulse: '艾略特推动浪', ElliottCorrection: '艾略特调整浪',
    ElliottTriangle: '艾略特三角形', Forecast: '预测',
    LongPosition: '多头仓位', ShortPosition: '空头仓位',
    AnchoredVwap: '锚定 VWAP',
    MultiMeasure: '多段测量', FibTimeExtension: '斐波那契时间延伸',
    ModifiedSchiffPitchfork: '修正希夫干草叉', InsidePitchfork: '内部干草叉',
    WolfeWave: 'Wolfe Wave', ThreeDrive: 'Three-Drive',
    FiveZeroPattern: '5-0 形态', SharkVariantPattern: 'Shark 变体',
    NenStarPattern: 'Nen Star', OrderBlock: 'Order Block',
    FairValueGap: 'Fair Value Gap', SupplyDemandZone: '供需区',
    LiquiditySweep: '流动性扫单',
};

export const DRAWING_BUILDERS: Record<string, (points: any[], options: any) => Drawing> = {
    TrendLine: (p, o) => new TrendLine(p[0], p[1], o),
    Box: (p, o) => new Box(p[0], p[1], o),
    HorizontalLine: (p, o) => new HorizontalLine(p[0], o),
    RayLine: (p, o) => new RayLine(p[0], o),
    VerticalLine: (p, o) => new VerticalLine(p[0], o),
    FibonacciRetracement: (p, o) => new FibonacciRetracement(p[0], p[1], o),
    FibonacciExtension: (p, o) => new FibonacciExtension(p[0], p[1], p[2], o),
    Measure: (p, o) => new Measure(p[0], p[1], o),
    MultiMeasure: (p, o) => new MultiMeasure(p, o),
    FibTimeExtension: (p, o) => new FibTimeExtension(p[0], p[1], o),
    ModifiedSchiffPitchfork: (p, o) =>
        new ModifiedSchiffPitchfork(p[0], p[1], p[2], o),
    InsidePitchfork: (p, o) =>
        new InsidePitchfork(p[0], p[1], p[2], o),
    WolfeWave: (p, o) => new WolfeWavePattern(p, o),
    ThreeDrive: (p, o) => new ThreeDrivePattern(p, o),
    FiveZeroPattern: (p, o) => new FiveZeroPattern(p, o),
    SharkVariantPattern: (p, o) => new SharkVariantPattern(p, o),
    NenStarPattern: (p, o) => new NenStarPattern(p, o),
    OrderBlock: (p, o) => new OrderBlock(p[0], p[1], o),
    FairValueGap: (p, o) => new FairValueGap(p[0], p[1], o),
    SupplyDemandZone: (p, o) => new SupplyDemandZone(p[0], p[1], o),
    LiquiditySweep: (p, o) => new LiquiditySweep(p[0], p[1], o),
    ParallelChannel: (p, o) => new ParallelChannel(
        p[0], p[1], p[2] || {...p[0], price: Number(p[0]?.price || 0) * 1.01 + 0.01}, o),
    Position: (p, o) => new Position(p[0], p[1], o),
    AndrewsPitchfork: (p, o) => new AndrewsPitchfork(p[0], p[1], p[2], o),
    Triangle: (p, o) => new Triangle(p[0], p[1], p[2], o),
    GannFan: (p, o) => new GannFan(p[0], p[1], o),
    ExtendedLine: (p, o) => new ExtendedLine(p[0], p[1], o),
    FlatTopBottom: (p, o) => new FlatTopBottom(p[0], p[1], o),
    FibTimeZone: (p, o) => new FibTimeZone(p[0], p[1], o),
    GannSquare: (p, o) => new GannSquare(p[0], p[1], o),
    GannBox: (p, o) => new GannBox(p[0], p[1], o),
    Arrow: (p, o) => new Arrow(p[0], p[1], o),
    Circle: (p, o) => new Circle(p[0], p[1], o),
    Ellipse: (p, o) => new Ellipse(p[0], p[1], o),
    CrossLine: (p, o) => new CrossLine(p[0], o),
    DateRange: (p, o) => new DateRange(p[0], p[1], o),
    DatePriceRange: (p, o) => new DatePriceRange(p[0], p[1], o),
    FibChannel: (p, o) => new FibChannel(p[0], p[1], p[2], o),
    FibSpeedFan: (p, o) => new FibSpeedFan(p[0], p[1], o),
    FibArcs: (p, o) => new FibArcs(p[0], p[1], o),
    FibCircles: (p, o) => new FibCircles(p[0], p[1], o),
    VolumeProfile: (p, o) => new VolumeProfile(p[0], p[1], o),
    InfoLine: (p, o) => new InfoLine(p[0], p[1], o),
    TrendAngle: (p, o) => new TrendAngle(p[0], p[1], o),
    TrendRay: (p, o) => new TrendRay(p[0], p[1], o),
    PathDrawing: (p, o) => new PathDrawing(p, o),
    PriceChannel: (p, o) => new PriceChannel(p[0], p[1], p[2], o),
    RegressionTrend: (p, o) => new RegressionTrend(p[0], p[1], o),
    SchiffPitchfork: (p, o) => new SchiffPitchfork(p[0], p[1], p[2], o),
    RotatedRectangle: (p, o) => new RotatedRectangle(p[0], p[1], p[2], o),
    Arc: (p, o) => new ExtraArc(p[0], p[1], p[2], o),
    Brush: (p, o) => new BrushDrawing(p, o),
    LineBrush: (p, o) => new LineBrush(p[0], p[1], o),
    Highlighter: (p, o) => new HighlighterDrawing(p, o),
    Polyline: (p, o) => new PolylineDrawing(p, o),
    TextDrawing: (p, o) => new TextDrawing(p[0], o),
    NoteDrawing: (p, o) => new NoteDrawing(p[0], o),
    CalloutDrawing: (p, o) => new CalloutDrawing(p[0], p[1], o),
    CommentDrawing: (p, o) => new CommentDrawing(p[0], o),
    PriceLabelDrawing: (p, o) => new PriceLabelDrawing(p[0], o),
    AnchoredText: (p, o) => new AnchoredText(p[0], p[1], o),
    ArrowMarker: (p, o) => new ArrowMarker(p[0], o),
    XABCDPattern: (p, o) => new XABCDPattern(p, o),
    ABCDPattern: (p, o) => new ABCDPattern(p, o),
    CypherPattern: (p, o) => new CypherPattern(p, o),
    GartleyPattern: (p, o) => new GartleyPattern(p, o),
    BatPattern: (p, o) => new BatPattern(p, o),
    ButterflyPattern: (p, o) => new ButterflyPattern(p, o),
    CrabPattern: (p, o) => new CrabPattern(p, o),
    SharkPattern: (p, o) => new SharkPattern(p, o),
    HeadShoulders: (p, o) => new HeadShouldersPattern(p, o),
    ElliottImpulse: (p, o) => new ElliottImpulse(p, o),
    ElliottCorrection: (p, o) => new ElliottCorrection(p, o),
    ElliottTriangle: (p, o) => new ElliottTriangle(p, o),
    Forecast: (p, o) => new Forecast(p[0], p[1], p[2], o),
    LongPosition: (p, o) => new LongPosition(p[0], p[1], p[2], o),
    ShortPosition: (p, o) => new ShortPosition(p[0], p[1], p[2], o),
    AnchoredVwap: (p, o) => new AnchoredVwap(p[0], o),
};
