/**
 * 2026-12-27 中英双译补漏行为测试：
 * - 模板排序：更具体的模板优先，避免 `买{v1}` 抢走 `买入 {v1} {v2} @ {v3} 限价`
 * - 设置页动态文案 / 告警弹窗 / 右侧栏数据质量与行情源 / 交易账户 / PI / 登录短标签
 */
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { installDom } from './dom';
import { setAppLanguage } from '../src/desk/app-language';
import { registerUiEnBundle } from '../src/desk/ui-i18n-client';
import { translateUiText } from '../src/desk/ui-i18n';
import { CHART_EN } from '../src/desk/i18n/chart-dict';
import { SETTINGS_EN, settingsT } from '../src/desk/i18n/settings-dict';
import { PHASE8_EN } from '../src/desk/i18n/phase8-dict';
import { QUOTE_PAGE_EN } from '../src/desk/i18n/quote-page-dict';
import { QUOTE_PANEL_EN } from '../src/desk/i18n/quote-panel-dict';
import { SCREENER_EN } from '../src/desk/i18n/screener-dict';
import { LOGIN_EN } from '../src/desk/i18n/login-dict';

let unregister: Array<() => void> = [];
const use = (dict: Record<string, string>) => {
    unregister.push(registerUiEnBundle(dict));
};

beforeEach(() => {
    setAppLanguage('en');
    // 故意先注册具体图表词典、再注册通用报价面板词典（复现跨词典通用模板抢占）
    use(CHART_EN);
    use(QUOTE_PANEL_EN);
    use(SETTINGS_EN);
    use(PHASE8_EN);
    use(QUOTE_PAGE_EN);
    use(SCREENER_EN);
    use(LOGIN_EN);
});

afterEach(() => {
    for (const off of unregister.splice(0).reverse()) off();
    setAppLanguage('zh');
});

describe('模板匹配：跨词典按具体程度排序', () => {
    it('限价下单 / 涨跌颜色等不会被更通用的模板截断', () => {
        expect(translateUiText('买入 1 DCE.l2701 @ 9113 限价'))
            .toBe('Buy 1 DCE.l2701 @ 9113 limit price');
        expect(translateUiText('卖出 1 DCE.l2701 @ 9113 限价'))
            .toBe('Sell 1 DCE.l2701 @ 9113 limit price');
        expect(translateUiText('加多 1 @ 9113 限价'))
            .toBe('Add long 1 @ 9113 limit price');
        expect(translateUiText('平多1 @ 9113 限价'))
            .toBe('Close long 1 @ 9113 limit price');
        expect(translateUiText('总仓')).toBe('Total Position');
        expect(translateUiText('开仓价')).toBe('Open Price');
    });
});

describe('设置页动态文案（资讯本地历史 / 净值曲线 / 重启进程 / 快捷键）', () => {
    it('缓存保留天数与账户净值曲线走参数模板', () => {
        expect(settingsT(
            '缓存保留最近 {days} 天的讯息 / 日历（30~90 天；重启后仍可回看）',
            { days: 60 },
        )).toBe('Cache keeps news / calendar from the last 60 days (30–90 days; still available after restart)');
        expect(settingsT(
            '当前 {current} · 峰值 {peak} · 回撤 {dd}% · 近 30 天最大回撤 {mdd}% · 今日 {today}',
            { current: 903535, peak: 1000058, dd: '9.7', mdd: '9.7', today: '+0' },
        )).toBe('Current 903535 · Peak 1000058 · Drawdown 9.7% · 30-day max drawdown 9.7% · Today +0');
        expect(settingsT(
            '还没有采样（要连上交易账户、跑一会儿才有点）；每 60 秒记一条。'))
            .toContain('No samples yet');
    });

    it('重启 compute / strategy 与快捷键说明完整英文', () => {
        expect(settingsT('重启 {name}', { name: 'compute' })).toBe('Restart compute');
        expect(settingsT('重启 {name}', { name: 'strategy' })).toBe('Restart strategy');
        expect(settingsT(
            '编辑器里能用的 {count} 组键位（Windows / Linux 键位；macOS 上 Ctrl 换成 Cmd）',
            { count: 45 },
        )).toBe('45 shortcut groups available in the editor (Windows / Linux keys; use Cmd instead of Ctrl on macOS)');
    });
});

