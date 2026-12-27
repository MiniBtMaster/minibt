/**
 * 画线每工具设置面板：字段 schema + 值解析（纯函数，方便测试 ✓）
 *
 * Talyx 的每工具 settings 在 desk 里用通用 popup 编辑：只声明字段和类型，
 * ToolBox 负责渲染与落盘到 drawing._options。
 */
import {
    LINE_STYLE_OPTIONS, parseLevelStyles, parseLineStyle,
    serializeLevelStyles,
} from './level-utils';
import { parseVisibility, serializeVisibility } from './visibility';

export interface ToolSettingField {
    key: string;
    label: string;
    type: 'text' | 'textarea' | 'number' | 'color' | 'checkbox' | 'select'
        | 'numberList' | 'levelStyles' | 'visibility';
    value: string | number | boolean;
    options?: Array<{ value: string; label: string }>;
    min?: number;
    max?: number;
    step?: number;
    placeholder?: string;
}

const TEXT_TYPES = new Set([
    'AnchoredText', 'ArrowMarker', 'TextDrawing', 'NoteDrawing',
    'CalloutDrawing', 'CommentDrawing', 'PriceLabelDrawing',
]);

export function isEditableTextType(type: string): boolean {
    return TEXT_TYPES.has(String(type || ''));
}

function textFields(options: Record<string, any>): ToolSettingField[] {
    return [
        { key: 'text', label: '文字内容（支持换行）', type: 'textarea',
            value: String(options.text ?? ''),
            placeholder: '支持多行 + 动态变量 {price} {symbol} {changePct} {indicator:MA} + {c:#f00}颜色' },
        { key: 'textColor', label: '文字颜色', type: 'color',
            value: String(options.textColor || '#f0f2f5') },
        { key: 'backgroundColor', label: '背景颜色', type: 'color',
            value: String(options.backgroundColor || '#14181f') },
        { key: 'fontSize', label: '字号', type: 'number',
            value: Number(options.fontSize) || 12, min: 8, max: 40, step: 1 },
        { key: 'fontWeight', label: '字重', type: 'select',
            value: String(options.fontWeight ?? 'normal') === '600'
                || String(options.fontWeight ?? '') === 'bold' ? '600' : 'normal',
            options: [{ value: 'normal', label: '常规' },
                { value: '600', label: '粗体' }] },
        { key: 'fontStyle', label: '斜体', type: 'select',
            value: String(options.fontStyle || 'normal') === 'italic'
                ? 'italic' : 'normal',
            options: [{ value: 'normal', label: '正常' },
                { value: 'italic', label: '斜体' }] },
        { key: 'textAlign', label: '文本对齐', type: 'select',
            value: String(options.textAlign || 'left'),
            options: [{ value: 'left', label: '左对齐' },
                { value: 'center', label: '居中' },
                { value: 'right', label: '右对齐' }] },
        { key: 'maxWidth', label: '最大宽度（px，0=不换行）', type: 'number',
            value: Number(options.maxWidth ?? 0) || 0,
            min: 0, max: 1200, step: 10 },
        { key: 'borderRadius', label: '圆角（px）', type: 'number',
            value: Number(options.borderRadius ?? 0) || 0,
            min: 0, max: 40, step: 1 },
        { key: 'shadow', label: '文字阴影', type: 'checkbox',
            value: options.shadow === true },
        { key: 'avoidOverlaps', label: '标签避让重叠', type: 'checkbox',
            value: options.avoidOverlaps === true },
        { key: 'autoRotate', label: '沿线段自动旋转', type: 'checkbox',
            value: options.autoRotate === true },
    ];
}


