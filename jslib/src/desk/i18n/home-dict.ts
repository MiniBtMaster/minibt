/**
 * 首页（home-page.ts）中→英 UI 词典（Phase 2）✓
 *
 * 静态文本节点 / title / placeholder 由 DOM 翻译层按本词典翻译；
 * 带 `{name}` 占位符的模板只用于用户数据 / 数字 / 代码，避免把中文占位值带进英文。
 * 动态拼接的复杂提示用 `homeT()` 先翻译再拼接。
 */
import { getAppLanguage } from '../app-language';
import { getLazyEnDict } from './en-dict-global';

/**
 * 首页英文词典本体：已拆到懒加载包 `desk-aux-en.js`（与 workspace-dict 合并，
 * 仅英文界面打开首页 / 工作区页时加载 ✓）
 */
export const HOME_EN: Record<string, string> = {
    // ---------------------------------------------------------------- 侧栏 / 导航
    '工作区': 'Workspace',
    '首页': 'Home',
    '自选行情': 'Watchlist',
    '行情报价': 'Quotes',
    '图表工作台': 'Chart Workspace',
    '回放实验室': 'Replay Lab',
    '指标和策略': 'Indicators & Strategies',
    '预警中心': 'Alert Center',
    'PI 助手': 'PI Assistant',
    '自选分组': 'Watch Groups',
    '分组管理（重命名 / 删除 / 新建）': 'Manage groups (rename / delete / create)',
    '新建分组': 'New Group',
    '整理自选数据：把本地 CSV 名移到本地收藏':
        'Clean watch data: move local CSV names to Local Favorites',
    '主力行情': 'Main Contracts',
    '新建页面': 'New Page',
    '数据源': 'Data Sources',
    '主力 · 中金所': 'Main · CFFEX',
    '主力 · 上期所': 'Main · SHFE',
    '主力 · 大商所': 'Main · DCE',
    '主力 · 郑商所': 'Main · CZCE',
    '中金所': 'CFFEX',
    '上期所': 'SHFE',
    '大商所': 'DCE',
    '郑商所': 'CZCE',
    '显示中金所的主力合约': 'Show main CFFEX contracts',
    '显示上期所的主力合约': 'Show main SHFE contracts',
    '显示大商所的主力合约': 'Show main DCE contracts',
    '显示郑商所的主力合约': 'Show main CZCE contracts',

    // ---------------------------------------------------------------- 顶部
    '/ 今日概览': "/ Today's Overview",
    '市场全景': 'Market Overview',
    '刷新': 'Refresh',
    '打开行情报价': 'Open Quotes',
    '全部': 'All',
    '在线': 'Online',
    '本地': 'Local',
    '管理': 'Manage',
    '主力': 'Main',
    '快捷入口': 'Quick Actions',
    '全市场': 'All Markets',
    '本地图表': 'Local Chart',
    '新建看盘': 'New Chart',
    'K 线 / 指标': 'Candles / Indicators',
    '回放今日': 'Replay Today',
    '30% 起': 'From 30%',
    '等待行情连接…': 'Waiting for market data…',
    '登录入口未就绪': 'Login entry not ready',
    '指标和策略页不可用': 'Indicators & Strategies page unavailable',
    '价格预警在图表工具栏里设置': 'Set price alerts from the chart toolbar',
    'PI 助手暂不可用': 'PI Assistant is currently unavailable',
    '正在刷新事件日历…': 'Refreshing event calendar…',

    // ---------------------------------------------------------------- 分组
    '最近打开': 'Recently Opened',
    '收藏': 'Favorites',
    '自选': 'Watchlist',
    '主力 ·': 'Main ·',
    '自动记录最近打开的图表': 'Automatically records recently opened charts',
    '行情表 ★ 收藏的合约': 'Contracts starred in the quote board',
    '右键「加入自选」的合约': 'Contracts added via right-click "Add to Watchlist"',
    '按代码前缀 / 手动加入自动归类': 'Auto-grouped by symbol prefix / manual additions',
    '各交易所主力合约（自动）': 'Main contracts of each exchange (automatic)',
    '自建分组': 'Custom Group',
    '分组': 'Group',
    '已重命名为「{name}」': 'Renamed to "{name}"',
    '已删除分组「{name}」': 'Deleted group "{name}"',
    '已删除分组「分组」': 'Deleted group "Group"',
    '新建分组名称': 'New group name',
    '我的分组': 'My Group',
    '输入分组里的合约代码（逗号分隔，可留空稍后添加）':
        'Enter contract codes for the group (comma-separated; leave blank to add later)',
    '内置分组不能编辑；请用「＋」新建自定义分组':
        'Built-in groups cannot be edited; use ＋ to create a custom group',
    '编辑「{name}」的合约代码（逗号分隔）':
        'Edit contract codes for "{name}" (comma-separated)',
    '已从「最近打开」移除 {symbol}': 'Removed {symbol} from Recently Opened',
    '已从「收藏」删除 {symbol}': 'Deleted {symbol} from Favorites',
    '已从「自选」删除 {symbol}': 'Deleted {symbol} from Watchlist',
    '已从「{name}」删除 {symbol}': 'Deleted {symbol} from "{name}"',
    '这个标的本来就不在这个分组里':
        'This symbol is not in this group',
    '自选数据已干净：没有本地 CSV 名混在在线分组里':
        'Watch data is clean: no local CSV names are mixed into online groups',
    '等 {count} 个': 'and {count} more',
    '发现 {count} 处本地数据名混在在线收藏 / 分组里：{preview} 移动它们到「本地收藏」并从在线分组移除？（不会删除本地文件）':
        'Found {count} local data names mixed into online favorites / groups: {preview} Move them to Local Favorites and remove them from online groups? (Local files will not be deleted)',
    '已整理 {count} 处本地数据到「本地收藏」':
        'Moved {count} local data entries to Local Favorites',

    // ---------------------------------------------------------------- 日历 / 账户
    '周': 'Sun',
    '一': 'Mon',
    '二': 'Tue',
    '三': 'Wed',
    '四': 'Thu',
    '五': 'Fri',
    '六': 'Sat',
    '· 延迟 0.5s': '· Delay 0.5s',
    '币安': 'Binance',
    '期货': 'Futures',
    '天勤账号': 'Tianqin account',
    '股票': 'Stocks',
    '富途 OpenD 网关': 'Futu OpenD gateway',
    '加密': 'Crypto',
    '公开行情（只读）': 'Public market data (read-only)',
    '柜台': 'Counter',
    '期货公司 / SimNow（只读行情）': 'Futures broker / SimNow (market data only)',
    '股票柜台': 'Stocks Counter',
    '中泰 XTP（只做交易，行情用富途）': 'Zhongtai XTP (trading only; market data via Futu)',
    '未连接': 'Not connected',
    '已连接 · 账户未登录': 'Connected · Account not logged in',
    '已连接': 'Connected',
    '未连接行情源 · 离线模式': 'No market data source connected · Offline mode',
    '期货已连接 · 天勤优先（CTP 备用）': 'Futures connected · Tianqin preferred (CTP fallback)',
    '期货已连接 · 天勤模拟账户': 'Futures connected · Tianqin simulated account',
    '柜台已连接 · CTP 行情（只读）': 'Counter connected · CTP market data (read-only)',
    '股票已连接 · 富途行情（账户未登录）': 'Stocks connected · Futu market data (account not logged in)',
    '股票已连接 · 富途行情': 'Stocks connected · Futu market data',
    '加密已连接 · {venues} {mode}（只读）': 'Crypto connected · {venues} {mode} (read-only)',
    '已连接 · 多行情源并行': 'Connected · Multiple market data sources',
    '{sources}已连接 · 多行情源并行': '{sources} connected · Multiple market data sources',
    '{label}{hint} · 点击可重新登录': '{label}{hint} · Click to log in again',
    '点击登录{label}（{hint}）': 'Click to log in to {label} ({hint})',
    '未连接 · 点此登录': 'Not connected · Click to log in',
    '股票账户': 'Stock Account',
    '天勤模拟账户': 'Tianqin Simulated Account',
    '打开本地图表': 'Open Local Chart',
    '从「最近打开」中删除这个标的': 'Remove this symbol from Recently Opened',
    '从「收藏」中删除这个标的': 'Remove this symbol from Favorites',
    '从「自选」中删除这个标的': 'Remove this symbol from Watchlist',
    '从「{name}」中删除这个标的': 'Remove this symbol from "{name}"',
    '取消本地收藏': 'Remove from Local Favorites',
    '加入本地收藏': 'Add to Local Favorites',
    '取消收藏': 'Remove Favorite',
    '收藏合约': 'Add Favorite',
    '主力行情由系统自动生成，不需要管理':
        'Main contracts are generated automatically and need no management',
    '管理自选分组（重命名 / 删除 / 新建）':
        'Manage watch groups (rename / delete / create)',
    '个合约': 'contracts',
    '{count} 个合约': '{count} contracts',
    '{shown} / {total} 个合约': '{shown} / {total} contracts',
    '· 优先天勤': '· Tianqin preferred',
    '这个分组没有本地数据。': 'No local data in this group.',
    '这个分组没有在线合约。': 'No online contracts in this group.',
    '还没有最近打开的记录；打开一个图表后会出现在这里。':
        'No recently opened items yet; open a chart to see it here.',
    '还没有收藏；点自选行右侧的星标即可收藏。':
        'No favorites yet; click the star on the right of a watchlist row to favorite it.',
    '这个分组还是空的；右键行情报价里的合约 →「加入自选」。':
        'This group is empty; right-click a contract in Quotes → "Add to Watchlist".',
    '还没有合约；在「行情报价」里右键合约 →「加入自选」（选「自选」或某个分组）':
        'No contracts yet; right-click a contract in Quotes → "Add to Watchlist" (choose Watchlist or a group)',
    '暂无行情数据': 'No market data',
    '暂无行情': 'No market data',

    // ---------------------------------------------------------------- 自选表头 / 账户
    '合约 / 名称': 'Symbol / Name',
    '最新价': 'Last',
    '买一价': 'Bid',
    '买一量': 'Bid Vol',
    '卖一价': 'Ask',
    '卖一量': 'Ask Vol',
    '涨跌': 'Change',
    '涨跌幅': 'Change %',
    '成交量': 'Volume',
    '最小变动': 'Tick',
    '日内走势': 'Intraday',
    '切换快期模拟 / 富途模拟': 'Switch KQ simulated / Futu simulated',
    '账户概览': 'Account Overview',
    '持仓盈亏': 'Position P&L',
    '权益曲线': 'Equity Curve',
    '本次运行': 'This Session',
    '可用资金': 'Available Funds',
    '资金使用率': 'Fund Utilization',
    '账户类型': 'Account Type',
    '连接': 'Connection',
    '实时': 'Live',
    '离线': 'Offline',
    '今日信号': 'Today\'s Signals',
    '暂无信号': 'No signals',
    '事件日历': 'Event Calendar',
    '打开资讯中心（财经日历）': 'Open News Center (economic calendar)',
    '刷新事件日历（重新抓取）': 'Refresh event calendar (refetch)',
    '资讯中心': 'News Center',
    '时间': 'Time',
    '事件': 'Event',
    '前值': 'Previous',
    '· 预期 {forecast}': '· Forecast {forecast}',
    '· 公布 {actual}': '· Actual {actual}',
    '{text} · 预期 {forecast}': '{text} · Forecast {forecast}',
    '{text} · 公布 {actual}': '{text} · Actual {actual}',
    '{text} · 预期 {forecast} · 公布 {actual}':
        '{text} · Forecast {forecast} · Actual {actual}',
    '没有财经日历数据': 'No economic calendar data',
    '个': 'items',
    '{count} 个': '{count}',

    // ---------------------------------------------------------------- 布局面板
    '本地图表布局': 'Local Chart Layouts',
    '实时图表布局': 'Realtime Chart Layouts',
    '在本地图表里点「布局 → 保存当前布局…」，保存后会列在这里':
        'In a local chart, click "Layout → Save Current Layout…" and saved layouts will appear here',
    '在实时图表里点「布局 → 保存当前布局…」，保存后会列在这里':
        'In a realtime chart, click "Layout → Save Current Layout…" and saved layouts will appear here',
    '还没有本地图表布局': 'No local chart layouts yet',
    '还没有实时图表布局': 'No realtime chart layouts yet',
    '未命名布局': 'Unnamed Layout',
    '{shape} · {count} 格': '{shape} · {count} panes',
    '{cols}×{rows} · {count} 格': '{cols}×{rows} · {count} panes',
    '双击打开布局：{name} {desc}': 'Double-click to open layout: {name} {desc}',
    '双击打开': 'Double-click to open',
    '布局类型': 'Layout type',
    '布局': 'Layout',
    '已收藏': 'Favorited',
    '已保存的本地图表布局': 'Saved local chart layouts',
    '已保存的实时图表布局': 'Saved realtime chart layouts',
    '本地图表布局数量': 'Local chart layout count',
    '实时图表布局数量': 'Realtime chart layout count',

    // ---------------------------------------------------------------- 迷你图 / 周期
    '1分': '1m',
    '5分': '5m',
    '15分': '15m',
    '30分': '30m',
    '1时': '1h',
    '1天': '1D',
    '本地数据（CSV / 回放）：只在本地图表里读，不订阅在线行情':
        'Local data (CSV / replay): read only in local charts; no live subscription',
    '本地数据（单击预览 / 双击打开本地图表）':
        'Local data (click to preview / double-click to open local chart)',
    'K线 / 迷你图（默认 K 线）': 'Candles / mini chart (default: candlesticks)',
    '切换迷你图周期': 'Switch mini chart period',
    'K线': 'Candles',
    '本地数据': 'Local Data',
    '不订阅在线行情': 'No live subscription',
    '打开本地图表 ↗': 'Open Local Chart ↗',
    '打开图表 ↗': 'Open Chart ↗',
    '最新 {value}': 'Last {value}',
    '高 {value}': 'High {value}',
    '低 {value}': 'Low {value}',
    '量 {value}': 'Vol {value}',
    '{rows} 根': '{rows} bars',
    '周期 {period}': 'Period {period}',
    '{rows} 根 · 周期 {period}': '{rows} bars · Period {period}',
    '本地静态': 'Local Static',
    '本地数据暂无可用 K 线': 'No local K-line data available',
    '本地数据加载中…': 'Loading local data…',
    'K 线加载中…': 'Loading candlesticks…',
    'K 线暂不可用（可切到迷你图，或「打开图表」↗）':
        'Candlesticks unavailable (switch to mini chart or use "Open Chart" ↗)',
    '自选成交量': 'Watchlist Volume',
    '上涨 / 下跌': 'Up / Down',
    '市场温度': 'Market Temperature',
    '自选涨跌比': 'Watchlist Up Ratio',
    '活跃合约': 'Active Contracts',
    '当前没有可打开的合约': 'No contract available to open',

    // ---- Phase 10 home layout / global labels ----
    '双击打开布局：{v1}': 'Double-click to open layout: {v1}',
    '双击打开布局：{v1}\n{v2}': 'Double-click to open layout: {v1}\n{v2}',
    '{v1} 格': '{v1} cells',
    '还没有{v1}': 'No {v1} yet',
    '主力 · {v1}': 'Main · {v1}',
    'Swissquote · 实时': 'Swissquote · Live',
    'Swissquote 实时 + Yahoo 延迟': 'Swissquote live + Yahoo delayed',
    'Yahoo · 延迟': 'Yahoo · Delayed',
    'Yahoo 免费只读（延迟 15~30 分钟）': 'Yahoo free read-only (15-30 min delayed)',
    '延迟': 'Delayed',
    '全球': 'Global',
    '全球市场': 'Global markets',
    '全球行情未启用（Yahoo 免费源；离线或已关闭）': 'Global quotes disabled (Yahoo free source; offline or turned off)',
    '延迟约 15~30 分钟': 'Delayed by about 15-30 minutes',
    '延迟行情（{v1}）—— 不是实时数据': 'Delayed quote ({v1}) — not real-time data',
    '{v1}延迟行情（{v2}）—— 不是实时数据': '{v1}delayed quote ({v2}) — not real-time data',
};

export function homeT(
    source: string,
    params?: Record<string, string | number>,
): string {
    const raw = String(source ?? '');
    const filled = params
        ? raw.replace(/\{(\w+)\}/g, (match, key: string) => (
            params[key] === undefined ? match : String(params[key])
        ))
        : raw;
    if (getAppLanguage() !== 'en') return filled;
    const root = globalThis as unknown as {
        __deskUiI18nTranslate?: (text: string) => string;
    };
    if (typeof root.__deskUiI18nTranslate === 'function') {
        try {
            return root.__deskUiI18nTranslate(filled);
        } catch { /* fall through */ }
    }
    const dict = getLazyEnDict('home');
    const direct = dict[filled];
    if (direct !== undefined) return direct;
    const hit = dict[raw];
    if (hit === undefined) return filled;
    if (!params) return hit;
    return hit.replace(/\{(\w+)\}/g, (whole, key: string) => (
        params[key] === undefined ? whole : String(params[key])
    ));
}