describe('告警弹窗 / 图表菜单 / 指标信息 / 登录页英文', () => {
    it('告警多条件与通知通道文案', () => {
        const pairs: Array<[string, string]> = [
            ['价格到价', 'Price Reached'],
            ['条件关系', 'Condition Logic'],
            ['同时满足（AND）', 'All conditions (AND)'],
            ['任一满足（OR）', 'Any match (OR)'],
            ['附加条件', 'Extra Conditions'],
            ['+ 添加条件', '+ Add Condition'],
            ['组合条件（最多 2 条）', 'Combined conditions (max 2)'],
            ['已有预警', 'Existing Alerts'],
            ['（还没有预警）', '(No alerts yet)'],
            ['可多选；全部取消则不主动提醒',
             'Multiple allowed; if all are off, no active notification'],
            ['在图表左侧显示价格线',
             'Show alert price line on the left of the chart'],
        ];
        for (const [zh, en] of pairs) expect(translateUiText(zh), zh).toBe(en);
    });

    it('画线工具下拉 / 指标原始码标题 / 图例菜单 / 账户表头', () => {
        expect(translateUiText('画线工具…')).toBe('Drawing tools…');
        expect(translateUiText('导出 / 导入')).toBe('Export / Import');
        expect(translateUiText('历史与同步')).toBe('History and Sync');
        expect(translateUiText('样式与结构')).toBe('Style and Structure');
        expect(translateUiText('ADX_and_DI.py · 原始码（只读）'))
            .toBe('ADX_and_DI.py · Source code (read-only)');
        expect(translateUiText('画线同步到布局（关）'))
            .toBe('Sync lines to layout (Off)');
        expect(translateUiText('吸附到指标')).toBe('Snap to indicator');
        expect(translateUiText('跟踪提示工具')).toBe('Price Tooltip');
        for (const [zh, en] of [
            ['静态权益', 'Static Equity'],
            ['占用保证金', 'Margin Used'],
            ['冻结保证金', 'Frozen Margin'],
            ['冻结手续费', 'Frozen Commission'],
            ['总仓', 'Total Position'],
            ['开仓价', 'Open Price'],
            ['持仓均价', 'Avg Price'],
            ['持仓市值', 'Market Value'],
            ['委托合约', 'Order Contract'],
            ['报单价', 'Order Price'],
            ['挂单状态', 'Order Status'],
            ['报单时间', 'Order Time'],
        ] as Array<[string, string]>) {
            expect(translateUiText(zh), zh).toBe(en);
        }
    });

    it('PI 输入框 / 底部按钮 / 刷新菜单与行情报价类型 / 登录短标签', () => {
        expect(translateUiText(
            '输入消息…（空闲 Enter 发送；交互中 Enter 选择发送方式 / Shift+Enter 换行 / Alt+↑↓ 翻历史 / 右键粘贴 ✓）'))
            .toContain('Alt+↑↓ for history');
        expect(translateUiText('📎 附件')).toBe('📎 Attach');
        expect(translateUiText('模型：deepseek-flash')).toBe('Model: deepseek-flash');
        expect(translateUiText('强度：high')).toBe('Strength: high');
        expect(translateUiText('权限：完全访问（不询问）'))
            .toBe('Permissions: Full access (never ask)');
        expect(translateUiText('压缩：关')).toBe('Compress: Off');
        expect(translateUiText('用量')).toBe('Usage');
        expect(translateUiText('→ 发送')).toBe('→ Send');
        expect(translateUiText('刷新当前会话（重新读磁盘）'))
            .toBe('Reload current session (re-read from disk)');
        expect(translateUiText('刷新会话列表')).toBe('Refresh session list');
        expect(translateUiText('保存当前会话（单文件）…'))
            .toBe('Save current session (single file)…');
        expect(translateUiText('导入会话（整个目录）…'))
            .toBe('Import sessions (whole folder)…');
        expect(translateUiText('主连')).toBe('Continuous');
        expect(translateUiText('U本位永续')).toBe('USDT Perpetual');
        expect(translateUiText('外汇')).toBe('Forex');
        expect(translateUiText('商品期货')).toBe('Commodities');
        expect(translateUiText('国债收益率')).toBe('Treasury Yield');
        expect(translateUiText('外汇现货（实时）')).toBe('FX Spot (Live)');
        expect(translateUiText('MT5（券商）')).toBe('MT5 (Broker)');
        expect(translateUiText('IB（盈透）')).toBe('IB (Interactive Brokers)');
        expect(LOGIN_EN['期货登录']).toBe('Futures');
        expect(LOGIN_EN['股票登录']).toBe('Stocks');
        expect(LOGIN_EN['加密行情']).toBe('Crypto');
        expect(LOGIN_EN['期货柜台']).toBe('CTP');
        expect(LOGIN_EN['股票柜台']).toBe('XTP');
    });
});

