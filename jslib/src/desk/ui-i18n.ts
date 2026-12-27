/**
 * desk 全站 UI 英文翻译（中文源文案 → 英文，兼容遗留硬编码）✓
 *
 * 设计：
 * - 新代码继续优先使用语义 key（`t('editor.xxx')`）；
 * - 已有大量中文硬编码通过 DOM 翻译层在 `app_lang=en` 时即时翻译，
 *   不改变中文源码与中文默认界面；
 * - 只翻译已知 UI 短语 / 模式，不翻译编辑器代码、终端、用户消息等区域；
 * - 切换语言时恢复源中文 / 重新翻译，observer 负责懒加载页面与动态弹窗。
 */
import { I18N_DICTS, getAppLanguage } from './i18n';

/** 中文 UI 短语 → 英文（按界面区域分组，便于维护） */
export const UI_EN: Record<string, string> = {
    '确定': 'OK',
    '取消': 'Cancel',
    '关闭': 'Close',
    '保存': 'Save',
    '删除': 'Delete',
    '移除': 'Remove',
    '添加': 'Add',
    '新建': 'New',
    '编辑': 'Edit',
    '重命名': 'Rename',
    '复制': 'Copy',
    '粘贴': 'Paste',
    '应用': 'Apply',
    '刷新': 'Refresh',
    '重置': 'Reset',
    '恢复默认': 'Restore Defaults',
    '恢复当前页面默认值': 'Restore page defaults',
    '搜索': 'Search',
    '筛选': 'Filter',
    '清空': 'Clear',
    '返回': 'Back',
    '下一步': 'Next',
    '上一步': 'Back',
    '完成': 'Done',
    '跳过': 'Skip',
    '是': 'Yes',
    '否': 'No',
    '确认': 'Confirm',
    '提示': 'Notice',
    '错误': 'Error',
    '警告': 'Warning',
    '成功': 'Success',
    '失败': 'Failed',
    '加载中…': 'Loading…',
    '加载中...': 'Loading...',
    '暂无数据': 'No data',
    '没有数据': 'No data',
    '操作': 'Actions',
    '更多': 'More',
    '隐藏': 'Hide',
    '显示': 'Show',
    '全选': 'Select All',
    '导出': 'Export',
    '导入': 'Import',
    '收藏': 'Favorite',
    '取消收藏': 'Unfavorite',
    '加入收藏': 'Add to favorites',
    '本地': 'Local',
    '实时': 'Live',
    '在线': 'Online',
    '离线': 'Offline',
    '默认': 'Default',
    '全部': 'All',
    '全部显示': 'Show all',
    '全部 K 线': 'All bars',
    '最近 100 根': 'Last 100 bars',
    '最近 200 根': 'Last 200 bars',
    '最近 500 根': 'Last 500 bars',
    '范围': 'Range',
    '首页': 'Home',
    '行情报价': 'Market Quote',
    '报价': 'Quotes',
    '图表': 'Chart',
    '本地图表': 'Local Chart',
    '设置': 'Settings',
    '运行日志': 'Logs',
    '登录': 'Login',
    '账户': 'Account',
    '新建页面（行情报价 / 本地图表 / 交易工作台 / 策略研究 / 数据平台 / 平台运维）': 'New page (quotes / local chart / workbench / research / data / ops)',
    '新建页面': 'New Page',
    '新建看盘': 'New Chart',
    '回放今日': 'Replay today',
    '打开 minibt 官网（顶栏新 tab；可关闭 ✓）': 'Open minibt website (new tab)',
    '切换应用主题（石墨 / 经典深色 / 浅色 / Nord / Solarized）': 'Switch theme (Graphite / Dark / Light / Nord / Solarized)',
    '设置（本地文件 / 个性化 / 关于 / 图表配置 / 图表颜色）': 'Settings (files / appearance / about / chart config / colors)',
    '微信交流群（鼠标悬停显示二维码）': 'WeChat group (hover for QR code)',
    '下载 MiniBT Desk 绿色版 v1.4.0（约 257 MB，使用系统浏览器下载）': 'Download MiniBT Desk portable v1.4.0 (~257 MB)',
    '下载 MiniBT Desk 绿色版': 'Download MiniBT Desk portable',
    '全局搜索（打开报价页并聚焦搜索框）': 'Global search (open quotes and focus search)',
    '打开运行日志': 'Open logs',
    '全局命令面板（Ctrl/⌘ + P）': 'Command palette (Ctrl/⌘ + P)',
    '关闭页签': 'Close tab',
    '关闭图表': 'Close chart',
    '搜索指标 / 策略 / 合约 / 股票…': 'Search indicators / strategies / symbols…',
    '页面': 'Page',
    '页签': 'Tab',
    '画线': 'Draw',
    '工具箱': 'Toolbox',
    '画线工具': 'Drawing tools',
    '趋势线': 'Trend Line',
    '水平线': 'Horizontal Line',
    '垂直线': 'Vertical Line',
    '射线': 'Ray',
    '趋势射线': 'Trend Ray',
    '延长线': 'Extended Line',
    '平行通道': 'Parallel Channel',
    '价格通道': 'Price Channel',
    '回归趋势': 'Regression Trend',
    '锚定 VWAP': 'Anchored VWAP',
    '成交量分布': 'Volume Profile',
    '仓位': 'Position',
    '多头仓位': 'Long Position',
    '空头仓位': 'Short Position',
    '测量': 'Measure',
    '信息线': 'Info Line',
    '预测': 'Forecast',
    '日期范围': 'Date Range',
    '日期价格范围': 'Date & Price Range',
    '斐波那契回调': 'Fib Retracement',
    '斐波那契扩展': 'Fib Extension',
    '斐波那契通道': 'Fib Channel',
    '江恩扇形': 'Gann Fan',
    '矩形': 'Rectangle',
    '通道': 'Channel',
    '椭圆': 'Ellipse',
    '三角形': 'Triangle',
    '路径': 'Path',
    '折线': 'Polyline',
    '画笔': 'Brush',
    '荧光笔': 'Highlighter',
    '文本': 'Text',
    '笔记': 'Note',
    '标注': 'Callout',
    '评论': 'Comment',
    '价格标签': 'Price Label',
    '锚定文本': 'Anchored Text',
    '箭头标记': 'Arrow Marker',
    'XABCD 形态': 'XABCD Pattern',
    'ABCD 形态': 'ABCD Pattern',
    'Cypher 形态': 'Cypher Pattern',
    'Gartley 形态': 'Gartley Pattern',
    'Bat 形态': 'Bat Pattern',
    'Butterfly 形态': 'Butterfly Pattern',
    'Crab 形态': 'Crab Pattern',
    'Shark 形态': 'Shark Pattern',
    '多段测量': 'Multi Measure',
    '斐波那契时间延伸': 'Fib Time Extension',
    '修正希夫干草叉': 'Modified Schiff Pitchfork',
    '内部干草叉': 'Inside Pitchfork',
    '5-0 形态': '5-0 Pattern',
    'Shark 变体': 'Shark Variant',
    '供需区': 'Supply / Demand Zone',
    '流动性扫单': 'Liquidity Sweep',
    '头肩形态': 'Head & Shoulders',
    '艾略特推动浪': 'Elliott Impulse',
    '艾略特调整浪': 'Elliott Correction',
    '艾略特三角形': 'Elliott Triangle',
    '十字线': 'Crosshair',
    '图表类型': 'Chart Type',
    '指标': 'Indicators',
    '模板': 'Templates',
    '预警': 'Alerts',
    '回放': 'Replay',
    '比较商品': 'Compare',
    '交易账户': 'Trading Account',
    '更多指标': 'More indicators',
    '指标和策略': 'Indicators & Strategies',
    '指标模板': 'Indicator templates',
    '保存指标模板': 'Save indicator template',
    '保存当前指标模板': 'Save current template',
    '我的模板': 'My templates',
    '指标设置': 'Indicator settings',
    '图表设置': 'Chart Settings',
    '图表配置': 'Chart Config',
    '图表颜色': 'Chart Colors',
    '图表模板': 'Chart templates',
    '复制全部': 'Copy all',
    '删除全部': 'Delete all',
    '删除指标': 'Remove indicator',
    '删除策略': 'Remove strategy',
    '删除画线': 'Remove drawings',
    '移除所有': 'Remove all',
    '加载指标失败': 'Failed to load indicator',
    '搜索指标…': 'Search indicators…',
    '搜索结果': 'Search results',
    '没有匹配的指标': 'No matching indicators',
    '添加到图表': 'Add to chart',
    '加到图表': 'Add to chart',
    '只读叠加': 'Read-only overlay',
    '指标详情': 'Indicator details',
    '编辑器': 'Editor',
    '代码': 'Code',
    '终端': 'Terminal',
    '交易 / 编辑器': 'Trade / Editor',
    '交易': 'Trade',
    '账户面板': 'Account Panel',
    '买入': 'Buy',
    '卖出': 'Sell',
    '平仓': 'Close',
    '撤单': 'Cancel order',
    '下单': 'Place order',
    '市价': 'Market',
    '限价': 'Limit',
    '持仓': 'Positions',
    '委托': 'Orders',
    '成交': 'Trades',
    '挂单': 'Open orders',
    '未成交': 'Unfilled',
    '可用': 'Available',
    '资金': 'Balance',
    '权益': 'Equity',
    '盈亏': 'P&L',
    '浮动盈亏': 'Floating P&L',
    '平仓盈亏': 'Realized P&L',
    '手续费': 'Commission',
    '保证金': 'Margin',
    '风险度': 'Risk ratio',
    '周期': 'Interval',
    '1秒': '1s',
    '5秒': '5s',
    '15秒': '15s',
    '30秒': '30s',
    '1分': '1m',
    '3分': '3m',
    '5分': '5m',
    '15分': '15m',
    '30分': '30m',
    '45分': '45m',
    '1时': '1h',
    '2时': '2h',
    '4时': '4h',
    '1天': '1D',
    '2天': '2D',
    '3天': '3D',
    '1周': '1W',
    '1月': '1M',
    '前往': 'Go to',
    '前往数据位置（0%–90%）': 'Go to data position (0%–90%)',
    '前往数据位置': 'Go to data position',
    '切换周期为': 'Switch interval to',
    '切换图表类型': 'Switch chart type',
    '打开图表设置': 'Open chart settings',
    '打开指标设置': 'Open indicator settings',
    '当前品种 / 数据源不支持复权': 'Adjustment not supported for this symbol',
    '不复权': 'None',
    '前复权': 'QFQ',
    '后复权': 'HFQ',
    '复权': 'Adjust',
    '普通': 'Normal',
    '对数': 'Log',
    '实际对数': 'Real log',
    '百分比': 'Percent',
    '普通坐标（线性）': 'Normal (linear)',
    '百分比坐标': 'Percent',
    '对数坐标': 'Log scale',
    '实际对数坐标（OHLC 取对数后按普通坐标显示）': 'Real-log scale (log OHLC, linear axis)',
    '价格复权（不复权 / 前复权 / 后复权）': 'Price adjustment (None / QFQ / HFQ)',
    '复权：仅实时股票图表可用': 'Adjustment is only available for live stock charts',
    'K 线图': 'Candles',
    '美国线': 'Bars',
    '空心 K 线': 'Hollow candles',
    '黑金 K 线': 'Black gold',
    '成交量 K 线': 'Volume candles',
    '折线图': 'Line',
    '带标记折线': 'Line with markers',
    '阶梯线': 'Step line',
    '面积图': 'Area',
    'HLC 面积图': 'HLC area',
    '基线图': 'Baseline',
    '柱状图': 'Columns',
    '最高最低图': 'High-Low',
    '平均 K 线': 'Heikin Ashi',
    '砖形图': 'Renko',
    '卡吉图': 'Kagi',
    '点数图': 'Point & Figure',
    '线断图': 'Line Break',
    '范围图': 'Range',
    '足迹图': 'Footprint',
    '期货登录': 'Futures Login',
    '股票登录': 'Stocks Login',
    '加密行情': 'Crypto Market Data',
    '期货柜台': 'Futures Counter',
    '股票柜台': 'Stocks Counter',
    '连接行情（后台连接，成功后会提示 ✓）': 'Connect market data (background; success will be shown)',
    '关闭（不登录也能继续用离线功能 ✓）': 'Close (offline features remain available without login)',
    '请登录您的天勤期货账号': 'Sign in to your Tianqin futures account',
    '（已连接时再登录 = 切换账户，会重新订阅行情）': '(logging in while connected switches account and resubscribes)',
    '用户名': 'Username',
    '密码': 'Password',
    '手机号 / 邮箱': 'Phone / Email',
    '请输入密码': 'Enter password',
    '显示 / 隐藏密码': 'Show / hide password',
    '记住密码': 'Remember password',
    '记住账号': 'Remember account',
    '期货公司': 'Futures broker',
    '资金账号': 'Trading account ID',
    '交易密码': 'Trading password',
    '实盘登录': 'Live login',
    '交易密码不保存，每次登录都要重新输入': 'Trading password is never saved; enter it on every login',
    '实盘账户说明 / 免责声明': 'Live account notes / disclaimer',
    '实盘必须填写期货公司（如 H宏源期货）': 'Live login requires a futures broker (e.g. H宏源期货)',
    '勾选后记住用户名 / 密码 / 期货公司 / 资金账号（交易密码永不保存）': 'Remember username / password / broker / account ID (never trading password)',
    '启动时自动登录天勤行情（快期模拟；需要先勾选「记住密码」并保存账号密码）；使用实盘账户每次重启会自动取消勾选，实盘账户仍需手动登录': 'Auto-login Tianqin on startup (simulation; requires Remember password); live accounts stay unchecked after restart and require manual login',
    '有字段没填': 'Some fields are missing',
    '交易所': 'Exchange',
    '市场': 'Market',
    '代理': 'Proxy',
    '刷新间隔（秒）': 'Refresh interval (s)',
    '测试连接': 'Test connection',
    '拉一次币安合约清单 + 一条报价（几秒）': 'Fetch Binance instruments + one quote (a few seconds)',
    '币安': 'Binance',
    '欧易 OKX': 'OKX',
    '现货': 'Spot',
    'U 本位永续': 'USDT perpetual',
    '币本位': 'Coin-M',
    '启用': 'Enable',
    '订阅': 'Subscribe',
    '币安公开行情（不需要账号 / API Key，当前只读）。': 'Binance public market data (no account / API key; read-only).',
    '国内期货柜台 CTP（SimNow / 期货公司仿真或实盘）': 'Domestic futures counter CTP (SimNow / broker paper or live)',
    '本版只接行情；行情默认仍走天勤，CTP 作为第二路 ✓': 'Market data only; Tianqin remains primary, CTP is a fallback',
    '股票行情': 'Stock market data',
    '富途 OpenD 网关': 'Futu OpenD gateway',
    '主机': 'Host',
    '端口': 'Port',
    '交易环境': 'Trading environment',
    '交易市场': 'Trading market',
    '模拟盘': 'Paper trading',
    '实盘': 'Live',
    '启动时自动登录': 'Auto-login on startup',
    '未连接': 'Disconnected',
    '已连接': 'Connected',
    '连接': 'Connect',
    '断开': 'Disconnect',
    '重新连接': 'Reconnect',
    '连接失败': 'Connection failed',
    '测试成功': 'Test passed',
    '测试失败': 'Test failed',
    '自选行情': 'Watchlist',
    '自选': 'Watchlist',
    '主力': 'Main contract',
    '主力行情': 'Main contracts',
    '最近打开': 'Recent',
    '本地数据': 'Local data',
    '本地数据（单击预览 / 双击打开本地图表）': 'Local data (click to preview / double-click to open)',
    '分组管理（重命名 / 删除 / 新建）': 'Manage groups (rename / delete / new)',
    '新建分组': 'New group',
    '编辑当前分组的合约': 'Edit symbols in this group',
    '暂无行情数据': 'No market data yet',
    '主力行情由系统自动生成，不需要管理': 'Main contracts are generated automatically',
    '管理自选分组（重命名 / 删除 / 新建）': 'Manage watchlist groups (rename / delete / new)',
    '这个分组没有本地数据。': 'No local data in this group.',
    '这个分组没有在线合约。': 'No online symbols in this group.',
    '还没有最近打开的记录；打开一个图表后会出现在这里。': 'No recently opened items yet; open a chart and it will appear here.',
    '还没有收藏；点自选行右侧的星标即可收藏。': 'No favorites yet; click the star on a watchlist row.',
    '这个分组还是空的；右键行情报价里的合约 →「加入自选」。': 'This group is empty; right-click a symbol in Quotes → Add to Watchlist.',
    '还没有合约；在「行情报价」里右键合约 →「加入自选」': 'No symbols yet; right-click a symbol in Quotes → Add to Watchlist',
    '取消本地收藏': 'Remove from local favorites',
    '加入本地收藏': 'Add to local favorites',
    '加入自选': 'Add to Watchlist',
    '从分组移除': 'Remove from group',
    '未登录': 'Not logged in',
    '未连接行情源 · 离线模式': 'No market source connected · Offline mode',
    '期货已连接 · 天勤优先（CTP 备用）': 'Futures connected · Tianqin primary (CTP fallback)',
    '期货已连接 · 天勤模拟账户': 'Futures connected · Tianqin paper account',
    '柜台已连接 · CTP 行情（只读）': 'Counter connected · CTP market data (read-only)',
    '股票已连接 · 富途行情（账户未登录）': 'Stocks connected · Futu data (account not logged in)',
    '股票已连接 · 富途行情': 'Stocks connected · Futu data',
    '快期模拟': 'KQ Paper',
    '天勤模拟账户': 'Tianqin paper account',
    '股票账户': 'Stock account',
    '合约': 'Symbol',
    '名称': 'Name',
    '最新价': 'Last',
    '涨跌': 'Change',
    '涨跌幅': 'Change %',
    '成交量': 'Volume',
    '成交额': 'Turnover',
    '今开': 'Open',
    '最高': 'High',
    '最低': 'Low',
    '昨收': 'Prev close',
    '买价': 'Bid',
    '卖价': 'Ask',
    '买量': 'Bid vol',
    '卖量': 'Ask vol',
    '持仓量': 'Open interest',
    '最新': 'Last',
    '类型': 'Type',
    '搜索代码或名称...': 'Search symbol or name...',
    '搜索代码 / 名称 / 交易所…': 'Search symbol / name / exchange…',
    '搜索本地数据…': 'Search local data…',
    '搜索在线合约…': 'Search online symbols…',
    '所有市场': 'All markets',
    '期货': 'Futures',
    '股票': 'Stocks',
    '加密货币': 'Crypto',
    '国内期货': 'China futures',
    '外盘期货': 'Global futures',
    '指数': 'Index',
    '期权': 'Options',
    '全部类型': 'All types',
    '全部交易所': 'All exchanges',
    '打开': 'Open',
    '收盘': 'Close',
    '开盘': 'Open',
    '周期切换中…': 'Switching interval…',
    '正在加载行情数据…': 'Loading market data…',
    '正在连接行情…': 'Connecting to market…',
    '正在加载历史数据…': 'Loading history…',
    '行情延迟': 'Market data delayed',
    '行情恢复中…': 'Recovering market data…',
    '休市 / 非交易时段': 'Market closed',
    '行情异常': 'Market data error',
    '行情状态未知': 'Unknown market status',
    '行情恢复后会自动补齐，也可点重试': 'Data will catch up automatically when live, or click Retry',
    '重试': 'Retry',
    '忽略': 'Ignore',
    '忽略这条行情状态提醒': 'Ignore this market status reminder',
    '系统设置': 'System',
    '本地文件': 'Local Files',
    '个性化': 'Personalization',
    '资讯数据源': 'News Sources',
    '告警通道': 'Alert Channels',
    '行情源': 'Market Sources',
    '指标进程': 'Indicator Workers',
    '交易风控': 'Trading Risk',
    '关于': 'About',
    '模拟账户': 'Paper Account',
    'AI 助手': 'AI Assistant',
    'PI 助手': 'PI Assistant',
    '快捷键': 'Shortcuts',
    '应用主题': 'App Theme',
    '主题色': 'Accent Color',
    '主题色透明度': 'Accent opacity',
    '界面缩放': 'UI Zoom',
    '界面语言': 'Language',
    '切换界面语言（当前优先覆盖编辑器核心界面；其余页面逐步迁移 ✓）': 'Switch UI language (editor core covered first; other pages migrating)',
    '中文': '中文',
    '终端输出': 'Terminal Output',
    '程序内输出': 'In-App Log Output',
    '指标选择器默认分组': 'Default indicator group',
    '播放条只显示有报价的合约': 'Ticker: only symbols with quotes',
    '自选默认分组': 'Default watchlist group',
    '保存时自动格式化': 'Format on save',
    'minibt 本地数据': 'minibt local data',
    '导出历史': 'Export history',
    '期货历史长度': 'Futures history length',
    '期货数据长度': 'Futures data length',
    '无限历史能在左加载的总根数（需 ≥ 数据长度；相等 = 无限历史）': 'Max bars loadable to the left (>= data length; equal disables infinite history)',
    '设置获取期货K线数据的长度（根数），越大加载越慢': 'Number of futures bars loaded initially (larger = slower)',
    '图表字体大小': 'Chart font size',
    '鼠标十字线': 'Crosshair style',
    '持仓线': 'Position line',
    '挂单线': 'Order line',
    '指标/策略图表更新频率': 'Indicator / strategy refresh interval',
    'VP / 表格只在新 K 线更新': 'Update VP / tables only on new bars',
    'K 线推送': 'K-line push',
    '鼠标标签颜色': 'Crosshair label color',
    '上涨颜色': 'Up color',
    '下跌颜色': 'Down color',
    '账户初始现金': 'Initial cash',
    '交易手续费用': 'Trading fees',
    '账户权益曲线': 'Equity curve',
    '各品种累计盈亏': 'Cumulative P&L by symbol',
    '各品种统计': 'Per-symbol statistics',
    '重置模拟账户': 'Reset paper account',
    '恢复上次会话': 'Restore last session',
    '打开帮助页面': 'Open help',
    '提供反馈': 'Send feedback',
    '数据目录': 'Data directory',
    '固定手续费用（每手）': 'Fixed fee (per lot)',
    '百分比手续费用（成交额 %）': 'Percentage fee (% of turnover)',
    '默认颜色': 'Default color',
    '蓝色': 'Blue',
    '绿色': 'Green',
    '紫色': 'Purple',
    '橙色': 'Orange',
    '玫红': 'Rose',
    '跟随系统': 'Follow system',
    '石墨深色': 'Graphite Dark',
    '经典深色': 'Classic Dark',
    '浅色': 'Light',
    'Nord': 'Nord',
    'Solarized 暖色': 'Solarized Warm',
    '对象 / 数据': 'Objects / Data',
    '对象树 / 数据窗口': 'Objects / Data',
    '搜索对象（画线 / 指标 / 标记）…': 'Search objects (drawings / indicators / markers)…',
    '画线工具...': 'Drawing tools...',
    '数据窗口': 'Data Window',
    '时间': 'Time',
    '开': 'Open',
    '收': 'Close',
    '量': 'Volume',
    '画线 (': 'Drawings (',
    '持仓线 (': 'Position lines (',
    '挂单线 (': 'Order lines (',
    '预警线 (': 'Alert lines (',
    '指标 (': 'Indicators (',
    '标记 (': 'Markers (',
    '暂无': 'None',
    '(无)': '(none)',
    '格1 · ': 'Cell 1 · ',
    '格': 'Cell ',
    '价格预警': 'Price Alerts',
    '创建预警': 'Create Alert',
    '新预警': 'New Alert',
    '预警列表': 'Alerts',
    '报警方式': 'Notification',
    '弹窗': 'Popup',
    '声音': 'Sound',
    '桌面通知': 'Desktop notification',
    '到期时间': 'Expiry',
    '消息': 'Message',
    '条件': 'Condition',
    '价格': 'Price',
    '上穿': 'Cross above',
    '下穿': 'Cross below',
    '穿过': 'Cross',
    '大于': 'Greater than',
    '小于': 'Less than',
    '确认删除': 'Confirm delete',
    '无法撤销': 'This cannot be undone',
    '知道了': 'Got it',
    '保存成功': 'Saved',
    '保存失败': 'Save failed',
    '操作失败': 'Operation failed',
    '操作成功': 'Done',
    '网络错误': 'Network error',
    '未找到': 'Not found',
    '不支持': 'Not supported',
    '复制成功': 'Copied',
    '已复制': 'Copied',
    '已保存': 'Saved',
    '已删除': 'Deleted',
    '已刷新': 'Refreshed',
    '已断开': 'Disconnected',
    '请稍候…': 'Please wait…',
    '正在处理…': 'Processing…',
    '连接中…': 'Connecting…',
    '回测': 'Backtest',
    '优化': 'Optimize',
    '参数优化': 'Optimize',
    '策略': 'Strategy',
    '策略实验室': 'Strategy Lab',
    '策略回测': 'Strategy Backtest',
    '参数优化结果': 'Optimization Result',
    '非交易时段 / 休市，暂无新行情': 'Market closed / non-trading hours. No new market data.',
    '回测结果': 'Backtest Result',
    '策略管理': 'Strategy Manager',
    '策略实盘': 'Live Strategy',
    '价格到价': 'Price Reached',
    '同时满足（AND）': 'All conditions (AND)',
    '条件关系': 'Condition Logic',
    '附加条件': 'Extra Conditions',
    '+ 添加条件': '+ Add Condition',
    '组合条件（最多 2 条）': 'Combined conditions (max 2)',
    '已有预警': 'Existing Alerts',
    '（还没有预警）': '(No alerts yet)',
    '可多选；全部取消则不主动提醒': 'Multiple allowed; if all are off, no active notification',
    '在图表左侧显示价格线': 'Show alert price line on the left of the chart',
    '预警 · {v1}': 'Alert · {v1}',
    '修改预警 · {v1}': 'Edit Alert · {v1}',
    '指标 key（如 pta_rsi）': 'Indicator key (e.g. pta_rsi)',
    '看多': 'Bullish',
    '看空': 'Bearish',
    '中立': 'Neutral',
    '触发价格': 'Trigger Price',
    '主条件和所有附加条件都满足才触发': 'Trigger only when the main condition and all extra conditions are met',
    '主条件或任一附加条件满足就触发': 'Trigger when the main condition or any extra condition is met',
    '最多添加 2 条附加条件（价格 / 指标线 / 指标信号）': 'Add up to 2 extra conditions (price / indicator line / indicator signal)',
    '到期时间（到时自动失效）': 'Expiry (expires automatically)',
    '1 小时后': 'In 1 hour',
    '1 天后': 'In 1 day',
    '1 周后': 'In 1 week',
    '无到期': 'No expiry',
    '重复触发': 'Repeated trigger',
    '仅触发一次，或冷却后每次满足条件重复触发': 'Trigger once, or repeat after a cooldown whenever conditions are met',
    '仅触发一次': 'Once only',
    '重复触发 · 冷却 1 分钟': 'Repeated trigger · 1 min cooldown',
    '重复触发 · 冷却 5 分钟': 'Repeated trigger · 5 min cooldown',
    '重复触发 · 冷却 15 分钟': 'Repeated trigger · 15 min cooldown',
    '重复触发 · 冷却 1 小时': 'Repeated trigger · 1 hour cooldown',
    '通知通道': 'Notification Channel',
    '桌面': 'Desktop',
    '触发时播放提示音': 'Play a sound when triggered',
    '窗口不在前台时弹出桌面通知': 'Show a desktop notification when the window is in the background',
    '推送到 Ops / 手机通知': 'Push to Ops / mobile notifications',
    '到价提醒内容（可留空）': 'Alert message (optional)',
    '触发时显示的提醒文字': 'Text shown when triggered',
    '触发动作': 'Trigger Action',
    '无操作': 'No Action',
    '买': 'Buy',
    '卖': 'Sell',
    '平': 'Close',
    '只提醒，不下单': 'Notify only, no order',
    '到价后询问是否「{v1}」': 'Ask whether to "{v1}" when the price is reached',
    '触发后下单的手数': 'Order quantity when triggered',
    '预警线': 'Alert Line',
    '在图表上画一条预警价格线（文字显示在左侧）': 'Draw an alert price line on the chart (label shown on the left)',
    '修改': 'Modify',
    '创建': 'Create',
    '等待': 'Waiting',
    '已暂停': 'Paused',
    '已触发': 'Triggered',
    '删除这条预警': 'Delete this alert',
    '修改这条价格预警': 'Edit this price alert',
    '创建这条价格预警': 'Create this price alert',
    '附加条件类型': 'Extra condition type',
    '指标线': 'Indicator line',
    '公式': 'Formula',
    '条件 {v1}': 'Condition {v1}',
    '标签（可选）': 'Label (optional)',
    '指标 key': 'Indicator key',
    '指标线 key（如 MA20）': 'Indicator line key (e.g. MA20)',
    '名称（可选）': 'Name (optional)',
    '阈值': 'Threshold',
    '移除这条附加条件': 'Remove this extra condition',
    '约 {v1} 分钟后': 'in about {v1} min',
    '重复触发 · 冷却 {v1} 分钟': 'Repeated trigger · cooldown {v1} min',
    '关闭（不创建）': 'Close (without creating)',
    '主连': 'Continuous',
    'U本位永续': 'USDT Perpetual',
    '加密现货': 'Crypto Spot',
    '全球': 'Global',
    '全球指数': 'Global Index',
    '外汇': 'Forex',
    '商品期货': 'Commodities',
    '国债收益率': 'Treasury Yield',
    '加密': 'Crypto',
    '外汇现货（实时）': 'FX Spot (Live)',
    'MT5（券商）': 'MT5 (Broker)',
    'IB（盈透）': 'IB (Interactive Brokers)',
    '基金': 'ETF',
};