function readoutFields(o: Record<string, any>): ToolSettingField[] {
    return [
        { key: 'showPriceRange', label: '显示价格差', type: 'checkbox',
            value: o.showPriceRange === true },
        { key: 'showPercentChange', label: '显示百分比', type: 'checkbox',
            value: o.showPercentChange === true },
        { key: 'showBarsRange', label: '显示 K 线根数', type: 'checkbox',
            value: o.showBarsRange === true },
        { key: 'showDateTimeRange', label: '显示时间范围', type: 'checkbox',
            value: o.showDateTimeRange === true },
        { key: 'showAngle', label: '显示角度', type: 'checkbox',
            value: o.showAngle === true },
        { key: 'showDistance', label: '显示周期距离', type: 'checkbox',
            value: o.showDistance === true },
        { key: 'startEnd', label: '起点样式', type: 'select',
            value: String(o.startEnd || 'normal'),
            options: [{ value: 'normal', label: '普通' },
                { value: 'arrow', label: '箭头' }] },
        { key: 'endEnd', label: '终点样式', type: 'select',
            value: String(o.endEnd || 'normal'),
            options: [{ value: 'normal', label: '普通' },
                { value: 'arrow', label: '箭头' }] },
        { key: 'showMiddlePoint', label: '显示中间点', type: 'checkbox',
            value: o.showMiddlePoint === true },
        { key: 'showPriceLabels', label: '显示端点价格标签', type: 'checkbox',
            value: o.showPriceLabels === true },
        { key: 'statsPosition', label: '读数位置', type: 'select',
            value: String(o.statsPosition || 'right'),
            options: [{ value: 'left', label: '左' },
                { value: 'center', label: '中' },
                { value: 'right', label: '右' }] },
        { key: 'showAlwaysStats', label: '始终显示读数（关=仅悬停）',
            type: 'checkbox', value: o.showAlwaysStats !== false },
    ];
}

