/**
 * 指标 / 策略选择器（IndicatorPicker）与指标目录数据英文字典（Phase 6）✓
 *
 * 覆盖：
 * - 选择器面板 UI（筛选 / 计数 / 空态 / 分组展开收起 / 收藏按钮等）；
 * - 后端指标目录的库显示名（天勤TA / 天勤函数 / Alpha库）、picker 分组名；
 * - 交易系统分类（CATEGORIES）与 31 个策略标题；
 * - 指标附属线条标签（色带 / 参考线）。
 *
 * 中文界面（zh）原样返回中文；英文界面（en）按精确词条 → 模板规则翻译。
 */
import { getAppLanguage } from '../app-language';
import type { UiEnDict } from '../ui-i18n-client';

export const PICKER_EN: UiEnDict = {
    // ---- 选择器面板 UI ----
    '指标、衡量标准和策略': 'Indicators, Metrics & Strategies',
    '指标和策略': 'Indicators & Strategies',
    '关闭': 'Close',
    '搜索': 'Search',
    '按名称 / 代码搜索指标': 'Search indicators by name / code',
    '显示：': 'Show:',
    '全部': 'All',
    '主图叠加': 'Main chart overlay',
    '副图': 'Sub chart',
    '{v1}：本分区 {v2} 个指标': '{v1}: {v2} indicators in this section',
    '共 {v1} 个': '{v1} total',
    '{v1} / {v2} 个': '{v1} / {v2}',
    '（已按「{v1}」筛选，隐藏 {v2} 个 — 看不到想要的指标就点「全部 {v3}」）':
        '(Filtered by "{v1}", {v2} hidden — click "All {v3}" if you cannot find an indicator)',
    '显示全部': 'Show all',
    '（加载失败：{v1}）': '(Load failed: {v1})',
    '（还没有收藏指标：点条目左侧的 ☆ 收藏）':
        '(No favorite indicators yet: click ☆ on the left of an item to favorite)',
    '（这个分组里没有主图叠加的指标 —— 点上面的「显示全部」）':
        '(No main-chart overlay indicators in this group — click "Show all" above)',
    '（这个分组里没有副图指标 —— 点上面的「显示全部」）':
        '(No sub-chart indicators in this group — click "Show all" above)',
    '（没有匹配的指标）': '(No matching indicators)',
    '取消收藏': 'Unfavorite',
    '收藏': 'Favorites',
    '收藏（工具栏下拉可用）': 'Favorite (available in the toolbar dropdown)',
    '展开「{v1}」': 'Expand "{v1}"',
    '收起「{v1}」': 'Collapse "{v1}"',
    '重新加载': 'Reload',
    '共 {v1} 个指标': '{v1} indicators',

    // ---- 后端 picker 分组 / 库名 / 来源 ----
    '个人': 'Personal',
    '内置指标': 'Built-in Indicators',
    '我的脚本': 'My Scripts',
    '我的策略': 'My Strategies',
    '全部指标': 'All Indicators',
    '交易系统': 'Trading Systems',
    '天勤TA': 'TianQin TA',
    '天勤函数': 'TianQin Func',
    'Alpha库': 'Alpha Library',
    '色带': 'Band',
    '参考线': 'Reference Line',
    '{v1} 色带': '{v1} Band',
    '{v1} 参考线': '{v1} Reference Line',

    // ---- 交易系统分类（minibt/tradingsymtem/tradingsystem.py CATEGORIES）----
    '重叠指标': 'Overlap',
    '动量指标': 'Momentum',
    '趋势指标': 'Trend',
    '波动率': 'Volatility',
    '成交量': 'Volume',
    '统计指标': 'Statistics',
    '周期指标': 'Cycle',
    '表现指标': 'Performance',
    '蜡烛图': 'Candlesticks',
    '支撑阻力': 'Support & Resistance',

    // ---- 交易系统标题（31 个）----
    '双均线交叉（金叉做多 / 死叉做空）':
        'Dual MA Crossover (golden cross long / death cross short)',
    '价格与 EMA 趋势（站上看多 / 跌破看空）':
        'Price vs EMA Trend (above = long / below = short)',
    '布林带突破（上轨追多 / 下轨追空）':
        'Bollinger Band Breakout (upper band long / lower band short)',
    '唐奇安通道突破（20 期新高做多 / 新低做空）':
        'Donchian Channel Breakout (20-period high long / low short)',
    'RSI 超买超卖（30 下做多 / 70 上做空）':
        'RSI Overbought/Oversold (long below 30 / short above 70)',
    'MACD 金叉死叉（DIF 上穿 DEA 做多）':
        'MACD Crossover (DIF crosses above DEA = long)',
    '随机指标交叉（K 上穿 D 做多）':
        'Stochastic Crossover (K crosses above D = long)',
    'CCI 零轴穿越（上穿 0 做多 / 下穿 0 做空）':
        'CCI Zero-Line Cross (above 0 long / below 0 short)',
    '威廉指标反转（-80 下做多 / -20 上做空）':
        'Williams %R Reversal (below -80 long / above -20 short)',
    'ADX 趋势过滤（ADX>20 且 +DI>-DI 做多）':
        'ADX Trend Filter (ADX>20 and +DI>-DI long)',
    'Aroon 趋势（Aroon Up 上穿 Down 做多）':
        'Aroon Trend (Aroon Up crosses above Down = long)',
    'TRIX 动能（上穿自身均线做多）':
        'TRIX Momentum (crosses above its signal line = long)',
    'Supertrend 抬头（趋势线抬升做多 / 回落做空）':
        'Supertrend Turn (rising trend line long / falling short)',
    'KAMA 自适应均线（价格上穿做多 / 下穿做空）':
        'KAMA Adaptive MA (price crosses above long / below short)',
    '抛物线 SAR（价格上穿做多 / 下穿做空）':
        'Parabolic SAR (price crosses above long / below short)',
    '肯特纳通道突破（EMA ± ATR 带）':
        'Keltner Channel Breakout (EMA ± ATR bands)',
    'ATR 抬头 = 波动放大（放大做多 / 收缩做空）':
        'ATR Rising = Higher Volatility (expanding long / contracting short)',
    'Z 分数极端反转（|z|>2 反向）':
        'Z-Score Extreme Reversal (reverse when |z|>2)',
    'OBV 能量潮趋势（上穿自身均线做多）':
        'OBV Trend (crosses above its MA = long)',
    '资金流量反转（20 下做多 / 80 上做空）':
        'Money Flow Reversal (below 20 long / above 80 short)',
    '价格穿越 VWAP（上穿做多 / 下穿做空）':
        'Price Crossing VWAP (above long / below short)',
    'Z 分数反转（-2 下做多 / +2 上做空）':
        'Z-Score Reversal (below -2 long / above +2 short)',
    '分位极端（排名靠低做多 / 靠高做空）':
        'Percentile Extremes (low rank long / high rank short)',
    'DPO 过零（上穿 0 做多 / 下穿 0 做空）':
        'DPO Zero Cross (above 0 long / below 0 short)',
    'ROC 动能拐头（动量转正做多 / 转负做空）':
        'ROC Momentum Turn (turns positive long / negative short)',
    'ROC 动量（>0 做多 / <0 做空）':
        'ROC Momentum (>0 long / <0 short)',
    'APO 动量（快慢均线差过 0）':
        'APO Momentum (fast-slow MA spread crosses 0)',
    '吞没形态 + 趋势过滤（做多 / 做空）':
        'Engulfing Pattern + Trend Filter (long / short)',
    '十字星反转（实体极小 + 位置极端）':
        'Doji Reversal (tiny body + extreme location)',
    '前高前低穿越（做多 / 做空）':
        'Prior High/Low Breakout (long / short)',
    '布林中轨穿越（站上做多 / 跌破做空）':
        'Bollinger Midline Cross (above long / below short)',

    // ---- 天勤指标目录标签 / 指标说明 ----
    '{v1} · 天勤TA': '{v1} · TianQin TA',
    '{v1} · 天勤函数': '{v1} · TianQin Func',
    '## OTT — 优化趋势跟踪器': '## OTT — Optimized Trend Tracker',
    '## RedK 动量 K 线 — 基于双均线动量的蜡烛图指标':
        '## RedK Momentum Candles — Candlestick Indicator Based on Dual-MA Momentum',
    '## SR Channels — 支撑阻力通道 [LonesomeTheBlue]':
        '## SR Channels — Support/Resistance Channels [LonesomeTheBlue]',
    '## STD 过滤的 N-Pole 高斯滤波器 — 高阶平滑趋势线':
        '## STD-Filtered N-Pole Gaussian Filter — High-Order Smooth Trend Line',
    '## 吊灯出场指标': '## Chandelier Exit Indicator',
    '## 范围过滤器 [DW] — 波动率自适应价格过滤器':
        '## Range Filter [DW] — Volatility-Adaptive Price Filter',
    '## 重采样滤波器包 — 自定义采样率下的条件平滑滤波':
        '## Resampling Filter Pack — Conditional Smoothing at Custom Sample Rates',
    'ATR Rope — 基于 ATR 的自适应绳索通道':
        'ATR Rope — ATR-Based Adaptive Rope Channel',
    'AlphaTrend — 自适应趋势线': 'AlphaTrend — Adaptive Trend Line',
    'Auto Chart Patterns [Trendoscope®] —— 通道/楔形/三角 13 类形态自动识别（简化版）':
        'Auto Chart Patterns [Trendoscope®] — automatic recognition of 13 patterns (channels / wedges / triangles) (simplified)',
    'Innovation-Gated Hull Supertrend — 创新门控 Hull 超级趋势':
        'Innovation-Gated Hull Supertrend',
    'LPTT — 低阶多项式拟合趋势交易指标':
        'LPTT — Low-Order Polynomial Fitting Trend Trading Indicator',
    'Nadaraya-Watson Envelope — 高斯核回归包络带':
        'Nadaraya-Watson Envelope — Gaussian Kernel Regression Envelope Bands',
    'Nick Rypock 动态反转止损线 (NRTR)':
        'Nick Rypock Trailing Reverse Stop Line (NRTR)',
    'Range Filter Buy and Sell 5min (guikroth 版) → MiniBT BtIndicator':
        'Range Filter Buy and Sell 5min (guikroth) → MiniBT BtIndicator',
    'Trend State Signals — 自适应步进趋势过滤器':
        'Trend State Signals — Adaptive Step Trend Filter',
    'Trend Targets [AlgoAlpha] → MiniBT BtIndicator (仅主图 tL 与信号)':
        'Trend Targets [AlgoAlpha] → MiniBT BtIndicator (main-chart tL and signals only)',
    'VWAP 价格通道 (VWAP Price Channel)': 'VWAP Price Channel',
    'kNN Lorentzian Machine Learning (Pine v6 library 移植)':
        'kNN Lorentzian Machine Learning (ported from Pine v6 library)',
    '✈ ADX and DI - 平均趋向指标和方向指标':
        '✈ ADX and DI — Average Directional Index and Directional Indicator',
    '✈ Bollinger RSI Double Strategy - 布林带RSI双重策略':
        '✈ Bollinger RSI Double Strategy',
    '✈ CM Williams Vix Fix - 市场底部寻找指标':
        '✈ CM Williams Vix Fix — Market Bottom Finder',
    '✈ Flash策略 - 动量RSI与EMA交叉结合ATR':
        '✈ Flash Strategy — Momentum RSI + EMA Cross with ATR',
    '✈ G通道指标 - 高效计算上下极值点':
        '✈ G Channel Indicator — Efficient Upper/Lower Extremes',
    '✈ LOWESS局部加权散点图平滑':
        '✈ LOWESS Locally Weighted Scatterplot Smoothing',
    '✈ Nadaraya-Watson 包络线策略': '✈ Nadaraya-Watson Envelope Strategy',
    '✈ PMax Explorer - 价格最大化指标':
        '✈ PMax Explorer — Price Maximization Indicator',
    '✈ PMax Explorer Strategy - 价格最大化通道策略':
        '✈ PMax Explorer Strategy — Price Maximization Channel Strategy',
    '✈ Pivot Point Supertrend - 枢轴点超级趋势指标':
        '✈ Pivot Point Supertrend',
    '✈ RJ Trend Engine - 综合趋势引擎':
        '✈ RJ Trend Engine — Composite Trend Engine',
    '✈ STD过滤N极高斯滤波器': '✈ STD-Filtered N-Pole Gaussian Filter',
    '✈ SuperTrend - 超级趋势指标': '✈ SuperTrend',
    '✈ Twin Range Filter - 双范围过滤器': '✈ Twin Range Filter',
    '✈ UT Bot Alerts - ATR跟踪止损策略':
        '✈ UT Bot Alerts — ATR Trailing Stop Strategy',
    '✈ VMA Win - 波动率调整移动平均':
        '✈ VMA Win — Volatility-Adjusted Moving Average',
    '✈ WaveTrend Oscillator - 波浪趋势振荡器': '✈ WaveTrend Oscillator',
    '✈ 均值回归与布林带结合的DCA策略':
        '✈ DCA Strategy Combining Mean Reversion and Bollinger Bands',
    '✈ 多步维加斯超级趋势策略': '✈ Multi-Step Vegas Supertrend Strategy',
    '✈ 海龟交易策略 - 历经20年验证的有效策略':
        '✈ Turtle Trading Strategy — Proven over 20 Years',
    '✈ 自适应趋势过滤器': '✈ Adaptive Trend Filter',
    '✈ 量子边缘专业自适应AI策略': '✈ Quantum Edge Pro Adaptive AI Strategy',
    '交易活跃度指数 (Trading Activity Index)': 'Trading Activity Index',
    '动态 Swing 锚定 VWAP': 'Dynamic Swing Anchored VWAP',
    '动态线性回归通道 — 自适应分段回归趋势通道':
        'Dynamic Linear Regression Channel — Adaptive Segmented Regression Trend Channel',
    '动态趋势线 — 基于 Swing Pivot 的自适应支撑阻力趋势线':
        'Dynamic Trend Lines — Adaptive Support/Resistance Trend Lines Based on Swing Pivots',
    '多指标背离检测 (Divergence for Many Indicators v4 静态简化版)':
        'Divergence for Many Indicators (v4 static simplified)',
    '多指标背离检测 (Divergence for many indicator v3) → MiniBT BtIndicator':
        'Divergence for Many Indicators (v3) → MiniBT BtIndicator',
    '机器学习自适应 SuperTrend — 基于 K-Means 聚类动态调整 ATR':
        'Machine Learning Adaptive SuperTrend — K-Means Clustering for Dynamic ATR',
    '滚动成交量分布 + 一条均线指标线 → MiniBT BtIndicator':
        'Rolling Volume Profile + One MA Indicator Line → MiniBT BtIndicator',
    '滚动成交量分布（Volume Profile）→ MiniBT BtIndicator':
        'Rolling Volume Profile → MiniBT BtIndicator',
};