// ------------------------------------------------- Phase 0：页面词典 + 模板翻译
/** 页面级中文→英文词典：key 支持 `{0}` / `{name}` 占位符（按整串锚定匹配） */
export type UiEnDict = Record<string, string>;

interface SharedUiBundles {
    /** 页面词典列表（后注册的优先级更高；查找时倒序） */
    __deskUiEnBundles?: UiEnDict[];
    /** 每次注册/注销自增 → 模板缓存失效 */
    __deskUiEnVersion?: number;
    /** DOM 层提供的重扫入口（懒加载词典到达后立即补翻当前页面） */
    __deskUiI18nRefresh?: () => void;
    /** DOM 层的 translateUiText（给 chart-text-i18n 等轻量模块用，不重复打包词典） */
    __deskUiI18nTranslate?: (text: string) => string;
}

function sharedBundles(): SharedUiBundles {
    return globalThis as unknown as SharedUiBundles;
}

function pageDictList(): UiEnDict[] {
    const root = sharedBundles();
    if (!Array.isArray(root.__deskUiEnBundles)) root.__deskUiEnBundles = [];
    return root.__deskUiEnBundles;
}

function bumpBundleVersion(): void {
    const root = sharedBundles();
    root.__deskUiEnVersion = (Number(root.__deskUiEnVersion) || 0) + 1;
    templateCache = null;
}

