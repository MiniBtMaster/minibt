/** 图表右键「AI 分析行情」的上下文与提示词框架（纯函数，方便单测 ✓） */

export type ChartAiMode =
    | 'technical'
    | 'multi_cycle'
    | 'indicators'
    | 'technical_all'
    | 'pair'
    | 'fundamental'
    | 'advice'
    | 'comprehensive';

export interface ChartAiIndicator {
    key: string;
    name?: string;
    params?: Record<string, unknown>;
}

export interface ChartAiCell {
    symbol: string;
    cycle: number;
    bars?: number;
    indicators?: ChartAiIndicator[];
}

export interface ChartAiRequest {
    mode: ChartAiMode;
    local: boolean;
    pageId?: string;
    activeCell?: number;
    cells: ChartAiCell[];
}

const MODE_LABEL: Record<ChartAiMode, string> = {
    technical: '当前周期技术面',
    multi_cycle: '多周期分析',
    indicators: '多指标分析',
    technical_all: '技术面综合分析',
    pair: '配对交易分析',
    fundamental: '基本面分析',
    advice: '投资建议',
    comprehensive: '综合分析',
};

function cycleText(cycle: number): string {
    const value = Number(cycle) || 0;
    if (!value) return '未知';
    if (value % 86400 === 0) return `${value / 86400}天`;
    if (value % 3600 === 0) return `${value / 3600}小时`;
    if (value % 60 === 0) return `${value / 60}分钟`;
    return `${value}秒`;
}

function optionText(mode: ChartAiMode): string {
    const common = [
        '不要只给结论：每个判断都要给出数据依据（价格、指标值、周期）。',
        '不要编造数据；取不到就明确写「数据不可用」并继续能给的部分。',
        '先调用 desk_chart_context 确认当前页面与合约；再用 desk_market / '
        + 'desk_analysis_pack 取数。',
        '必须优先分析图表上已经加载的全部指标，再补充缺失的类型。',
        '如果当前布局有多个不同合约，必须逐个合约分析，不能只看第一个。',
    ].join('\n');
    const technical = [
        '技术面检查清单：',
        '1. 趋势结构：高低点、均线排列、趋势/震荡；',
        '2. 动量：MACD、RSI、KDJ、CCI；',
        '3. 波动率：ATR、近期振幅、布林带；',
        '4. 成交量：放量/缩量、量价配合、OBV/MFI；',
        '5. 关键价位：前高前低、支撑阻力、斐波那契；',
        '6. K 线形态与信号；',
        '7. 已加载指标的数值、方向、是否互相冲突；',
        '8. 风险与失效条件。',
    ].join('\n');
    const multi = [
        '多周期要求：当前周期、5分钟、15分钟、1小时、日线（按数据可用性）。',
        '每个合约分别列出：周期、趋势、关键指标、与大周期是否一致。',
        '最后给出：大周期方向、小周期入场、止损参考周期、周期冲突警告。',
        '本地 CSV 缺失周期可使用 desk_analysis_pack 的 resample；'
        + '多合约时每份数据只能补自己的周期，不能跨合约借数据。',
    ].join('\n');
    const pair = [
        '配对交易检查：价格相关性、收益率相关性、滚动 β / 对冲比例、'
        + '价差、价差 Z-score、协整检验、半衰期、开平仓阈值、两腿方向与手数、'
        + '相关性失效风险。',
        '不同合约 ≥2 才做配对；≥3 时做两两扫描并给出候选排名。',
    ].join('\n');
    const fundamental = [
        '基本面检查：',
        '期货：合约规则、最后交易日、保证金、库存、基差、近远月结构、'
        + '相关新闻、宏观、季节性；',
        '股票：富途快照 PE/PB/市值/股息、资金流、财务摘要、公告、行业与宏观；',
        '必须区分「数据不可用」和「数据为 0」。',
    ].join('\n');
    const advice = [
        '投资建议：方向偏好（多/空/观望）、触发条件、入场区间、止损、目标、'
        + '仓位建议、主要风险、未满足条件时的应对。',
        '技术面部分必须使用「技术面综合分析」，并结合基本面（仅实时图表）。',
        '最后加一句：以上为分析，不构成投资建议。',
    ].join('\n');
    const comprehensive = [
        '综合分析顺序：行情快照 → 技术面综合分析 → 配对/跨合约关系（满足条件时）'
        + ' → 基本面 → 新闻/宏观 → 风险清单 → 多空情景 → 结论。',
    ].join('\n');
    switch (mode) {
        case 'technical': return `${technical}\n${common}`;
        case 'multi_cycle': return `${multi}\n${technical}\n${common}`;
        case 'indicators': return `${technical}\n${common}`;
        case 'technical_all':
            return `${technical}\n${multi}\n${common}\n`
                + '这是技术面综合分析：把当前周期、多周期、多指标三部分合并，'
                + '先给总表，再给每个合约的结论。';
        case 'pair': return `${pair}\n${technical}\n${common}`;
        case 'fundamental': return `${fundamental}\n${common}`;
        case 'advice': return `${advice}\n${technical}\n${multi}\n${fundamental}\n${common}`;
        case 'comprehensive':
            return `${comprehensive}\n${technical}\n${multi}\n${pair}\n`
                + `${fundamental}\n${advice}\n${common}`;
        default: return common;
    }
}

export function buildChartAiPrompt(request: ChartAiRequest): string {
    const cells = (request.cells || []).filter((cell) => !!cell.symbol);
    const symbols = [...new Set(cells.map((cell) => String(cell.symbol)))];
    const lines: string[] = [];
    lines.push('请对当前图表做结构化分析。');
    lines.push(`分析类型：${MODE_LABEL[request.mode] || request.mode}`);
    lines.push(`页面类型：${request.local ? '本地图表（CSV / 静态数据）'
        : '实时图表（行情源）'}`);
    if (request.pageId) lines.push(`页签：${request.pageId}`);
    lines.push(`布局合约数：${symbols.length}（不同合约：${symbols.join('、') || '无'}）`);
    lines.push('');
    lines.push('当前布局（每一格）：');
    cells.forEach((cell, index) => {
        const indicators = (cell.indicators || [])
            .map((item) => {
                const params = item.params && Object.keys(item.params).length
                    ? ` ${JSON.stringify(item.params)}` : '';
                return `${item.key}${item.name && item.name !== item.key
                    ? `（${item.name}）` : ''}${params}`;
            })
            .join('、') || '无';
        lines.push(`- 格 ${index + 1}：${cell.symbol} · 周期 ${cycleText(cell.cycle)}`
            + ` · K线 ${Number(cell.bars || 0)} 根 · 已加载指标：${indicators}`);
    });
    lines.push('');
    if (request.local) {
        lines.push('注意：本地图表没有实时基本面 / 新闻 / 库存 / 基差；'
            + '不要调用实时行情假设有这些数据，缺失就写「数据不可用」。');
    } else {
        lines.push('实时图表可调用 desk_fundamentals / desk_news / desk_macro 获取基本面；'
            + '本地图表不可用这些实时接口。');
    }
    lines.push('');
    lines.push(optionText(request.mode));
    lines.push('');
    lines.push('建议输出：');
    lines.push('1. 数据清单（合约 / 周期 / 数据来源 / 缺失项）');
    lines.push('2. 每个合约的结论（技术面 / 基本面 / 风险）');
    lines.push('3. 多合约强弱与相关性（若有多合约）');
    lines.push('4. 关键价位与情景');
    lines.push('5. 最终结论与风险提示');
    return lines.join('\n');
}