interface TemplateRule {
    re: RegExp;
    names: string[];
    en: string;
}

function escapeRegExp(text: string): string {
    return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function compileTemplate(source: string, en: string): TemplateRule | null {
    let pattern = '^';
    let last = 0;
    const names: string[] = [];
    const placeholder = /\{(\w+)\}/g;
    let match: RegExpExecArray | null;
    while ((match = placeholder.exec(source))) {
        pattern += escapeRegExp(source.slice(last, match.index));
        pattern += '(.+?)';
        names.push(match[1]);
        last = match.index + match[0].length;
    }
    if (!names.length) return null;
    pattern += `${escapeRegExp(source.slice(last))}$`;
    try {
        return { re: new RegExp(pattern), names, en };
    } catch {
        return null;
    }
}

let templateRules: TemplateRule[] | null = null;

function rules(): TemplateRule[] {
    if (templateRules) return templateRules;
    const out: TemplateRule[] = [];
    for (const source of Object.keys(PICKER_EN)) {
        if (!/\{\w+\}/.test(source)) continue;
        const rule = compileTemplate(source, PICKER_EN[source]);
        if (rule) out.push(rule);
    }
    templateRules = out;
    return out;
}

function fill(text: string, params?: Record<string, string | number>): string {
    if (!params) return text;
    return text.replace(/\{(\w+)\}/g, (whole, name: string) => (
        params[name] === undefined ? whole : String(params[name])
    ));
}

/**
 * 翻译指标 / 策略选择器文案（仅 en 生效；zh 原样返回）。
 * 先精确词条，再模板匹配（占位符自动捕获），最后填参数。
 */
export function pickerT(source: string, params?: Record<string, string | number>): string {
    const raw = String(source ?? '');
    if (!raw) return raw;
    if (getAppLanguage() !== 'en' || !/[\u4e00-\u9fff]/.test(raw)) {
        return fill(raw, params);
    }
    const exact = PICKER_EN[raw];
    if (exact !== undefined) return fill(exact, params);
    const trimmed = raw.trim();
    for (const rule of rules()) {
        const matched = trimmed.match(rule.re);
        if (!matched) continue;
        const values: Record<string, string | number> = {};
        for (let i = 0; i < rule.names.length; i += 1) {
            values[rule.names[i]] = matched[i + 1];
        }
        if (params) Object.assign(values, params);
        return fill(rule.en, values);
    }
    return fill(raw, params);
}