/**
 * 注册一个页面级中文→英文词典（懒加载页面加载后调用）✓
 *
 * 页面词典按页面分片打包，不塞进 desk.js（避免公共包膨胀）；
 * 懒加载 bundle 请优先用 `ui-i18n-client.ts` 的 `registerUiEnBundle`（不重复打包本文件）。
 * 返回取消注册函数（测试 / 热重载用）。
 */
export function registerI18nBundle(dict: UiEnDict): () => void {
    if (!dict || typeof dict !== 'object') return () => { /* noop */ };
    const list = pageDictList();
    list.push(dict);
    bumpBundleVersion();
    // 词典晚于 DOM 挂载到达 → 立即补翻当前页面
    try { sharedBundles().__deskUiI18nRefresh?.(); } catch { /* ignore */ }
    return () => {
        const at = list.indexOf(dict);
        if (at >= 0) list.splice(at, 1);
        bumpBundleVersion();
        try { sharedBundles().__deskUiI18nRefresh?.(); } catch { /* ignore */ }
    };
}

/** 模板单条匹配的最大文本长度（超长正文不套模板，避免误伤） */
const TEMPLATE_MAX_LENGTH = 300;

interface TemplateRule {
    re: RegExp;
    names: string[];
    en: string;
    /** 模板中的字面量字符数（不含占位符）；全局按它降序匹配，避免通用模板抢占 ✓ */
    literal: number;
}