function baseToolSettingFields(
    type: string,
    options: Record<string, any> = {},
): ToolSettingField[] {
    const kind = String(type || '');
    const o = options || {};
    if (isEditableTextType(kind)) return textFields(o);
    switch (kind) {
        case 'FibonacciRetracement':
        case 'FibonacciExtension': {
            const levels = Array.isArray(o.levels) && o.levels.length
                ? o.levels : [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
            return [
                { key: 'levels', label: '级别（逗号分隔）', type: 'numberList',
                    value: levels.join(', ') },
                { key: 'levelStyles',
                    label: '每级样式 ratio=颜色|线型|线宽|文字|on/off',
                    type: 'levelStyles',
                    value: serializeLevelStyles(o.levelStyles),
                    placeholder: '0.618=#ff0000|dashed|2|黄金位|on' },
                { key: 'reverse', label: '反向', type: 'checkbox',
                    value: o.reverse === true },
                { key: 'extendLeft', label: '向左延伸', type: 'checkbox',
                    value: o.extendLeft === true },
                { key: 'extendRight', label: '向右延伸', type: 'checkbox',
                    value: o.extendRight === true },
                { key: 'logLevels', label: '对数级别', type: 'checkbox',
                    value: o.logLevels === true },
                { key: 'showBackground', label: '显示背景', type: 'checkbox',
                    value: o.showBackground !== false },
                { key: 'fillBackground', label: '填充背景', type: 'checkbox',
                    value: o.fillBackground === true
                        || (kind === 'FibonacciRetracement'
                            && o.fillBackground !== false) },
                { key: 'showLevels', label: '显示级别数字', type: 'checkbox',
                    value: o.showLevels !== false },
                { key: 'showLabels', label: '显示级别标签', type: 'checkbox',
                    value: o.showLabels !== false },
                { key: 'showPrices', label: '显示价格', type: 'checkbox',
                    value: o.showPrices !== false },
                { key: 'showTrendLine', label: '显示趋势线', type: 'checkbox',
                    value: o.showTrendLine !== false },
                { key: 'labelFormat', label: '标签格式', type: 'select',
                    value: String(o.labelFormat || 'percent'),
                    options: [{ value: 'percent', label: '百分比' },
                        { value: 'ratio', label: '比例' }] },
                { key: 'labelPosition', label: '标签位置', type: 'select',
                    value: String(o.labelPosition || 'left'),
                    options: [{ value: 'left', label: '左' },
                        { value: 'center', label: '中' },
                        { value: 'right', label: '右' }] },
                { key: 'labelAlignment', label: '标签对齐', type: 'select',
                    value: String(o.labelAlignment || 'top'),
                    options: [{ value: 'top', label: '线上方' },
                        { value: 'bottom', label: '线下方' }] },
                { key: 'textColor', label: '标签颜色', type: 'color',
                    value: String(o.textColor || '#9598a1') },
                { key: 'backgroundColor', label: '背景颜色', type: 'color',
                    value: String(o.backgroundColor || '#2962ff') },
                { key: 'fontSize', label: '字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 32, step: 1 },
                { key: 'trendLineColor', label: '趋势线颜色', type: 'color',
                    value: String(o.trendLineColor || o.lineColor || '#1e80f0') },
                { key: 'trendLineWidth', label: '趋势线线宽', type: 'number',
                    value: Number(o.trendLineWidth ?? o.width ?? 2),
                    min: 0.5, max: 8, step: 0.5 },
                { key: 'trendLineStyle', label: '趋势线线型', type: 'select',
                    value: String(o.trendLineStyle ?? 0),
                    options: LINE_STYLE_OPTIONS },
            ];
        }
        case 'FibChannel': {
            const levels = Array.isArray(o.levels) && o.levels.length
                ? o.levels : [0, 0.236, 0.382, 0.5, 0.618, 0.786, 1];
            return [
                { key: 'levels', label: '级别（逗号分隔）', type: 'numberList',
                    value: levels.join(', ') },
                { key: 'levelStyles',
                    label: '每级样式 ratio=颜色|线型|线宽|文字|on/off',
                    type: 'levelStyles',
                    value: serializeLevelStyles(o.levelStyles),
                    placeholder: '0.618=#ff0000|dashed|2|黄金位|on' },
                { key: 'reverse', label: '反向', type: 'checkbox',
                    value: o.reverse === true },
                { key: 'extendLeft', label: '向左延伸', type: 'checkbox',
                    value: o.extendLeft === true },
                { key: 'extendRight', label: '向右延伸', type: 'checkbox',
                    value: o.extendRight === true },
                { key: 'showLevels', label: '显示级别数字', type: 'checkbox',
                    value: o.showLevels !== false },
                { key: 'showLabels', label: '显示级别标签', type: 'checkbox',
                    value: o.showLabels !== false },
                { key: 'labelFormat', label: '标签格式', type: 'select',
                    value: String(o.labelFormat || 'percent'),
                    options: [{ value: 'percent', label: '百分比' },
                        { value: 'ratio', label: '比例' }] },
                { key: 'labelPosition', label: '标签位置', type: 'select',
                    value: String(o.labelPosition || 'left'),
                    options: [{ value: 'left', label: '左' },
                        { value: 'center', label: '中' },
                        { value: 'right', label: '右' }] },
                { key: 'labelAlignment', label: '标签对齐', type: 'select',
                    value: String(o.labelAlignment || 'top'),
                    options: [{ value: 'top', label: '线上方' },
                        { value: 'bottom', label: '线下方' }] },
                { key: 'textColor', label: '标签颜色', type: 'color',
                    value: String(o.textColor || '#9598a1') },
                { key: 'fontSize', label: '字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 32, step: 1 },
                { key: 'trendLineColor', label: '基准线颜色', type: 'color',
                    value: String(o.trendLineColor || o.lineColor || '#1e80f0') },
                { key: 'trendLineWidth', label: '基准线宽', type: 'number',
                    value: Number(o.trendLineWidth ?? o.width ?? 2),
                    min: 0.5, max: 8, step: 0.5 },
                { key: 'trendLineStyle', label: '基准线型', type: 'select',
                    value: String(o.trendLineStyle ?? 0),
                    options: LINE_STYLE_OPTIONS },
            ];
        }
        case 'GannFan': {
            const ratios = Array.isArray(o.ratios) && o.ratios.length
                ? o.ratios : [0.125, 0.25, 0.333, 0.5, 1, 2, 3, 4, 8];
            return [
                { key: 'ratios', label: '斜率比例（逗号分隔）',
                    type: 'numberList', value: ratios.join(', ') },
                { key: 'levelStyles',
                    label: '每级样式 ratio=颜色|线型|线宽|文字|on/off',
                    type: 'levelStyles',
                    value: serializeLevelStyles(o.levelStyles),
                    placeholder: '1=#ff9800|solid|2|1x1|on' },
                { key: 'extension', label: '延伸倍数', type: 'number',
                    value: Number(o.extension) || 3, min: 0.5, max: 12,
                    step: 0.5 },
                { key: 'reverse', label: '反向', type: 'checkbox',
                    value: o.reverse === true },
                { key: 'extendLeft', label: '向左延伸', type: 'checkbox',
                    value: o.extendLeft === true },
                { key: 'showLabels', label: '显示标签', type: 'checkbox',
                    value: o.showLabels === true },
                { key: 'showLevels', label: '显示级别文字', type: 'checkbox',
                    value: o.showLevels !== false },
                { key: 'labelPosition', label: '标签位置', type: 'select',
                    value: String(o.labelPosition || 'right'),
                    options: [{ value: 'left', label: '左' },
                        { value: 'center', label: '中' },
                        { value: 'right', label: '右' }] },
                { key: 'labelAlignment', label: '标签对齐', type: 'select',
                    value: String(o.labelAlignment || 'top'),
                    options: [{ value: 'top', label: '线上方' },
                        { value: 'bottom', label: '线下方' }] },
                { key: 'highlightColor', label: '1x1 高亮颜色', type: 'color',
                    value: String(o.highlightColor || '#ff9800') },
                { key: 'textColor', label: '标签颜色', type: 'color',
                    value: String(o.textColor || '#9598a1') },
                { key: 'fontSize', label: '字号', type: 'number',
                    value: Number(o.fontSize) || 10, min: 8, max: 32, step: 1 },
            ];
        }
        case 'RegressionTrend': {
            return [
                { key: 'source', label: '数据源', type: 'select',
                    value: String(o.source || 'close'),
                    options: [
                        { value: 'close', label: '收盘价 Close' },
                        { value: 'open', label: '开盘价 Open' },
                        { value: 'high', label: '最高价 High' },
                        { value: 'low', label: '最低价 Low' },
                        { value: 'hl2', label: 'HL2' },
                        { value: 'hlc3', label: 'HLC3' },
                        { value: 'ohlc4', label: 'OHLC4' },
                    ] },
                { key: 'upperDeviation', label: '上轨标准差',
                    type: 'number', value: Number(o.upperDeviation ?? 2),
                    min: 0, max: 10, step: 0.1 },
                { key: 'lowerDeviation', label: '下轨标准差',
                    type: 'number', value: Number(o.lowerDeviation ?? 2),
                    min: 0, max: 10, step: 0.1 },
                { key: 'upperEnabled', label: '显示上轨', type: 'checkbox',
                    value: o.upperEnabled !== false },
                { key: 'lowerEnabled', label: '显示下轨', type: 'checkbox',
                    value: o.lowerEnabled !== false },
                { key: 'showPearson', label: '显示 R 值', type: 'checkbox',
                    value: o.showPearson !== false },
                { key: 'showStats', label: '显示 R² / σ / 斜率',
                    type: 'checkbox', value: o.showStats !== false },
                { key: 'extendRight', label: '向右投影到可视未来',
                    type: 'checkbox', value: o.extendRight === true },
            ];
        }
        case 'AnchoredVwap': {
            return [
                { key: 'showBands', label: '显示 ±σ 标准差带',
                    type: 'checkbox', value: o.showBands === true },
                { key: 'bandMultiplier', label: '标准差倍数',
                    type: 'number', value: Number(o.bandMultiplier ?? 2),
                    min: 0.5, max: 5, step: 0.1 },
                { key: 'bandColor', label: '标准差带颜色', type: 'color',
                    value: String(o.bandColor || '#1e80f0') },
                { key: 'textColor', label: '文字颜色', type: 'color',
                    value: String(o.textColor || '#f0f2f5') },
                { key: 'backgroundColor', label: '背景颜色', type: 'color',
                    value: String(o.backgroundColor || '#14181f') },
                { key: 'fontSize', label: '字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 40, step: 1 },
            ];
        }
        case 'VolumeProfile': {
            return [
                { key: 'bins', label: '价格分档数量', type: 'number',
                    value: Number(o.bins) || 24, min: 4, max: 200, step: 1 },
                { key: 'valueAreaPercent', label: '价值区比例（%）',
                    type: 'number', value: Number(o.valueAreaPercent) || 70,
                    min: 5, max: 100, step: 1 },
                { key: 'opacity', label: '直方图透明度', type: 'number',
                    value: Number(o.opacity ?? 1), min: 0.1, max: 1,
                    step: 0.05 },
                { key: 'showLabels', label: '显示 POC / VAH / VAL 标签',
                    type: 'checkbox', value: o.showLabels !== false },
                { key: 'useIntrabar', label: '优先使用逐笔 / intrabar 真实分布',
                    type: 'checkbox', value: o.useIntrabar !== false },
                { key: 'useBarsFallback',
                    label: '无逐笔时用低周期 K 线兜底（近似）',
                    type: 'checkbox', value: o.useBarsFallback !== false },
                { key: 'intrabarCsv',
                    label: '逐笔 CSV（time,price,volume,direction；可空）',
                    type: 'textarea',
                    value: String(o.intrabarCsv || '') },
                { key: 'tickDays',
                    label: '历史逐笔回看天数（1–30）', type: 'number',
                    value: Number(o.tickDays ?? 5), min: 1, max: 30, step: 1 },
                { key: 'profileMode', label: '统计范围模式', type: 'select',
                    value: String(o.profileMode || 'range'),
                    options: [{ value: 'range', label: '选框区间' },
                        { value: 'session', label: 'Session 当日' },
                        { value: 'visible', label: 'Visible 可见范围' },
                        { value: 'composite', label: 'Composite 合并' }] },
                { key: 'sessionCount', label: 'Composite 合并时段数',
                    type: 'number', value: Number(o.sessionCount ?? 1),
                    min: 1, max: 50, step: 1 },
                { key: 'showDeveloping', label: '显示 Developing POC/VAH/VAL',
                    type: 'checkbox', value: o.showDeveloping === true },
                { key: 'showNakedPoc', label: '显示 Naked POC 延续线',
                    type: 'checkbox', value: o.showNakedPoc === true },
                { key: 'showDelta', label: '显示 Delta 总量', type: 'checkbox',
                    value: o.showDelta === true },
                { key: 'showPreviousSessions', label: '对比前序 Session 数（0=关）',
                    type: 'number',
                    value: Number(o.showPreviousSessions ?? 0),
                    min: 0, max: 10, step: 1 },
                { key: 'highlightValueArea', label: '高亮价值区',
                    type: 'checkbox', value: o.highlightValueArea !== false },
                { key: 'sessionTimezoneOffsetHours',
                    label: 'Session 时区偏移（小时）', type: 'number',
                    value: Number(o.sessionTimezoneOffsetHours ?? 0),
                    min: -14, max: 14, step: 0.5 },
                { key: 'layoutMode', label: '多分布布局', type: 'select',
                    value: String(o.layoutMode || 'overlay'),
                    options: [{ value: 'overlay', label: '叠加' },
                        { value: 'side-by-side', label: '并排分栏' }] },
                { key: 'compareRanges',
                    label: '自定义比较区间（from-to;from-to）',
                    type: 'text', value: typeof o.compareRanges === 'string'
                        ? o.compareRanges : '' },
                { key: 'upVolumeColor', label: '上涨成交量颜色', type: 'color',
                    value: String(o.upVolumeColor || '#26a69a') },
                { key: 'downVolumeColor', label: '下跌成交量颜色',
                    type: 'color',
                    value: String(o.downVolumeColor || '#ef5350') },
                { key: 'pocColor', label: 'POC 颜色', type: 'color',
                    value: String(o.pocColor || '#f5a623') },
                { key: 'valueAreaColor', label: '价值区边线颜色',
                    type: 'color',
                    value: String(o.valueAreaColor || '#b4becd') },
                { key: 'textColor', label: '文字颜色', type: 'color',
                    value: String(o.textColor || '#f0f2f5') },
                { key: 'backgroundColor', label: '背景颜色', type: 'color',
                    value: String(o.backgroundColor || '#14181f') },
                { key: 'fontSize', label: '字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 40, step: 1 },
            ];
        }
        case 'LongPosition':
        case 'ShortPosition': {
            return [
                { key: 'accountSize', label: '账户规模', type: 'number',
                    value: Number(o.accountSize) || 10000, min: 0,
                    step: 100 },
                { key: 'lotSize', label: '每手数量 / 合约手数',
                    type: 'number', value: Number(o.lotSize) || 1,
                    min: 0.01, step: 1 },
                { key: 'pointValue', label: '合约乘数（每点价值）',
                    type: 'number', value: Number(o.pointValue) || 1,
                    min: 0.0001, step: 1 },
                { key: 'marginRate', label: '保证金率（0=不显示）',
                    type: 'number', value: Number(o.marginRate ?? 0),
                    min: 0, max: 1, step: 0.01 },
                { key: 'riskMode', label: '风险模式', type: 'select',
                    value: String(o.riskMode || 'percent'),
                    options: [{ value: 'percent', label: '账户百分比' },
                        { value: 'amount', label: '固定金额' }] },
                { key: 'riskPercent', label: '风险比例（%）', type: 'number',
                    value: Number(o.riskPercent ?? 1), min: 0, max: 100,
                    step: 0.1 },
                { key: 'riskAmount', label: '固定风险金额', type: 'number',
                    value: Number(o.riskAmount ?? 100), min: 0, step: 10 },
                { key: 'leverage', label: '杠杆上限', type: 'number',
                    value: Number(o.leverage ?? 1), min: 0.1, step: 0.5 },
                { key: 'qtyPrecision', label: '手数小数位', type: 'number',
                    value: Number(o.qtyPrecision ?? 2), min: 0, max: 8,
                    step: 1 },
                { key: 'showStatistics', label: '显示仓位统计',
                    type: 'checkbox', value: o.showStatistics !== false },
                { key: 'showAlwaysStats', label: '始终显示统计（关=仅悬停）',
                    type: 'checkbox', value: o.showAlwaysStats !== false },
                { key: 'showBorder', label: '显示边框', type: 'checkbox',
                    value: o.showBorder !== false },
                { key: 'showCost', label: '显示名义价值', type: 'checkbox',
                    value: o.showCost !== false },
                { key: 'showPriceLabels', label: '显示入场/目标/止损价',
                    type: 'checkbox', value: o.showPriceLabels === true },
                { key: 'compact', label: '紧凑标签（只显示盈亏比）',
                    type: 'checkbox', value: o.compact === true },
                { key: 'textPosition', label: '文字位置', type: 'select',
                    value: String(o.textPosition || 'right'),
                    options: [{ value: 'left', label: '左侧' },
                        { value: 'center', label: '中间' },
                        { value: 'right', label: '右侧' }] },
                { key: 'targetColor', label: '目标/盈利颜色', type: 'color',
                    value: String(o.targetColor || '#26a69a') },
                { key: 'stopColor', label: '止损/亏损颜色', type: 'color',
                    value: String(o.stopColor || '#ef5350') },
                { key: 'profitFillColor', label: '盈利填充', type: 'color',
                    value: String(o.profitFillColor || '#26a69a') },
                { key: 'lossFillColor', label: '亏损填充', type: 'color',
                    value: String(o.lossFillColor || '#ef5350') },
                { key: 'profitLineColor', label: '盈利目标线', type: 'color',
                    value: String(o.profitLineColor || '#26a69a') },
                { key: 'lossLineColor', label: '止损线', type: 'color',
                    value: String(o.lossLineColor || '#ef5350') },
                { key: 'feeRate', label: '手续费率（单边，0.0005=5bp）',
                    type: 'number', value: Number(o.feeRate ?? 0),
                    min: 0, max: 0.1, step: 0.0001 },
                { key: 'slippageTicks', label: '滑点（tick 数）',
                    type: 'number', value: Number(o.slippageTicks ?? 0),
                    min: 0, max: 100, step: 1 },
                { key: 'tickSize', label: '最小变动价位 tickSize',
                    type: 'number', value: Number(o.tickSize ?? 0),
                    min: 0, step: 0.0001 },
                { key: 'maintenanceMarginRate',
                    label: '维持保证金率（强平计算）', type: 'number',
                    value: Number(o.maintenanceMarginRate ?? 0),
                    min: 0, max: 0.5, step: 0.005 },
                { key: 'targets', label: '分批止盈目标（价格:比例，逗号分隔）',
                    type: 'text', value: String(o.targets ?? '') },
                { key: 'showTradePlan', label: '显示交易计划（费用/强平/分批）',
                    type: 'checkbox', value: o.showTradePlan !== false },
                { key: 'showLiquidation', label: '显示强平价',
                    type: 'checkbox', value: o.showLiquidation !== false },
                { key: 'showCosts', label: '显示交易成本',
                    type: 'checkbox', value: o.showCosts !== false },
            ];
        }
        case 'Box':
        case 'ParallelChannel':
        case 'PriceChannel':
        case 'RotatedRectangle':
        case 'OrderBlock':
        case 'FairValueGap':
        case 'SupplyDemandZone':
        case 'LiquiditySweep': {
            return [
                { key: 'text', label: '文字（支持换行，空=不显示）',
                    type: 'textarea', value: String(o.text ?? '') },
                { key: 'textPosition', label: '文字水平位置', type: 'select',
                    value: String(o.textPosition || 'center'),
                    options: [{ value: 'left', label: '左' },
                        { value: 'center', label: '中' },
                        { value: 'right', label: '右' }] },
                { key: 'textVerticalAlignment', label: '文字垂直对齐',
                    type: 'select',
                    value: String(o.textVerticalAlignment || 'middle'),
                    options: [{ value: 'top', label: '上' },
                        { value: 'middle', label: '中' },
                        { value: 'bottom', label: '下' }] },
                { key: 'textColor', label: '文字颜色', type: 'color',
                    value: String(o.textColor || '#f0f2f5') },
                { key: 'backgroundColor', label: '文字背景色（可空）',
                    type: 'color',
                    value: String(o.backgroundColor || '#14181f') },
                { key: 'fontSize', label: '字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 40,
                    step: 1 },
                { key: 'showMiddleLine', label: '显示中轴线',
                    type: 'checkbox', value: o.showMiddleLine === true },
                { key: 'middleLineColor', label: '中轴线颜色', type: 'color',
                    value: String(o.middleLineColor || o.lineColor
                        || '#1E80F0') },
                { key: 'middleLineWidth', label: '中轴线线宽', type: 'number',
                    value: Number(o.middleLineWidth ?? o.width ?? 1),
                    min: 0.5, max: 12, step: 1 },
                { key: 'middleLineStyle', label: '中轴线线型', type: 'select',
                    value: String(o.middleLineStyle ?? o.lineStyle ?? 0),
                    options: [{ value: '0', label: '实线' },
                        { value: '1', label: '点线' },
                        { value: '2', label: '虚线' },
                        { value: '3', label: '长虚线' },
                        { value: '4', label: '稀疏点线' }] },
            ];
        }
        case 'XABCDPattern':
        case 'ABCDPattern':
        case 'CypherPattern':
        case 'GartleyPattern':
        case 'BatPattern':
        case 'ButterflyPattern':
        case 'CrabPattern':
        case 'SharkPattern':
        case 'WolfeWave':
        case 'ThreeDrive':
        case 'FiveZeroPattern':
        case 'SharkVariantPattern':
        case 'NenStarPattern':
        case 'HeadShoulders':
        case 'ElliottImpulse':
        case 'ElliottCorrection':
        case 'ElliottTriangle':
            return [
                { key: 'showPatternMetrics', label: '显示形态比例读数',
                    type: 'checkbox',
                    value: o.showPatternMetrics !== false },
                { key: 'showPrz', label: '显示 PRZ 区域', type: 'checkbox',
                    value: o.showPrz !== false },
                { key: 'showTargets', label: '显示目标 / 止损位',
                    type: 'checkbox', value: o.showTargets !== false },
                { key: 'textColor', label: '读数文字颜色', type: 'color',
                    value: String(o.textColor || '#f0f2f5') },
                { key: 'backgroundColor', label: '读数背景颜色', type: 'color',
                    value: String(o.backgroundColor || '#14181f') },
                { key: 'fontSize', label: '读数字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 32,
                    step: 1 },
            ];
        case 'MultiMeasure':
        case 'Measure': {
            return [
                ...readoutFields(o),
                { key: 'showPoints', label: '显示点数', type: 'checkbox',
                    value: o.showPoints === true },
                { key: 'showTicks', label: '显示 ticks', type: 'checkbox',
                    value: o.showTicks === true },
                { key: 'tickSize', label: '最小变动价位 tickSize',
                    type: 'number', value: Number(o.tickSize ?? 0) || 0,
                    min: 0, step: 0.0001 },
                { key: 'showFees', label: '显示手续费', type: 'checkbox',
                    value: o.showFees === true },
                { key: 'pointValue', label: '合约乘数 pointValue',
                    type: 'number', value: Number(o.pointValue ?? 1) || 1,
                    min: 0, step: 0.1 },
                { key: 'lots', label: '手数', type: 'number',
                    value: Number(o.lots ?? 1) || 1, min: 0, step: 1 },
                { key: 'feeRate', label: '手续费率', type: 'number',
                    value: Number(o.feeRate ?? 0) || 0, min: 0,
                    step: 0.0001 },
                { key: 'showLeverage', label: '显示杠杆收益', type: 'checkbox',
                    value: o.showLeverage === true },
                { key: 'leverage', label: '杠杆倍数', type: 'number',
                    value: Number(o.leverage ?? 1) || 1, min: 0, step: 0.5 },
                { key: 'textColor', label: '读数文字颜色', type: 'color',
                    value: String(o.textColor || '#f0f2f5') },
                { key: 'backgroundColor', label: '读数背景颜色', type: 'color',
                    value: String(o.backgroundColor || '#14181f') },
                { key: 'fontSize', label: '读数字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 32,
                    step: 1 },
            ];
        }
        case 'TrendLine':
        case 'InfoLine':
        case 'DateRange':
        case 'DatePriceRange':
        case 'Forecast': {
            return [
                ...readoutFields(o),
                { key: 'textColor', label: '读数文字颜色', type: 'color',
                    value: String(o.textColor || '#f0f2f5') },
                { key: 'backgroundColor', label: '读数背景颜色', type: 'color',
                    value: String(o.backgroundColor || '#14181f') },
                { key: 'fontSize', label: '读数字号', type: 'number',
                    value: Number(o.fontSize) || 11, min: 8, max: 32,
                    step: 1 },
            ];
        }
        default:
            return [];
    }
}

export function toolSettingFields(
    type: string,
    options: Record<string, any> = {},
): ToolSettingField[] {
    const o = options || {};
    return [
        ...baseToolSettingFields(type, o),
        {
            key: 'visibility',
            label: '周期可见性（如 minutes:5-30; days:off）',
            type: 'visibility',
            value: serializeVisibility(o.visibility),
            placeholder: 'minutes:5-30; hours:on; days:off',
        },
    ];
}

export function toolSettingPatch(
    type: string,
    values: Record<string, unknown>,
): Record<string, any> {
    const out: Record<string, any> = {};
    const fields = toolSettingFields(type, {});
    for (const field of fields) {
        if (!Object.prototype.hasOwnProperty.call(values, field.key)) continue;
        const raw = values[field.key];
        if (field.type === 'checkbox') {
            out[field.key] = raw === true || raw === 'true';
        } else if (field.type === 'number') {
            const value = Number(raw);
            if (Number.isFinite(value)) {
                out[field.key] = field.min !== undefined || field.max !== undefined
                    ? Math.max(field.min ?? -Infinity,
                        Math.min(field.max ?? Infinity, value))
                    : value;
            }
        } else if (field.type === 'numberList') {
            const list = String(raw ?? '')
                .split(/[\s,，;；]+/)
                .map((part) => Number(part))
                .filter((value) => Number.isFinite(value));
            if (list.length) out[field.key] = list;
        } else if (field.type === 'levelStyles') {
            out[field.key] = parseLevelStyles(raw);
        } else if (field.type === 'visibility') {
            out[field.key] = parseVisibility(raw);
        } else if (field.key === 'trendLineStyle') {
            const parsed = parseLineStyle(raw);
            out[field.key] = parsed === undefined ? 0 : parsed;
        } else {
            out[field.key] = String(raw ?? '');
        }
    }
    return out;
}