describe('右侧栏源状态 / 数据质量 / 交易账户面板英文渲染', () => {
    it('数据源状态面板：顶部数据质量、来源名称、底部按钮英文', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail: any = new ChartRightRail({});
        rail.setPanel('sources');
        rail.setDataQuality({
            kind: 'local', label: '本地数据', source_label: '本地 CSV',
            bars: 10000, last_bar_time: '2026-06-03 22:59:00',
            gap_count: 116, missing_bars: 53595,
            note: '来自本地数据文件（离线数据）；检测到 116 处时间缺口'
                + '（共缺 53595 根，可能是休市 / 停牌或数据缺失）',
        });
        rail.setSources([
            { kind: 'global', label: '全球（Yahoo · 延迟）', state: 'live',
              available: true },
            { kind: 'fx', label: '外汇（Swissquote）', state: 'live',
              available: true },
            { kind: 'mt5', label: 'MT5（券商）', state: 'unavailable' },
            { kind: 'ib', label: 'IB（Interactive Brokers）',
              state: 'unavailable' },
            { kind: 'futures', label: '期货（天勤）', state: 'live',
              available: true },
        ]);
        const text = String(rail.panelBody.textContent || '');
        expect(text).toContain('Current data quality: Local Data · Local CSV'
            + ' · 10000 bars · Last 2026-06-03 22:59:00 · Gaps: 116');
        expect(text).toContain('From local data file (offline data); 116 time gap(s) detected');
        expect(text).toContain('Global (Yahoo · Delayed)');
        expect(text).toContain('Forex (Swissquote)');
        expect(text).toContain('MT5 (Broker)');
        expect(text).toContain('IB (Interactive Brokers)');
        expect(text).toContain('Futures (Tianqin)');
        expect(text).toContain('Reconnect All');
        expect(text).toContain('Reset backoff');
        expect(text).toContain('Pause All');
        rail.destroy?.();
    });

    it('自选信息卡数据质量 / 账户行英文', async () => {
        installDom();
        const { ChartRightRail } = await import('../src/desk/chart-side-rail');
        const rail: any = new ChartRightRail({});
        rail.setPanel('watchlist');
        rail.setCurrent('DCE.pp2701', '聚丙烯2701', { last: 9000 });
        rail.setDataQuality({
            kind: 'realtime', label: '实时行情',
            source_label: '天勤（期货）', bars: 3000,
            last_bar_time: '2026-12-26 06:59:00', gap_count: 34,
        });
        rail.setAccount({
            empty: false, labels: ['快期模拟'], index: 0, label: '快期模拟',
            tables: {
                positions: { raw: [] }, orders: { raw: [{}] },
            },
        }, 'DCE.pp2701');
        const text = String(rail.infoCard.textContent || '');
        expect(text).toContain('Data Quality: Realtime');
        expect(text).toContain('Tianqin (Futures) · 3000 bars · Last 2026-12-26 06:59:00 · Gaps: 34');
        expect(text).toContain('Account: KQ Paper · Long 0 / Short 0 · Orders 1');
        rail.destroy?.();
    });

    it('交易账户面板卡片标题与持仓 / 委托表头英文', async () => {
        installDom();
        const { AccountDock } = await import('../src/desk/account-dock');
        const { flushFrames } = await import('../src/desk/schedule-frame');
        const dock: any = new AccountDock(() => undefined);
        dock.setAccount({
            type: 'account', key: 'kq', fields: [
                { key: 'pre_balance', title: '静态权益' },
                { key: 'margin', title: '占用保证金' },
                { key: 'frozen_margin', title: '冻结保证金' },
                { key: 'frozen_commission', title: '冻结手续费' },
            ],
            values: { pre_balance: 100, margin: 20,
                frozen_margin: 1, frozen_commission: 2 },
            tables: {
                positions: {
                    columns: ['合约', '买卖', '总仓', '可用', '开仓价',
                        '持仓均价', '浮动盈亏', '持仓市值', '占用保证金'],
                    rows: [['rb2601', 'Long', '1', '1', '3600',
                        '3600', '0', '36000', '3600']],
                    raw: [{ symbol: 'rb2601', side: 'Long', volume: 1 }],
                },
                orders: {
                    columns: ['委托合约', '买卖', '开平', '手数', '未成交',
                        '报单价', '挂单状态', '成交价', '报单时间'],
                    rows: [['rb2601', 'Buy', 'Open', '1', '1', '3600',
                        'Alive', '--', '10:00:00']],
                    raw: [{ symbol: 'rb2601', order_id: '1' }],
                },
            },
        });
        flushFrames();
        let text = String(dock.element.textContent || '');
        expect(text).toContain('Static Equity');
        expect(text).toContain('Margin Used');
        expect(text).toContain('Frozen Margin');
        expect(text).toContain('Frozen Commission');
        expect(text).toContain('Total Position');
        expect(text).toContain('Open Price');
        expect(text).toContain('Avg Price');
        expect(text).toContain('Market Value');
        dock.setTable('orders');
        text = String(dock.element.textContent || '');
        expect(text).toContain('Order Contract');
        expect(text).toContain('Order Price');
        expect(text).toContain('Order Status');
        expect(text).toContain('Order Time');
    });
});