let templateCache: TemplateRule[] | null = null;
let templateCacheKey = '';

function escapeRegExp(text: string): string {
    return text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

function compileTemplate(source: string, en: string): TemplateRule | null {
    const names: string[] = [];
    let pattern = '^';
    let last = 0;
    let found = false;
    let literal = 0;
    const placeholder = /\{(\w+)\}/g;
    let match: RegExpExecArray | null;
    while ((match = placeholder.exec(source))) {
        found = true;
        const text = source.slice(last, match.index);
        literal += text.length;
        pattern += escapeRegExp(text);
        pattern += '(.+?)';
        names.push(match[1]);
        last = match.index + match[0].length;
    }
    if (!found) return null;
    const tail = source.slice(last);
    literal += tail.length;
    pattern += `${escapeRegExp(tail)}$`;
    try {
        return { re: new RegExp(pattern), names, en: String(en), literal };
    } catch { return null; }
}

function templateRules(): TemplateRule[] {
    const bundles = pageDictList();
    const key = `${Number(sharedBundles().__deskUiEnVersion) || 0}:${bundles.length}`;
    if (templateCache && templateCacheKey === key) return templateCache;
    const rules: TemplateRule[] = [];
    const seen = new Set<string>();
    const add = (dict: UiEnDict): void => {
        for (const source of Object.keys(dict)) {
            if (seen.has(source) || !/\{\w+\}/.test(source)) continue;
            const rule = compileTemplate(source, dict[source]);
            if (rule) { rules.push(rule); seen.add(source); }
        }
    };
    // 页面词典优先（新注册的在前）→ 再全局 UI_EN
    for (let i = bundles.length - 1; i >= 0; i -= 1) add(bundles[i]);
    add(UI_EN);
    // ★ 跨词典也按字面量多少从具体到通用排序：否则后加载词典里的
    //   通用模板（如 `买{v1}`）会抢走别的词典里更具体的模板
    //   （如 `买入 {v1} {v2} @ {v3} 限价`）→ 英文出现「Bid 入 1 … 限价」✗
    rules.sort((a, b) => (b.literal - a.literal)
        || (b.names.length - a.names.length));
    templateCache = rules;
    templateCacheKey = key;
    return rules;
}

/**
 * 带占位符的模板翻译（`{0}` / `{name}`）✓
 *
 * - 整串锚定匹配（^…$），字面量部分按原文精确匹配；
 * - 译文可以按英文语序换序引用占位符（如 `已从「{0}」移除 {1}` → `Removed {1} from "{0}"`）；
 * - 超过 TEMPLATE_MAX_LENGTH 的长文本不匹配，避免误伤正文；
 * - 未命中返回 null（交给后续 PATTERNS / 原样返回）。
 */
export function translateTemplate(text: string): string | null {
    return translateTemplateAt(text, 0);
}

function translateTemplateAt(text: string, depth: number): string | null {
    const source = String(text ?? '').trim();
    if (!source || source.length > TEMPLATE_MAX_LENGTH) return null;
    for (const rule of templateRules()) {
        const match = source.match(rule.re);
        if (!match) continue;
        const values: Record<string, string> = {};
        for (let i = 0; i < rule.names.length; i += 1) {
            const name = rule.names[i];
            if (!Object.prototype.hasOwnProperty.call(values, name)) {
                values[name] = translateCapturedValue(
                    String(match[i + 1] ?? ''), depth);
            }
        }
        return rule.en.replace(/\{(\w+)\}/g, (whole, name: string) => (
            Object.prototype.hasOwnProperty.call(values, name)
                ? values[name] : whole));
    }
    return null;
}

/** 动态文案正则翻译（覆盖常见带数字 / 时间的提示） */
const PATTERNS: Array<{
    re: RegExp;
    en: (match: RegExpMatchArray) => string;
}> = [
    {
        re: /^(\d+(?:\.\d+)?)\s*秒后自动关闭$/,
        en: (m) => `Auto-close in ${m[1]}s`,
    },
    {
        re: /^(.*?)\s*·\s*(\d+)\s*秒后自动关闭$/,
        en: (m) => `${translateUiBase(m[1])} · Auto-close in ${m[2]}s`,
    },
    {
        re: /^行情已\s*(\d+)\s*秒无更新（交易时段内，可能是数据源延迟 \/ 断线）$/,
        en: (m) => `No market update for ${m[1]}s (market open; possible feed delay / disconnect)`,
    },
    {
        re: /^行情已\s*(\d+)\s*秒无更新（未识别交易时段，可能是休市或数据延迟）$/,
        en: (m) => `No market update for ${m[1]}s (unknown session; market closed or feed delay)`,
    },
    {
        re: /^行情已\s*(\d+)\s*秒无更新（休市 \/ 断线？）$/,
        en: (m) => `No market update for ${m[1]}s (market closed / disconnected?)`,
    },
    {
        re: /^已收盘（([^）]+)），下一交易时段 ([^ ]+) 开盘，暂无新行情$/,
        en: (m) => `Market closed (${m[1]}). Next session opens ${m[2]}. No new market data yet.`,
    },
    {
        re: /^已收盘（([^）]+)），暂无新行情$/,
        en: (m) => `Market closed (${m[1]}). No new market data yet.`,
    },
    {
        re: /^午间休市（([^）]+)），下一交易时段 ([^ ]+) 开盘，暂无新行情$/,
        en: (m) => `Lunch break (${m[1]}). Next session opens ${m[2]}. No new market data yet.`,
    },
    {
        re: /^周末休市（最后收盘 ([^）]+)），下一交易时段 ([^ ]+) 开盘，暂无新行情$/,
        en: (m) => `Weekend market closed (last close ${m[1]}). Next session opens ${m[2]}. No new market data yet.`,
    },
    {
        re: /^(\d+)\s*行$/,
        en: (m) => `${m[1]} rows`,
    },
    {
        re: /^(\d+)\s*个合约$/,
        en: (m) => `${m[1]} symbols`,
    },
    {
        re: /^(\d+)\s*\/\s*(\d+)\s*个合约$/,
        en: (m) => `${m[1]} / ${m[2]} symbols`,
    },
    {
        re: /^(\d+)\s*秒$/,
        en: (m) => `${m[1]}s`,
    },
    {
        re: /^(\d+)\s*分$/,
        en: (m) => `${m[1]}m`,
    },
    {
        re: /^(\d+)\s*时$/,
        en: (m) => `${m[1]}h`,
    },
    {
        re: /^(\d+)\s*天$/,
        en: (m) => `${m[1]}D`,
    },
    {
        re: /^(\d+)\s*周$/,
        en: (m) => `${m[1]}W`,
    },
    {
        re: /^(\d+)\s*月$/,
        en: (m) => `${m[1]}M`,
    },
];

/**
 * 查词：页面词典（后注册优先）→ UI_EN → I18N_DICTS.en
 * 返回 null 表示未命中（注意英文译文可能为空串，不能用 falsy 判断）。
 */
function lookupDict(text: string): string | null {
    const bundles = pageDictList();
    for (let i = bundles.length - 1; i >= 0; i -= 1) {
        if (Object.prototype.hasOwnProperty.call(bundles[i], text)) {
            return bundles[i][text];
        }
    }
    if (Object.prototype.hasOwnProperty.call(UI_EN, text)) return UI_EN[text];
    if (Object.prototype.hasOwnProperty.call(I18N_DICTS.en, text)) {
        return I18N_DICTS.en[text];
    }
    return null;
}

function translateUiBase(text: string): string {
    const hit = lookupDict(text);
    return hit !== null ? hit : text;
}

function preserveSpace(original: string, translated: string): string {
    const lead = original.match(/^\s*/)?.[0] || '';
    const tail = original.match(/\s*$/)?.[0] || '';
    return `${lead}${translated}${tail}`;
}

function translateExact(text: string): string | null {
    const hit = lookupDict(text);
    if (hit !== null) return hit;
    // 带冒号 / 省略号 / ✓ 的标签回退到去掉尾缀后的词条
    const variants = [text.replace(/[：:]\s*$/, ''), text.replace(/\s*✓$/, '')];
    for (const variant of variants) {
        if (variant !== text) {
            const translated = lookupDict(variant);
            if (translated !== null) {
                return `${translated}${text.endsWith('✓') ? ' ✓' : ':'}`;
            }
        }
    }
    return null;
}

/**
 * 模板占位符捕获到的片段（如按钮词 / 状态词 / 规则名）如果本身是已知 UI 词条，
 * 也一并翻译，避免英文句子里夹带中文片段 ✓
 * 只做精确词条匹配（及 `+` / ` · ` 分隔的组合词），不递归模板，避免死循环。
 */
function translateCapturedValue(raw: string, depth = 0): string {
    if (!raw || !/[\u4e00-\u9fff]/.test(raw)) return raw;
    const lead = raw.match(/^\s*/)?.[0] || '';
    const tail = raw.match(/\s*$/)?.[0] || '';
    const core = raw.trim();
    if (!core) return raw;
    const exact = translateExact(core);
    if (exact !== null) return `${lead}${exact}${tail}`;
    // Phase 9：后端消息常把嵌套原因（如风控拒单原因）作为参数拼进外层模板；
    // 捕获片段本身命中模板词典时再翻一层（最多 1 层，避免递归死循环）✓
    if (depth < 1) {
        const nested = translateTemplateAt(core, depth + 1);
        if (nested !== null) return `${lead}${nested}${tail}`;
    }
    const translateSimple = (part: string): string => {
        const trimmed = part.trim();
        if (!trimmed) return part;
        const hit = translateExact(trimmed);
        if (hit !== null) return hit;
        if (trimmed.includes('+')) {
            return trimmed.split('+')
                .map((item) => translateExact(item.trim()) ?? item)
                .join('+');
        }
        return part;
    };
    if (core.includes(' · ')) {
        const parts = core.split(' · ').map(translateSimple);
        return `${lead}${parts.join(' · ')}${tail}`;
    }
    return `${lead}${translateSimple(core)}${tail}`;
}

/**
 * 把一段 UI 文本翻译成当前语言（只在 en 时修改，zh 原样返回）✓
 * - 精确短语（页面词典 → UI_EN → I18N_DICTS.en）优先；
 * - 带占位符的动态句走模板词典（translateTemplate）；
 * - 动态模式（倒计时 / 行情停更 / 行数 / 周期）走 PATTERNS；
 * - 其余保持原文（不猜语义，避免破坏用户数据 / 代码）。
 */
export function translateUiText(text: string): string {
    const source = String(text ?? '');
    if (getAppLanguage() !== 'en' || !source) return source;
    if (!/[\u4e00-\u9fff]/.test(source)) return source;
    const lead = source.match(/^\s*/)?.[0] || '';
    const tail = source.match(/\s*$/)?.[0] || '';
    const core = source.trim();
    if (!core) return source;
    const exact = translateExact(core);
    if (exact !== null) return `${lead}${exact}${tail}`;
    const templated = translateTemplate(core);
    if (templated !== null) return `${lead}${templated}${tail}`;
    // 多行模板 / 带缩进的 HTML 文本：源码里的换行与缩进不影响查词 ✓
    const compact = core.replace(/\s+/g, ' ');
    if (compact !== core) {
        const compactExact = translateExact(compact);
        if (compactExact !== null) return `${lead}${compactExact}${tail}`;
        const compactTemplate = translateTemplate(compact);
        if (compactTemplate !== null) return `${lead}${compactTemplate}${tail}`;
    }
    for (const rule of PATTERNS) {
        const match = core.match(rule.re);
        if (match) return `${lead}${rule.en(match)}${tail}`;
    }
    return source;
}

// ---------------------------------------------------------------- DOM 翻译层
interface TextRecord {
    zh: string;
    en: string;
}

interface AttrRecord {
    zh: string;
    en: string;
}

const textRecords = new WeakMap<object, TextRecord>();
const attrRecords = new WeakMap<object, Record<string, AttrRecord>>();

const SKIP_SELECTOR = [
    '.cm-editor', '.cm-content', '.cm-tooltip', '.xterm', '.desk-editor-host',
    '.desk-pi-bubble', '.desk-pi-markdown', '.desk-pi-message',
    // PI 对话：模型 / 用户 / 工具输出正文与预览、文件列表、排队消息、附件路径
    '.desk-pi-msg-body', '.desk-pi-fold-body', '.desk-pi-fold-preview',
    '.desk-pi-files-body', '.desk-pi-files-changed', '.desk-pi-queue-text',
    '.desk-pi-queue-files',
    // 资讯中心 / 标的资讯：新闻标题、正文、日历事件与外部数据容器
    '.desk-info-row', '.desk-info-news .news-row',
    '.event-when', '.event-text', '.event-source',
    '.desk-event-detail .event-detail-title',
    '.desk-event-detail .event-detail-meta',
    '.desk-event-detail .event-detail-body',
    '.pylc-news-title', '.pylc-news-meta', '.pylc-news-summary',
    '.pylc-text', '.pylc-quote-name', '.pylc-quote-code',
    'pre', 'code', 'textarea', '[contenteditable="true"]',
    '[data-i18n-skip="1"]',
].join(',');

const TRANSLATE_ATTRS = ['title', 'placeholder', 'aria-label', 'alt'];

function skipElement(el: Element | null): boolean {
    if (!el) return false;
    try {
        // 显式逃生口：跳过容器里的 UI 控件（如代码块「复制」按钮）仍可翻译
        if (typeof el.closest === 'function'
            && el.closest('[data-i18n-translate="1"]')) return false;
        // 自身或任一祖先在跳过列表里（`[data-i18n-skip="1"]` 容器内的用户数据都不翻）
        if (typeof el.closest === 'function') return !!el.closest(SKIP_SELECTOR);
        if (typeof el.matches === 'function') return el.matches(SKIP_SELECTOR);
    } catch { /* ignore */ }
    return false;
}

/** 测试 / 外部查询用：该元素（或祖先）是否跳过翻译 */
export function isI18nSkipped(el: Element | null): boolean {
    return skipElement(el);
}

function translateTextNode(node: Text): void {
    const parent = node.parentElement;
    if (skipElement(parent)) return;
    const current = String(node.nodeValue ?? '');
    const record = textRecords.get(node);
    if (getAppLanguage() !== 'en') {
        if (record && current === record.en) {
            try { node.nodeValue = record.zh; } catch { /* ignore */ }
        }
        return;
    }
    if (record && current === record.en) return;
    const source = record && current === record.zh ? record.zh : current;
    const translated = translateUiText(source);
    if (translated !== source) {
        textRecords.set(node, { zh: source, en: translated });
        try { node.nodeValue = translated; } catch { /* ignore */ }
    } else if (record && current === record.en) {
        return;
    } else if (record) {
        textRecords.delete(node);
    }
}

function translateAttr(el: Element, name: string): void {
    if (skipElement(el)) return;
    let value = '';
    try { value = String(el.getAttribute(name) ?? ''); } catch { return; }
    if (!value) return;
    const all = attrRecords.get(el) || {};
    const record = all[name];
    if (getAppLanguage() !== 'en') {
        if (record && value === record.en) {
            try { el.setAttribute(name, record.zh); } catch { /* ignore */ }
        }
        return;
    }
    if (record && value === record.en) return;
    const source = record && value === record.zh ? record.zh : value;
    const translated = translateUiText(source);
    if (translated !== source) {
        all[name] = { zh: source, en: translated };
        attrRecords.set(el, all);
        try { el.setAttribute(name, translated); } catch { /* ignore */ }
    } else if (record) {
        delete all[name];
    }
}

function translateNode(node: Node): void {
    try {
        if (node.nodeType === 3) {
            translateTextNode(node as Text);
            return;
        }
        if (node.nodeType !== 1) return;
        const el = node as Element;
        if (skipElement(el)) return;
        for (const name of TRANSLATE_ATTRS) {
            if (el.hasAttribute(name)) translateAttr(el, name);
        }
        let child = node.firstChild;
        while (child) {
            translateNode(child);
            child = child.nextSibling;
        }
    } catch { /* non-DOM stub / detached node */ }
}

let domObserver: MutationObserver | null = null;
let domRoot: Node | null = null;

/** 重新扫描整棵 DOM（初始 / 切换语言时调用）✓ */
export function refreshDomLanguage(root?: Node | null): void {
    const target = root || domRoot
        || (typeof document !== 'undefined' ? document.body : null);
    if (!target) return;
    domRoot = target;
    translateNode(target);
}

/** 把刷新/翻译入口挂到 globalThis（懒加载词典、图表 Canvas 文字模块用）✓ */
function bindUiI18nGlobals(): void {
    try {
        const root = sharedBundles();
        root.__deskUiI18nRefresh = () => refreshDomLanguage();
        root.__deskUiI18nTranslate = translateUiText;
    } catch { /* ignore */ }
}

/** 安装 DOM 翻译 observer（桌面壳只调一次；懒加载页面自动覆盖 ✓） */
export function installDomI18n(): void {
    if (typeof document === 'undefined') return;
    const target = document.body;
    if (!target) return;
    bindUiI18nGlobals();
    domRoot = target;
    refreshDomLanguage(target);
    if (domObserver || typeof MutationObserver === 'undefined') return;
    try {
        domObserver = new MutationObserver((records) => {
            for (const record of records) {
                if (record.type === 'childList') {
                    for (const added of Array.from(record.addedNodes || [])) {
                        translateNode(added);
                    }
                } else if (record.type === 'characterData') {
                    translateNode(record.target);
                } else if (record.type === 'attributes' && record.attributeName) {
                    translateAttr(record.target as Element,
                        record.attributeName);
                }
            }
        });
        domObserver.observe(target, {
            childList: true, subtree: true, characterData: true,
            attributes: true,
            attributeFilter: TRANSLATE_ATTRS,
        });
    } catch { /* old webview / stub */ }
}

export function disconnectDomI18n(): void {
    try { domObserver?.disconnect(); } catch { /* ignore */ }
    domObserver = null;
    domRoot = null;
}

bindUiI18nGlobals();

export { preserveSpace };
