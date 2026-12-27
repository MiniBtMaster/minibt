/**
 * 应用外壳（app.ts：顶栏 / 菜单 / 状态栏 / 命令面板 / 全局 toast / 确认框 / 弹窗）
 * 中→英 UI 词典（Phase 2）✓
 *
 * 静态 DOM 文本与 title/aria-label 走 DOM 翻译层；动态拼接用 `appT()` 先翻译。
 * 控制台日志（`[desk]` / `[工作区]` 前缀）属于日志正文，不翻译。
 *
 * 词典本体已拆到懒加载包 `desk-app-en.js`（仅英文界面启动时预拉 ✓）；
 * 加载后写入共享全局 `__deskLazyEnDicts.app` 供 `appT` 查表。
 */
import { getAppLanguage } from '../app-language';
import { getLazyEnDict } from './en-dict-global';

export const APP_EN: Record<string, string> = {
    // ---------------------------------------------------------------- 顶栏 / 菜单
    '首页': 'Home',
    '已复制错误信息': 'Error copied',
    '新建页面': 'New Page',
    '行情报价': 'Quotes',
    '实时图表': 'Realtime Chart',
    '实时图表（看盘窗口）': 'Realtime Chart (chart window)',
    '实时图表（空白看盘）': 'Realtime Chart (blank)',
    '本地图表': 'Local Chart',
    '本地图表（minibt 内置数据 / CSV）': 'Local Chart (minibt built-in data / CSV)',
    '回放实验室': 'Replay Lab',
    '本地图表回放': 'Local Chart Replay',
    '指标和策略': 'Indicators & Strategies',
    '指标和策略（TradingView 指标库）': 'Indicators & Strategies (TradingView library)',
    '策略实验室': 'Strategy Lab',
    '策略实验室（因子 / 过拟合 / 参数扫描）': 'Strategy Lab (factors / overfitting / parameter scan)',
    '策略研究': 'Strategy Research',
    '数据管理': 'Data Management',
    '数据平台': 'Data Platform',
    '平台 / 运维': 'Platform / Ops',
    '筛选器': 'Screener',
    '筛选器（报价字段条件筛选）': 'Screener (quote field filters)',
    '预警中心': 'Alert Center',
    '预警中心（历史告警 / 搜索）': 'Alert Center (history / search)',
    '告警中心': 'Alert Log',
    '告警中心（历史告警 / 搜索）': 'Alert Log (history / search)',
    '交易工作台': 'Trading Workbench',
    '定时任务': 'Scheduled Tasks',
    '定时任务（工具 / AI / 内置）': 'Scheduled Tasks (tools / AI / built-in)',
    '运行日志': 'Run Logs',
    '后台日志': 'Backend log',
    '设置': 'Settings',
    '图表设置': 'Chart Settings',
    '保存布局…': 'Save Layout…',
    '保存当前布局': 'Save Current Layout',
    '切换 / 重新登录期货账户…': 'Switch / log in to futures account…',
    '登录期货账户（天勤）…': 'Log in to futures account (Tianqin)…',
    '本地模拟账户…': 'Local Simulated Account…',
    '编译策略': 'Compile Strategy',
    '回测': 'Backtest',
    '优化': 'Optimize',
    '停止策略': 'Stop Strategy',
    '策略实盘': 'Live Strategy',
    '期货登录': 'Futures Login',
    '股票连接': 'Stocks Connection',
    '加密行情': 'Crypto Market Data',
    '期货柜台（CTP）': 'Futures Counter (CTP)',
    '股票柜台（XTP）': 'Stocks Counter (XTP)',
    '天勤（模拟 / 实盘）': 'Tianqin (simulated / live)',
    '富途 OpenD': 'Futu OpenD',
    '币安 / 欧易 / Bybit（只看盘）': 'Binance / OKX / Bybit (market data only)',
    'SimNow / 期货公司 · 只读行情': 'SimNow / futures broker · read-only market data',
    '中泰 XTP · 只做交易': 'Zhongtai XTP · trading only',
    '官网': 'Website',
    '帮助': 'Help',
    '关于 minibt desk': 'About minibt desk',
    'AI 助手': 'AI Assistant',
    'PI 助手': 'PI Assistant',
    'PI 助手（对话 / 编辑代码）': 'PI Assistant (chat / edit code)',
    'AI 悬浮窗（对话 / 快捷键 F1）': 'AI Float (chat / F1 shortcut)',
    '打开帮助': 'Open Help',
    '打开导出文件夹': 'Open Export Folder',
    '最近导出（点一条打开）': 'Recent exports (click one to open)',
    '清空导出历史（文件保留）': 'Clear export history (files kept)',
    '还没有导出过文件': 'No exported files yet',
    '暂无导出文件': 'No exported files yet',
    'GitHub Star（可选）': 'GitHub Star (optional)',
    '关闭提醒': 'Dismiss Notice',
    '打开首页': 'Open Home',
    '关闭': 'Close',
    '取消': 'Cancel',
    '确定': 'OK',
    '知道了': 'Got it',
    '选择策略': 'Choose Strategy',
    '选一个加到图表：': 'Choose one to add to the chart:',
    '在图表上使用（当前图表）': 'Use on Chart (current chart)',
    '在新标签页打开': 'Open in New Tab',
    '切换到实时图表': 'Switch to Realtime Chart',
    '切换到本地图表': 'Switch to Local Chart',

    // ---------------------------------------------------------------- 顶栏按钮提示
    '新建图表类型': 'New chart type',
    '搜索合约 / 双击看盘': 'Search contracts / double-click to open',
    '空格搜索合约': 'Press Space to search contracts',
    '按 空格 搜索合约，或点「商品搜索」':
        'Press Space to search contracts, or click "Symbol Search"',
    '切换自选 / 分组': 'Switch watchlist / group',
    '自选 / 分组合约': 'Watchlist / group contracts',
    '打开设置': 'Open Settings',
    '打开回放实验室': 'Open Replay Lab',
    '打开预警中心': 'Open Alert Center',
    '刷新页面': 'Refresh page',
    '刷新 / 重载': 'Refresh / Reload',
    '关闭当前页签': 'Close current tab',
    '关闭其它页签': 'Close other tabs',
    '下载 MiniBT Desk 绿色版 v1.4.0（约 257 MB，使用系统浏览器下载）':
        'Download MiniBT Desk portable v1.4.0 (about 257 MB, opens in system browser)',

    // ---------------------------------------------------------------- 命令面板
    '编辑器：在 VS Code 中打开当前文件': 'Editor: Open Current File in VS Code',
    '定位到当前行列（Ctrl+Alt+O）': 'Jump to current line / column (Ctrl+Alt+O)',
    '编辑器：问题列表（诊断）': 'Editor: Problems (Diagnostics)',
    '编辑器：快速修复（Quick Fix）': 'Editor: Quick Fix',
    '先打开一个编辑器页签 / 文件': 'Open an editor tab / file first',
    'CSV / 回放': 'CSV / Replay',
    '指标进程状态': 'Indicator Worker Status',
    '重启指标进程池': 'Restart Indicator Worker Pool',
    '复制当前本地图表页': 'Duplicate Current Local Chart',
    '只有本地图表页可以复制': 'Only local chart pages can be duplicated',
    '同布局 + 同数据，不带策略': 'Same layout + data, without strategy',
    '图表工作台': 'Chart Workspace',
    '当前打开的图表': 'Currently open charts',
    '图表：跳转到日期…': 'Chart: Go to Date…',
    '定位到指定时间（Alt+G）': 'Jump to a specific time (Alt+G)',
    '图表：跳转到区间…': 'Chart: Go to Range…',
    '定位到起止时间区间': 'Jump to a start / end time range',
    '图表：跳到最新': 'Chart: Jump to Latest',
    '显示最新 K 线（Alt+L）': 'Show latest candlesticks (Alt+L)',
    '图表：重置视图': 'Chart: Reset View',
    '恢复默认缩放': 'Restore default zoom',
    '图表：切换自动缩放': 'Chart: Toggle Auto Scale',
    '价格轴自动缩放开 / 关': 'Toggle price axis auto scale on / off',
    '图表：导出当前窗口 CSV': 'Chart: Export Current Window CSV',
    '图表：导出当前窗口 JSON': 'Chart: Export Current Window JSON',
    '图表：导出当前窗口 Parquet': 'Chart: Export Current Window Parquet',
    'K 线 + 指标列': 'Candlesticks + indicator columns',
    'TradingView 指标库': 'TradingView indicator library',
    '标的资讯': 'Symbol Info',
    '当前合约 / 个股资料（多布局可切换）': 'Current contract / stock info (switchable across layouts)',
    '资讯中心': 'News Center',
    '资讯中心（快讯 / 要闻 / 财经日历）': 'News Center (flash / headlines / economic calendar)',
    '快讯 / 要闻 / 财经日历': 'Flash news / headlines / economic calendar',
    '因子 / 过拟合 / 参数扫描 / 流水线': 'Factors / overfitting / parameter scan / pipeline',
    '报价字段条件筛选 / 自选 / 导出': 'Filter by quote fields / watchlist / export',
    '全局价格预警': 'Global price alerts',
    '每 N 秒 / 每天 HH:MM / 前置任务': 'Every N seconds / daily HH:MM / prerequisite task',
    '历史告警 / 时间轴 / 搜索': 'Alert history / timeline / search',
    '本地文件 / 图表 / 个性化': 'Local files / charts / personalization',
    '模块管理': 'Module Manager',
    '个人包面板 / 命令 / 热重载': 'Personal package panels / commands / hot reload',
    '模块管理（个人包声明式模块）': 'Module Manager (personal package declarative modules)',
    '模块命令': 'Module Commands',
    '模块面板': 'Module Panels',
    '模块面板：{label}': 'Module panel: {label}',
    '模块：{label}': 'Module: {label}',
    '打开 {label}': 'Open {label}',
    '↑↓ 选择 · Enter 确认 · Esc 关闭': '↑↓ select · Enter confirm · Esc close',
    '没有匹配的命令': 'No matching commands',
    '输入命令名称…': 'Type a command name…',

    // ---------------------------------------------------------------- 登录 / 模块 / 面板提示
    'XTP 交易已连接（重新连接…）': 'XTP trading connected (reconnecting…)',
    '加密行情已连接（重新连接…）': 'Crypto market data connected (reconnecting…)',
    '期货柜台已连接（重新连接…）': 'Futures counter connected (reconnecting…)',
    '股票已连接（重新连接…）': 'Stocks connected (reconnecting…)',
    '将断开当前账户并重新订阅，确认？':
        'Disconnect the current account and resubscribe?',
    '同一组账户不会重连；换账户后图表会自动补齐数据':
        'The same account set will not reconnect; charts refill data after switching accounts',
    '已提交模块命令：{command}': 'Submitted module command: {command}',
    '已提交：{command}，等待响应…': 'Submitted: {command}, waiting for response…',
    '已收到模块更新 / 刷新 ✓': 'Module update / refresh received ✓',
    '已请求刷新模块列表': 'Requested module list refresh',
    '模块命令缺少 command': 'Module command is missing command',
    '模块命令「{label}」不在安全白名单，确定执行？':
        'Module command "{label}" is not in the safety allowlist. Execute anyway?',
    '模块面板不存在': 'Module panel does not exist',
    '模块面板不存在：{panelId}': 'Module panel does not exist: {panelId}',
    '模块面板已停用或移除': 'Module panel is disabled or removed',
    '模块面板打开失败：{error}': 'Failed to open module panel: {error}',
    '加载错误：{error}': 'Load error: {error}',
    '来源 {source}': 'Source {source}',
    '权限 {permissions}': 'Permissions {permissions}',
    '副作用 {effects}': 'Side effects {effects}',
    '默认': 'Default',
    '无': 'None',
    '来源': 'Source',
    '权限': 'Permissions',
    '副作用': 'Side effects',
    '查看原始码（只读）': 'View Source (read-only)',
    '重载': 'Reload',
    '热重载': 'Hot Reload',
    '停用': 'Disable',
    '启用': 'Enable',
    '内置': 'Built-in',
    '刷新': 'Refresh',
    '打开': 'Open',
    '还没有声明式模块：在个人包 manifest.ui 里声明 panels / commands 后安装或重载':
        'No declarative modules yet: declare panels / commands in your personal package manifest.ui, then install or reload',
    '面板 {panels} · 命令 {commands}': 'Panels {panels} · Commands {commands}',
    '正在加载策略实验室…': 'Loading Strategy Lab…',
    '正在抓取页面…': 'Capturing page…',
    '找不到原本地图表编辑器': 'Cannot find the original chart editor',
    '抓取失败': 'Capture failed',
    '页面资源加载失败：{error}': 'Page asset load failed: {error}',
    '浮层资源加载失败：{error}': 'Overlay asset load failed: {error}',
    '实时图表组件加载失败：{error}': 'Realtime chart component load failed: {error}',
    '本地图表组件加载失败：{error}': 'Local chart component load failed: {error}',
    '实时图表组件尚未加载': 'Realtime chart component not loaded yet',
    '本地图表组件尚未加载': 'Local chart component not loaded yet',
    '策略实验室加载失败：{error}': 'Strategy Lab load failed: {error}',
    '策略页面加载失败：{error}': 'Strategy page load failed: {error}',
    '策略文件路径为空': 'Strategy file path is empty',
    '网页加载失败：{reason}': 'Web page load failed: {reason}',
    '这个页面抓不下来（{reason}）—— 点右上角「系统浏览器」打开':
        'This page could not be captured ({reason}) — click "System Browser" in the top-right to open it',
    '前端截图出错：{error}': 'Frontend screenshot error: {error}',
    '前端缩放失败：{error}': 'Frontend zoom failed: {error}',
    '前端切换画线工具箱失败：{error}': 'Frontend drawing toolbox switch failed: {error}',
    '编辑器智能提示不可用：{error}': 'Editor IntelliSense unavailable: {error}',
    '缺少 run_id / snapshot_id，无法叠加研究图层':
        'Missing run_id / snapshot_id; cannot overlay research layers',

    // ---------------------------------------------------------------- 工作区 / 页签
    '工作区已保存（v{revision}）': 'Workspace saved (v{revision})',
    '已回滚到上次保存的工作区': 'Reverted to the last saved workspace',
    '回滚到上次保存的工作区？未保存的图表修改会被丢弃。':
        'Revert to the last saved workspace? Unsaved chart changes will be lost.',
    '已复制工作区（{count} 个图表，Bot 已暂停）':
        'Workspace duplicated ({count} charts; Bots paused)',
    '已恢复上次会话：{count} 个图表': 'Restored last session: {count} charts',
    '已复制为 {label}': 'Duplicated as {label}',
    '没有可复制的图表页': 'No chart page to duplicate',
    '这一页还没有选择本地数据，无法复制':
        'This page has not selected local data yet; cannot duplicate',
    '最多同时打开 {max} 个图表，请先关掉一些':
        'You can open at most {max} charts at once; please close some first',
    '「{label}」有未保存的工作区修改。': '"{label}" has unsaved workspace changes.',
    '「{label}」还没有保存到工作区，': '"{label}" has not been saved to the workspace yet,',
    '关闭后将被删除。继续关闭？': 'it will be deleted after closing. Close anyway?',
    '关闭后本次修改将丢失（下次恢复到上次保存版本）。继续关闭？':
        'Unsaved changes will be lost after closing (next time restores the last saved version). Close anyway?',
    '已清理 {count} 个重复 / 空会话': 'Cleaned {count} duplicate / empty sessions',
    '没有需要清理的会话': 'No sessions need cleaning',
    '这个实时布局里没有可打开的合约': 'No openable contract in this realtime layout',
    '布局里的合约是本地数据（{symbol}），不能按实时图表打开':
        'The contract in this layout is local data ({symbol}) and cannot be opened as a realtime chart',
    '当前列表没有数据': 'No data in the current list',
    '当前账户': 'Current Account',
    '另一页': 'Another Page',
    '这一页': 'This Page',
    '本地图表{n}': 'Local Chart {n}',

    // ---------------------------------------------------------------- 自选 / 预警 / PI / 指标
    '已加入分组 {count} 个': 'Added {count} to group',
    '已从分组移除 {count} 个': 'Removed {count} from group',
    '已加入自选 {count} 个': 'Added {count} to watchlist',
    '已从自选移除 {count} 个': 'Removed {count} from watchlist',
    '已加入自选：{symbol}': 'Added to watchlist: {symbol}',
    '所选标的都不在自选里': 'None of the selected symbols are in the watchlist',
    '所选标的都已在自选里': 'All selected symbols are already in the watchlist',
    '已加到图表：{name}': 'Added to chart: {name}',
    '已加到本地图表：{name}': 'Added to local chart: {name}',
    '先打开一个图表（本地图表 / 实时图表），再点「在图表上使用」':
        'Open a chart (local or realtime), then click "Use on Chart"',
    '先打开一个实时图表 / 本地图表，再用 PI 助手':
        'Open a realtime / local chart first, then use the PI Assistant',
    '已发送到 PI 悬浮窗，正在分析…': 'Sent to PI Float; analyzing…',
    '已发送到 PI 悬浮窗，正在分析当前图表…': 'Sent to PI Float; analyzing the current chart…',
    '已发送到 PI 悬浮窗：{title}': 'Sent to PI Float: {title}',
    '已把热力图内容发给 PI 助手': 'Sent heatmap content to the PI Assistant',
    'AI 分析准备失败：{error}': 'AI analysis preparation failed: {error}',
    'PI 连接失败：{error}': 'PI connection failed: {error}',
    'PI 连接正常（{model} ·': 'PI connected ({model} ·',
    '已关闭 AI 悬浮窗（菜单 / F1 可再打开）':
        'Closed AI Float (reopen from menu / F1)',
    '示例策略文件不可用，已打开示例数据；请在编辑器中运行回测':
        'Sample strategy file unavailable; sample data opened. Run the backtest in the editor.',
    '策略实盘已全部停止': 'All live strategies stopped',
    '策略实盘运行中：{count} 个': '{count} live strategies running',
    '指标计算': 'Indicator Calculation',
    '指标计算（{count}）': 'Indicator Calculation ({count})',
    '· 失败：{error}': '· Failed: {error}',
    '· 已停用': '· Disabled',
    '· 已启用': '· Enabled',
    '· 排队 #{position}': '· Queued #{position}',
    '· 重复触发': '· Repeat trigger',
    '自动下单计划：已启用（需二次确认）':
        'Auto-order plan: enabled (requires second confirmation)',
    '触发账户：{account}': 'Trigger account: {account}',
    '预警触发': 'Alert Triggered',
    '{symbol} 触发预警': '{symbol} triggered an alert',
    '{symbol} 预警已触发': '{symbol} alert triggered',
    '预警触发：{message}': 'Alert triggered: {message}',
    '提醒：{message}': 'Reminder: {message}',
    '→ 下单？': '→ Place order?',
    '买/多': 'Buy / Long',
    '卖/空': 'Sell / Short',
    'OCO 组：{group}（其它括号腿自动暂停）':
        'OCO group: {group} (other bracket legs paused automatically)',
    '组合条件：{condition}': 'Combined condition: {condition}',
    '· 组合条件：{condition}': '· Combined condition: {condition}',
    '重复触发（冷却 {minutes} 分钟）': 'Repeat trigger (cooldown {minutes} min)',
    '（最新 {price}）': '(latest {price})',
    '共 {count} 项 ·': '{count} items ·',
    '全部取消': 'Cancel All',
    '外部信号：{symbol} {side}{price}': 'External signal: {symbol} {side}{price}',
    '（实时图表）': '(Realtime Chart)',
    '（本地图表）': '(Local Chart)',
    '信号': 'Signal',

    // ---------------------------------------------------------------- 资讯 / 网页 / 其他
    '这条资讯没有对应标的（综合 / 宏观类），没法打开图表':
        'This news item has no related symbol (general / macro) and cannot open a chart',
    '微信交流群二维码': 'WeChat group QR code',
    '当前环境没有系统文件夹对话框：请用桌面版，或把目录放到默认位置（设置 → 本地文件）':
        'No system folder dialog in this environment: use the desktop app or put the folder in the default location (Settings → Local Files)',
    '当前环境没有系统文件夹对话框：请用桌面版，':
        'No system folder dialog in this environment: use the desktop app,',
    '或把目录放到默认位置（设置 → 本地文件）':
        'or put the folder in the default location (Settings → Local Files)',
    '行情源连接失败，请重新连接': 'Market data connection failed; please reconnect',
    '当前页没有二级报价面板（不是图表页）':
        'No secondary quote panel on this page (not a chart page)',
    '当前页没有图表（先切到实时 / 本地图表）':
        'No chart on this page (switch to a realtime / local chart first)',

    // ---------------------------------------------------------------- Phase 2 动态模板补充
    '「{label}」有未保存的工作区修改。关闭后本次修改将丢失（下次恢复到上次保存版本）。继续关闭？':
        '"{label}" has unsaved workspace changes. They will be lost after closing (next time restores the last saved version). Close anyway?',
    '「{label}」还没有保存到工作区，关闭后将被删除。继续关闭？':
        '"{label}" has not been saved to the workspace yet and will be deleted after closing. Close anyway?',
    '「{label}」还没有保存到工作区（下次启动不会自动恢复）。想保留可先右键「保存当前布局」。继续关闭？':
        '"{label}" has not been saved to the workspace (it will not be restored on next launch). Right-click "Save current layout" first to keep it. Close anyway?',
    '{symbol} 触发预警 {price}（最新 {last}）':
        '{symbol} alert triggered at {price} (latest {last})',
    '{symbol} 预警已触发（{price}）': '{symbol} alert triggered ({price})',
    '重复触发': 'Repeated trigger',
    '新建页面（行情报价 / 本地图表 / 交易工作台 / 策略研究 / 数据平台 / 平台运维）':
        'New Page (Quotes / Local Chart / Trading Workspace / Strategy Lab / Data Platform / Operations)',
    '连接股票（富途 OpenD）…': 'Connect Stocks (Futu OpenD)…',
    '连接加密行情（币安 · 只读）…': 'Connect Crypto Market Data (Binance · read-only)…',
    '连接期货柜台（CTP · 只读行情）…': 'Connect Futures Counter (CTP · market data only)…',
    '连接股票柜台（XTP · 交易）…': 'Connect Stocks Counter (XTP · trading)…',
    'PI 危险操作确认': 'PI Dangerous Operation Confirmation',
    '确认执行': 'Confirm & Execute',
    '拒绝': 'Reject',
    '确认后才会执行；拒绝或关闭确认框不会产生任何操作。':
        'Nothing runs until you confirm; rejecting or closing the dialog performs no action.',
    '参数：{summary}': 'Parameters: {summary}',

    // ---- Phase 10 AI prompt context lines ----
    '先调用 desk_chart_context 确认当前页面与合约；再用 desk_market / desk_analysis_pack 取数。': 'First call desk_chart_context to confirm the current page and contract; then fetch data with desk_market / desk_analysis_pack.',
    '实时图表可调用 desk_fundamentals / desk_news / desk_macro 获取基本面；本地图表不可用这些实时接口。': 'The real-time chart can call desk_fundamentals / desk_news / desk_macro for fundamentals; the local chart cannot use these real-time endpoints.',
    '投资建议：方向偏好（多/空/观望）、触发条件、入场区间、止损、目标、仓位建议、主要风险、未满足条件时的应对。': 'Trading view: directional bias (long/short/wait), triggers, entry range, stop-loss, target, position sizing, main risks, and what to do if conditions are not met.',
    '期货：合约规则、最后交易日、保证金、库存、基差、近远月结构、相关新闻、宏观、季节性；': 'Futures: contract specs, last trading day, margin, inventory, basis, near/far-month structure, related news, macro, seasonality;',
    '本地 CSV 缺失周期可使用 desk_analysis_pack 的 resample；多合约时每份数据只能补自己的周期，不能跨合约借数据。': 'For missing intervals in local CSV data, use resample in desk_analysis_pack; with multiple contracts, each dataset can only fill its own intervals, never borrow data across contracts.',
    '注意：本地图表没有实时基本面 / 新闻 / 库存 / 基差；不要调用实时行情假设有这些数据，缺失就写「数据不可用」。': 'Note: local charts have no real-time fundamentals / news / inventory / basis; do not assume these exist or call real-time quote endpoints for them; write "data unavailable" when missing.',
    '综合分析顺序：行情快照 → 技术面综合分析 → 配对/跨合约关系（满足条件时） → 基本面 → 新闻/宏观 → 风险清单 → 多空情景 → 结论。': 'Analysis order: quote snapshot → technical analysis → pairs / cross-contract relations (when applicable) → fundamentals → news/macro → risk checklist → bull/bear scenarios → conclusion.',
    '这是技术面综合分析：把当前周期、多周期、多指标三部分合并，先给总表，再给每个合约的结论。': 'This is a combined technical analysis: merge the current timeframe, multi-timeframe, and multi-indicator sections; give an overview table first, then conclusions for each contract.',
    '配对交易检查：价格相关性、收益率相关性、滚动 β / 对冲比例、价差、价差 Z-score、协整检验、半衰期、开平仓阈值、两腿方向与手数、相关性失效风险。': 'Pairs trade check: price correlation, return correlation, rolling β / hedge ratio, spread, spread Z-score, cointegration test, half-life, entry/exit thresholds, leg direction and size, correlation breakdown risk.',
};

export function appT(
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
    const template = appFallback(filled, raw, params);
    return template;
}

/** 翻译层尚未初始化时的字典兜底（仅 app-dict 自己查表）✓ */
function appFallback(
    filled: string,
    raw: string,
    params?: Record<string, string | number>,
): string {
    const dict = getLazyEnDict('app');
    const direct = dict[filled];
    if (direct !== undefined) return direct;
    const hit = dict[raw];
    if (hit === undefined) return filled;
    if (!params) return hit;
    return hit.replace(/\{(\w+)\}/g, (whole, key: string) => (
        params[key] === undefined ? whole : String(params[key])
    ));
}
