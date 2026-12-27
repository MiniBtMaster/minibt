/**
 * 设置页页面级中→英 UI 词典（Phase 1）✓
 *
 * 键 = 源码里原样出现的中文文案（或带 `{name}` 占位符的模板），值 = 英文。
 * 由懒加载 chunk `desk-settings-en.js`（`settings-en-bundle.ts`）加载时通过
 * `registerUiEnBundle(SETTINGS_EN)` 注册进 DOM 翻译层（`ui-i18n.ts`），`en` 下自动
 * 翻译设置页文本节点与 title / placeholder 等属性；`zh` 下原样显示中文。
 * 英文界面在打开设置页前由 `settings-en-loader.ts` 先加载该 chunk ✓
 *
 * 动态拼接的文案（状态、来源详情、告警规则等）在源码里用 `settingsT()`
 * 先翻译再拼接；纯数字占位模板交给翻译层的模板匹配即可。
 */
import { getAppLanguage } from '../app-language';
import { getLazyEnDict } from './en-dict-global';

/**
 * 设置页英文词典本体（~800 条）：只在 `desk-settings-en.js` 里引用；
 * 加载后写入共享全局 `__deskLazyEnDicts.settings` 供 `settingsT` 查表 ✓
 */
export const SETTINGS_EN: Record<string, string> = {
    '去掉 K 线的休市空档': 'Hide market-closed gaps on the chart',
    '把午休 / 夜盘 / 周末的空白压掉，K 线连成一串（关掉 = 按真实时间轴画）':
        'Compress lunch / night / weekend blanks so candles stay'
        + ' continuous (off = real time axis)',

    // ---------------------------------------------------------------- 导航 / 通用
    '系统设置': 'System',
    '本地文件': 'Local Files',
    '个性化': 'Personalization',
    '资讯数据源': 'News Sources',
    '告警通道': 'Alert Channels',
    '行情源': 'Market Data Sources',
    '指标进程': 'Indicator Workers',
    '交易风控': 'Trading Risk Control',
    '关于': 'About',
    '模拟账户': 'Simulated Account',
    'AI 助手': 'AI Assistant',
    'PI 助手': 'PI Assistant',
    '编辑器': 'Editor',
    '快捷键': 'Shortcuts',
    '图表设置': 'Chart Settings',
    '图表配置': 'Chart Configuration',
    '图表颜色': 'Chart Colors',
    '保存': 'Save',
    '恢复默认': 'Restore Defaults',
    '刷新': 'Refresh',
    '应用': 'Apply',
    '自定义': 'Custom',
    '默认': 'Default',
    '开启': 'On',
    '关闭': 'Off',
    '启用': 'Enabled',
    '一般': 'Info',
    '重要': 'Important',
    '严重': 'Critical',

    // ---------------------------------------------------------------- 关于
    '帮助': 'Help',
    '发现新功能并了解 minibt desk 的使用技巧': 'Discover new features and learn tips for using minibt desk',
    '打开帮助页面': 'Open Help Page',
    '提供反馈': 'Send Feedback',
    '通过提供反馈帮助我们改进 minibt': 'Help us improve minibt by sending feedback',
    'minibt desk · 当前版本 {version}': 'minibt desk · Version {version}',
    '检查更新': 'Check for Updates',
    '诊断包': 'Diagnostic Bundle',
    '版本 / 数据质量 / 行情源状态与断线事件 / 配置（脱敏）/ 性能摘要 / 最近日志 / 崩溃记录 → zip':
        'version / data quality / feed status & disconnect events / config (redacted) / performance summary / recent logs / crash records → zip',
    '导出诊断包': 'Export Diagnostic Bundle',

    // ---------------------------------------------------------------- 本地文件
    '数据目录': 'Data Directory',
    'minibt 本地数据': 'minibt Local Data',
    'K 线缓存、模拟盘账本、布局 / 指标设置都保存在这里':
        'K-line cache, paper trading ledger, layouts and indicator settings are stored here',
    '打开文件夹': 'Open Folder',
    '交易日历 / 节假日': 'Trading Calendar / Holidays',
    '交易日历配置': 'Trading Calendar Config',
    '节假日 / 半日市来自 market_holidays.json；可检查配置或在线刷新 A 股交易日历':
        'Holidays / half-days come from market_holidays.json; check config or refresh the A-share calendar online',
    '检查配置': 'Check Config',
    '在线刷新': 'Refresh Online',
    '交易日历配置正常': 'Trading calendar config OK',
    '配置需补充：': 'Config needs attention: ',
    '行情录制': 'Market Recording',
    '录制当前行情': 'Record Current Quotes',
    '把报价快照写成 CSV（可直接进本地图表 / 数据平台回放）':
        'Save quote snapshots as CSV (can be replayed directly in local charts / data platform)',
    '开始录制': 'Start Recording',
    '停止录制': 'Stop Recording',
    '停止后文件保存在本地数据目录（live_*.csv）':
        'The file is saved in the local data directory after stopping (live_*.csv)',
    '导出': 'Export',
    '导出历史': 'Export History',
    '最近导出的 CSV（也可以在看盘窗口的「导出历史」里打开）':
        'Recently exported CSV files (also available from "Export History" in the chart window)',
    '查看最近导出': 'View Recent Exports',

    // ---------------------------------------------------------------- 行情源
    '期货通道': 'Futures Channels',
    '行情优先级': 'Feed Priority',
    '同一段期货代码只用一个源；CTP 只接行情，下单仍走天勤 ✓':
        'Only one source is used per futures symbol; CTP provides market data only, orders still go through TqSdk ✓',
    '天勤优先（默认）': 'TqSdk first (default)',
    'CTP 优先': 'CTP first',
    '连接入口': 'Connection Entry',
    '新建 ▾ → 登录期货（天勤）/ 连接期货柜台（CTP）/ 加密行情':
        'New ▾ → Log in to Futures (TqSdk) / Connect Futures Counter (CTP) / Crypto Quotes',
    '打开「新建」菜单': 'Open "New" Menu',

    // ---------------------------------------------------------------- 指标进程
    '进程池状态': 'Worker Pool Status',
    '计算模式': 'Compute Mode',
    '当前在主进程线程内计算（MINIBT_DESK_INPROCESS 已开启）':
        'Computing in the main process thread (MINIBT_DESK_INPROCESS is enabled)',
    '指标 / 策略重计算放到独立子进程，不阻塞界面':
        'Indicator / strategy recalculation runs in a separate child process without blocking the UI',
    '正常': 'Healthy',
    '异常': 'Error',
    '重启中': 'Restarting',
    '启动中': 'Starting',
    '进程内线程': 'In-process thread',
    '子进程': 'Subprocess',
    '运行中': 'Running',
    '已停止': 'Stopped',
    '状态：': 'Status: ',
    '待处理：': 'Pending: ',
    '重启次数：': 'Restarts: ',
    '原因：': 'Reason: ',
    '还没有启动任何指标进程': 'No indicator workers have been started yet',
    '重启 {name}': 'Restart {name}',
    '刷新状态': 'Refresh Status',
    '重新查询子进程 pid / 存活 / 待处理请求数':
        'Re-query child process pid / liveness / pending request count',

    // ---------------------------------------------------------------- 交易风控
    '总开关': 'Master Switch',
    '启用风控': 'Enable Risk Control',
    '关闭后所有限额 / 熔断都不生效（模拟盘可以不启用）':
        'When off, all limits / circuit breakers are disabled (can stay off for paper trading)',
    '下单限额（0 = 不限制）': 'Order Limits (0 = unlimited)',
    '单笔手数上限': 'Max Lots per Order',
    '单笔超过这个手数直接拒单': 'Reject orders exceeding this number of lots',
    '价格笼子（%）': 'Price Band (%)',
    '委托价偏离最新价超过这个比例拒单':
        'Reject orders whose price deviates from the last price by more than this percentage',
    '每分钟下单上限': 'Max Orders per Minute',
    '防止程序化刷单 / 失控循环': 'Prevents programmed order flooding / runaway loops',
    '熔断': 'Circuit Breaker',
    '连续拒单熔断次数': 'Consecutive Reject Limit',
    '连续被拒这么多次后暂停所有下单':
        'Pause all orders after this many consecutive rejections',
    '当日亏损熔断（元）': 'Daily Loss Limit (CNY)',
    '浮亏 + 平仓亏损超过这个金额后暂停':
        'Pause after floating loss + realized loss exceeds this amount',
    '解除熔断': 'Reset Circuit Breaker',
    '处理完问题后点这里恢复下单': 'Click here to resume trading after resolving the issue',

    // ---------------------------------------------------------------- 编辑器快捷键
    '或': 'or',
    '说明': 'Notes',
    '编辑器里能用的 {count} 组键位（Windows / Linux 键位；macOS 上 Ctrl 换成 Cmd）':
        '{count} shortcut groups available in the editor (Windows / Linux keys; use Cmd instead of Ctrl on macOS)',
    '编辑器里能用的 {count} 组键位（macOS 键位：Cmd / Option；F 键可配合 Fn 使用）':
        '{count} shortcut groups available in the editor (macOS keys: Cmd / Option; F keys may require Fn)',
    '快捷键在编辑器里直接按就行；编辑器外的键位（切合约 / 切页面）见「关于 → 快捷键」。':
        'Shortcuts work directly in the editor; for shortcuts outside the editor (switch symbol / page), see "About → Shortcuts".',

    // ---------------------------------------------------------------- 个性化
    '外观': 'Appearance',
    '界面语言': 'Interface Language',
    '应用主题': 'App Theme',
    '选择应用主题：石墨深色（新安装默认）/ 经典深色 / 浅色 / Nord / Solarized 暖色 / 跟随系统':
        'Choose the app theme: Graphite Dark (default for new installs) / Classic Dark / Light / Nord / Solarized Warm / Follow System',
    // ★ 主题覆盖（2026-12-26）：对比度 / 自定义底色 / 恢复默认外观
    '对比度': 'Contrast',
    '0 = 最柔和，50 = 默认，100 = 最锐利（文字 / 线条的对比度自动保底，任意底色都看得清）':
        '0 = softest, 50 = default, 100 = sharpest (text and line contrast stay readable on any background)',
    '自定义底色': 'Custom background',
    '任意底色都能用（浅色底自动切浅色主模式）；「恢复默认」一键还原':
        'Any background works (a light one switches to light mode automatically); Reset appearance restores defaults',
    '恢复默认外观': 'Reset appearance',
    '清掉自定义配色 / 底色 / 对比度，回到上面选中的内置主题':
        'Clears the custom accent, background and contrast, returning to the built-in theme selected above',
    '跟随主题': 'Follow theme',
    '强调色': 'Accent Color',
    '强调色背景透明度': 'Accent Color Background Opacity',
    '我的主题': 'My Themes',
    '把当前配色存成一个名字，随时切回来；也可以改名 / 导出 / 导入 JSON':
        'Save the current look (theme + accent + contrast + background) under a name and switch back anytime',
    '主题名称': 'Theme name',
    '保存当前配色': 'Save current look',
    '导出到 ~/.minibt/ai/theme_presets.json': 'Export to ~/.minibt/ai/theme_presets.json',
    '从 ~/.minibt/ai/theme_presets.json 导入': 'Import from ~/.minibt/ai/theme_presets.json',
    '改名': 'Rename',
    '导入': 'Import',
    '套用我的主题…': 'Apply one of my themes…',
    '（还没有保存的主题）': '(no saved themes yet)',
    '按钮 / 选中态 / 图表强调色（可选预设色或自定义颜色，即时生效）':
        'Buttons / selected state / chart accent (a preset or a custom color, applied instantly)',
    '主题色': 'Accent Color',
    '调整你的应用的主题色（支持自定义颜色）':
        'Adjust the app accent color (custom colors supported)',
    '自定义颜色…': 'Custom color…',
    '自定义主题色': 'Custom accent color',
    '主题色透明度': 'Accent Color Opacity',
    '只影响图标按钮的背景色（如画线工具箱）；文字和边框仍为 100% 不透明（默认 50%）':
        'Only affects the background of icon buttons (e.g. drawing toolbox); text and borders stay 100% opaque (default 50%)',
    '界面缩放': 'UI Scale',
    '调整整个 minibt desk 的小部件和字体大小':
        'Adjust widget and font sizes across minibt desk',
    '跟随系统': 'Follow System',
    '运行日志': 'Runtime Logs',
    '终端输出': 'Terminal Output',
    '把运行日志打印到启动 minibt desk 的终端（界面卡住也能复制 ✓）':
        'Print runtime logs to the terminal that started minibt desk (can still copy if the UI freezes ✓)',
    '程序内输出': 'In-app Output',
    '同时写进「运行日志」页和看盘窗口底部面板':
        'Also write to the "Runtime Logs" page and the bottom panel of chart windows',
    '新手引导': 'Onboarding',
    '首次进入 3 步任务卡': 'First-run 3-step Task Card',
    '重新显示「打开示例数据 → 运行示例回测 → 试用 PI 助手 / 导出报告」任务卡':
        'Show the "Open sample data → Run sample backtest → Try PI Assistant / Export report" task card again',
    '重新显示任务卡': 'Show Task Card Again',
    '已重新显示新手引导任务卡': 'Onboarding task card has been shown again',
    '指标与自选': 'Indicators & Watchlist',
    '指标选择器默认分组': 'Default Indicator Picker Group',
    '每次打开指标选择器时默认停在哪个分组':
        'Which group the indicator picker opens on by default',
    '全部指标': 'All Indicators',
    '主图叠加': 'Main Chart Overlay',
    '副图': 'Sub Chart',
    '播放条只显示有报价的合约': 'Show Only Quoted Symbols in Ticker',
    '底部播放条隐藏暂无报价的合约': 'Hide symbols without quotes in the bottom ticker',
    '自选默认分组': 'Default Watchlist Group',
    '打开首页时默认选中的自选分组': 'Watchlist group selected by default when opening Home',
    '最近打开': 'Recently Opened',
    '全部自选': 'All Watchlist',
    '收藏': 'Favorites',
    '保存时自动格式化': 'Format on Save',
    'Ctrl+S 保存前先用 ruff / black 格式化（可 Ctrl+Z 撤销 ✓）':
        'Format with ruff / black before saving with Ctrl+S (undo with Ctrl+Z ✓)',
    '键位方案': 'Keymap Preset',
    'Default 保留当前键位；VS Code 风格额外补齐 Ctrl+G / Ctrl+H / Ctrl+Shift+L / F8；Vim 为可选懒加载（i 插入 / Esc Normal / :w 保存 / / 搜索）。切换后立即生效，重开 desk 也保留 ✓':
        'Default keeps the current keymap; VS Code style adds Ctrl+G / Ctrl+H / Ctrl+Shift+L / F8; Vim is optionally lazy-loaded (i insert / Esc Normal / :w save / / search). Applies immediately and persists after reopening desk ✓',
    'Default（当前默认）': 'Default (current)',
    'VS Code 风格': 'VS Code Style',
    'Vim（懒加载）': 'Vim (lazy-loaded)',
    '自动换行': 'Word Wrap',
    '长行在编辑器宽度内折行': 'Wrap long lines to the editor width',
    '显示行号': 'Show Line Numbers',
    '编辑器左侧显示行号（断点栏始终保留）':
        'Show line numbers on the left of the editor (breakpoint gutter is always kept)',
    '高亮当前行': 'Highlight Current Line',
    '光标所在行使用浅色背景': 'Use a subtle background for the line containing the cursor',
    '括号自动闭合': 'Auto Close Brackets',
    '输入 ( [ { " \' 时自动补全另一半':
        'Automatically complete the closing character when typing ( [ { " \'',
    '缩进宽度': 'Indent Width',
    'Tab / 自动缩进使用几个空格（默认 4）':
        'Number of spaces per Tab / auto indent (default 4)',
    '2 空格': '2 spaces',
    '4 空格（默认）': '4 spaces (default)',
    '8 空格': '8 spaces',
    '右侧小地图': 'Minimap',
    '在编辑器右侧显示代码缩略图（可点击 / 拖动快速定位）':
        'Show a code minimap on the right of the editor (click / drag to navigate quickly)',
    '编辑器字号': 'Editor Font Size',
    '编辑器代码字号基准（px），会按「界面缩放」等比放大 ✓':
        'Base editor code font size (px), scaled with "UI Scale" ✓',
    '12.5（默认）': '12.5 (default)',
    '终端（编辑器）': 'Terminal (Editor)',
    'Shell 命令': 'Shell Command',
    '留空 = 系统默认（Windows 用 cmd.exe；Linux/macOS 用 $SHELL）':
        'Leave empty = system default (cmd.exe on Windows; $SHELL on Linux/macOS)',
    'AI CLI 命令': 'AI CLI Command',
    '在终端里手动输入的命令（例如 pi / claude / codex / ollama run qwen2.5-coder）；留空 = pi':
        'Command to type in the terminal (e.g. pi / claude / codex / ollama run qwen2.5-coder); empty = pi',
    'PI 操控 desk': 'PI Control of Desk',
    '允许 PI 操控 desk': 'Allow PI to Control Desk',
    '打开后，对话里可以让 PI 切合约 / 加指标 / 布局 / 跑回测；关掉则只能看（只读工具仍然可用）':
        'When on, PI can switch symbols / add indicators / layouts / run backtests from chat; when off it can only read (read-only tools still available)',
    '允许下单 / 策略实盘': 'Allow Orders / Live Strategies',
    '**默认关闭**：打开后 PI 才能在用户二次确认后真实下单、启动策略实盘（只允许限价单）':
        '**Off by default**: when enabled, PI can place real orders or start live strategies after user confirmation (limit orders only)',
    '定时任务': 'Scheduled Tasks',
    '启用定时任务': 'Enable Scheduled Tasks',
    '总开关：关掉后运维页里所有定时任务都不会跑（单个任务也能在运维页停用）。任务可以调 MCP 工具、也可以定时发给 AI':
        'Master switch: when off, no scheduled task runs (individual tasks can also be disabled in Ops). Tasks can call MCP tools or send prompts to AI on a schedule',
    '悬浮球背景色': 'Floating Ball Background',
    '设置后 PI 悬浮小球（右下角 π）用这个颜色；点「默认颜色」恢复主题配色':
        'Background color of the floating PI ball (π at bottom-right); choose "Default color" to restore the theme color',
    'PI 悬浮球背景色': 'PI Floating Ball Background',
    '清理重复会话': 'Clean Up Duplicate Sessions',
    '同一句话反复发送会各建一个会话（老版本的副作用）→ 这里删掉「空会话」和「内容完全重复」的（每组保留最新一条）':
        'Resending the same message could create multiple sessions (an old-version side effect) → removes empty sessions and exact-duplicate sessions (keeps the latest one in each group)',
    '清理…': 'Clean up…',
    '清理空会话 / 重复会话？（每组保留最新一条）':
        'Clean up empty / duplicate sessions? (the latest one in each group is kept)',
    'MCP 本机桥': 'MCP Local Bridge',
    '在 127.0.0.1 开一个只读本机的端口（带 token）：外部程序 / MCP 客户端可以操控**这个** desk 窗口（默认开）':
        'Open a local-only port on 127.0.0.1 (with token): external programs / MCP clients can control **this** desk window (on by default)',
    '接入外部 MCP 工具': 'External MCP Tools',
    '把「mcp.json」里其它 server 的工具挂进 PI 对话（名字形如 mcp__server__tool；改完 1 分钟内生效）':
        'Expose tools from other servers in "mcp.json" to PI chat (named mcp__server__tool; takes effect within 1 minute)',
    '审计日志': 'Audit Log',
    '每次 PI 调用 desk 工具都会记一条（密码 / key 已脱敏）':
        'Every PI call to a desk tool is recorded (passwords / keys are redacted)',
    '查看最近 200 条': 'View Recent 200',
    '清空': 'Clear',
    '最近调用': 'Recent Calls',
    '新的在前；只删日志文件里的记录，不影响其它数据':
        'Newest first; only clears the log file, other data is unaffected',
    '（点上面的「查看最近 200 条」）': '(Click "View Recent 200" above)',
    '（还没有调用记录）': '(No calls recorded yet)',
    '清空审计日志？（不可撤销）': 'Clear the audit log? (cannot be undone)',
    '通达信数据目录': 'TDX Data Directory',
    '填通达信安装根目录（含 vipdoc，例如 E:/new_tdx）。设置后本地图表的商品搜索会自动列出「通达信日线 / 5 分钟 / 1 分钟」，代码分页加载、选中才读文件；留空 = 不启用':
        'Fill in the TDX installation root (containing vipdoc, e.g. E:/new_tdx). When set, symbol search in local charts lists "TDX daily / 5m / 1m" data, loads pages on demand and reads files only when selected; empty = disabled',
    '手动指定 minibt 路径': 'Manually Specify minibt Path',
    '默认自动识别（已安装 / 打开的仓库）。识别不到注释时打开它，用下面填的路径追踪':
        'Auto-detected by default (installed / opened repository). Turn on if annotations cannot be resolved, and use the path below for tracing',
    'minibt 路径': 'minibt Path',
    '仓库根（…/owen）或包目录（…/owen/minibt）都行；回车保存，留空 = 不指定':
        'Repository root (…/owen) or package directory (…/owen/minibt); press Enter to save, empty = not specified',
    '例如 C:\\Users\\you\\Desktop\\owen': 'e.g. C:\\Users\\you\\Desktop\\owen',
    '填 minibt 所在的目录（仓库根或包目录），回车保存':
        'Directory containing minibt (repository root or package directory), press Enter to save',
    '先在上一行开启「手动指定 minibt 路径」':
        'Turn on "Manually Specify minibt Path" in the row above first',

    // ---------------------------------------------------------------- PI 助手
    '聊天记录与内存': 'Chat History & Memory',
    '界面最多显示消息数': 'Max Messages Shown in UI',
    '只影响 PI 页面显示多少条消息（默认 600）；超过后裁剪到最近的「界面裁剪后保留消息数」。**不影响发送给大模型的上下文**（上下文由模型 token 窗口和压缩/裁剪决定）':
        'Only limits how many messages are shown in the PI page (default 600); excess messages are trimmed to the most recent "Keep Messages After UI Trim". **Does not affect the context sent to the model** (context is determined by the model token window and compaction/trimming)',
    '600（默认）': '600 (default)',
    '界面裁剪后保留消息数': 'Keep Messages After UI Trim',
    '界面消息超过上限时只渲染最近多少条（默认 400，必须小于「界面最多显示消息数」）；只影响页面 DOM / 内存，不影响大模型上下文':
        'How many recent messages are rendered when UI messages exceed the limit (default 400, must be less than "Max Messages Shown in UI"); only affects page DOM / memory, not model context',
    '400（默认）': '400 (default)',
    '渲染与性能': 'Rendering & Performance',
    '流式刷新间隔': 'Streaming Refresh Interval',
    '越大越省 CPU / 内存、流式刷新越慢；默认 80ms':
        'Higher saves CPU / memory but slows streaming; default 80 ms',
    '50 ms（最流畅）': '50 ms (smoothest)',
    '80 ms（默认）': '80 ms (default)',
    '300 ms（省资源）': '300 ms (resource saving)',
    '500 ms（最省）': '500 ms (lowest usage)',
    '思考内容最多显示字符': 'Max Characters for Thinking Content',
    '单轮「思考」折叠卡最多显示多少字（默认 20,000）；超大推理内容只在提示里截断显示，避免界面卡顿':
        'Max characters shown in a single "Thinking" collapse card (default 20,000); very large reasoning content is truncated in the hint to keep the UI responsive',
    '20,000（默认）': '20,000 (default)',
    '工具参数最多显示字符': 'Max Characters for Tool Arguments',
    'write_file 等工具参数可能包含整份文件；超过上限会截断显示 / 传给前端（默认 12,000）':
        'Tool arguments such as write_file may contain a whole file; values above the limit are truncated for display / sending to the frontend (default 12,000)',
    '12,000（默认）': '12,000 (default)',
    '工具结果最多显示字符': 'Max Characters for Tool Results',
    '单个工具结果最多显示 + 推送给前端的字符数（默认 200,000）；调小可减少超长输出占用内存':
        'Max characters displayed + sent to the frontend per tool result (default 200,000); lower it to reduce memory used by very long output',
    '200,000（默认）': '200,000 (default)',
    '智能体修改': 'Agent Edits',
    '修改前先预览（Cline 式）': 'Preview Before Applying (Cline style)',
    '默认关闭。开启后，PI 写入文件前先生成差异预览，可逐块接受 / 拒绝，点「应用修改」才会真正写盘并记录检查点':
        'Off by default. When enabled, PI generates a diff preview before writing files; accept / reject block by block and click "Apply Changes" to write to disk and record a checkpoint',
    '对话样式与输入': 'Chat Style & Input',
    '输入历史条数（每会话）': 'Input History Size (per session)',
    '输入框 ↑↓ 翻历史问题时，每个会话本地保存最近多少条问题（默认 10；范围 1~100）；超过只保留最新记录':
        'How many recent questions are kept locally per session for ↑↓ history in the input box (default 10; range 1–100); excess keeps only the newest records',
    '10（默认）': '10 (default)',
    '输入框最大高度': 'Max Input Box Height',
    '拖动输入框 / 自动增高时的上限（px，默认 600；范围 160~1200）':
        'Upper limit when dragging / auto-growing the input box (px, default 600; range 160–1200)',
    '600 px（默认）': '600 px (default)',
    '对话 / 输入框字号': 'Chat / Input Font Size',
    'PI 助手对话正文与输入框字号（px，默认 12.5）':
        'Font size of PI chat text and input box (px, default 12.5)',
    '压缩图片（图表截图）': 'Compress Images (chart screenshots)',
    '开启（默认）：图片超过下方阈值时先压缩再发送；关闭：所有图片都直接内联发送（不压缩）':
        'On (default): compress images larger than the threshold below before sending; Off: all images are sent inline without compression',
    '图片压缩大小': 'Image Compression Threshold',
    '开启「压缩图片」时，图片文件超过这个大小才压缩（默认 1MB）':
        'When "Compress Images" is on, only images larger than this size are compressed (default 1 MB)',
    '1 MB（默认）': '1 MB (default)',
    '恢复 PI 助手默认': 'Restore PI Assistant Defaults',
    '把上面 PI 助手的记录上限 / 刷新间隔 / 字号 / 工具显示恢复默认':
        'Restore the PI Assistant record limits / refresh interval / font size / tool display above to defaults',

    // ---------------------------------------------------------------- 资讯数据源
    'AkShare（免费、无需 token）': 'AkShare (free, no token required)',
    'AkShare': 'AkShare',
    '已安装': 'Installed',
    '快讯 / 要闻 / 财经日历 / 个股新闻都从这里取':
        'flash news / headlines / economic calendar / stock news all come from here',
    '未安装 —— 在终端执行：pip install "minibt[news]"':
        'Not installed — run in a terminal: pip install "minibt[news]"',
    '重新检测': 'Recheck',
    '本地缓存': 'Local Cache',
    '资讯 {news} 条 · 日历 {calendar} 条': 'News {news} · Calendar {calendar}',
    '上次抓取': 'Last fetched',
    '清空缓存': 'Clear Cache',
    '独立来源（可单独启停）': 'Independent Sources (toggle individually)',
    '类型：{value}': 'Type: {value}',
    '计费：{value}': 'Billing: {value}',
    '最近失败：{value}': 'Last failure: {value}',
    '上次成功：{value}': 'Last success: {value}',
    '尚未抓取': 'Never fetched',
    'API Key：已设置（{hint}）': 'API Key: set ({hint})',
    '{label}（异常）': '{label} (error)',
    '新浪财经': 'Sina Finance',
    '财联社': 'CLS Telegraph',
    '同花顺': 'Ths',
    '富途': 'Futu',
    '华尔街见闻': 'Wallstreetcn',
    '百度股市通': 'Baidu Stock',
    '公告（东财 / 巨潮 / 交易所）': 'Announcements (Eastmoney / CNINFO / Exchanges)',
    '财报披露': 'Earnings Disclosures',
    '公司行动': 'Corporate Actions',
    '数据源 API Key（可选）': 'Source API Key (optional)',
    '来源': 'Source',
    '选择要配置 key 的来源（内置 AkShare 来源无需 key）':
        'Choose the source to configure a key for (built-in AkShare sources need no key)',
    '只保存在本机偏好；日志 / 补丁只返回脱敏提示，不回传明文':
        'Stored only in local preferences; logs / patches return redacted hints, never plaintext',
    '未设置': 'Not set',
    '已保存（{hint}）': 'Saved ({hint})',
    '未设置（该来源需要 API Key，保存后自动启用）':
        'Not set (this source requires an API Key; enabled automatically after saving)',
    '未设置（内置 AkShare 来源无需 key）':
        'Not set (built-in AkShare sources need no key)',
    '保存 Key': 'Save Key',
    '清除 Key': 'Clear Key',
    '请先填写 API Key': 'Please enter an API Key first',
    'API Key 已保存（脱敏显示）': 'API Key saved (shown redacted)',
    '本地历史': 'Local History',
    '历史保留天数': 'History Retention Days',
    '缓存保留最近 {days} 天的讯息 / 日历（30~90 天；重启后仍可回看）':
        'Cache keeps news / calendar from the last {days} days (30–90 days; still available after restart)',
    '30 天': '30 days',
    '60 天（默认）': '60 days (default)',
    '90 天': '90 days',
    '上次抓取错误': 'Last Fetch Error',
    '资讯数据全部来自 AkShare 封装的数据源（新浪 / 东方财富 / 财新 / 百度股市通 / 上期能源）；本机只缓存「标题 + 时间 + 来源 + 链接 + 短摘要」，不存正文。':
        'All news data comes from sources packaged by AkShare (Sina / Eastmoney / Caixin / Baidu Stock / INE); locally only "headline + time + source + link + short summary" is cached, never full articles.',

    // ---------------------------------------------------------------- 告警通道
    '微信公众号（推荐：关注公众号就能收到）':
        'WeChat Official Account (recommended: follow the account to receive alerts)',
    '启用公众号推送': 'Enable Official Account Push',
    '定时任务 / 预警 / 交易通知都会发到这里':
        'Scheduled task / price alert / trade notifications are all sent here',
    'Token': 'Token',
    '关注公众号后按提示回复 token': 'Follow the official account and reply with token as prompted',
    '关注公众号 xtuis → 回复 token 获取': 'Follow the xtuis account → reply token to get it',
    '推送地址': 'Push URL',
    '换同类服务时改这里（{token} 是占位符）':
        'Change this when using a similar service ({token} is a placeholder)',
    '留空 = https://wx.xtuis.cn/{token}.send':
        'Empty = https://wx.xtuis.cn/{token}.send',
    '公众号推送已保存': 'Official account push settings saved',
    '企业微信 / 邮件 / 自定义 Webhook': 'WeCom / Email / Custom Webhook',
    '企业微信群机器人': 'WeCom Group Bot',
    '填 Webhook 地址即可': 'Just fill in the Webhook URL',
    '企业微信已保存': 'WeCom settings saved',
    'SMTP 服务器': 'SMTP Server',
    '发信服务器 + 端口': 'Outgoing mail server + port',
    '账号 / 授权码': 'Account / Auth Code',
    '邮箱账号与 SMTP 授权码': 'Email account and SMTP auth code',
    '账号': 'Account',
    '授权码': 'Auth code',
    '收件人': 'Recipient',
    '测试与告警都发到这里': 'Tests and alerts are both sent here',
    '保存邮件': 'Save Email',
    '邮件通道已保存': 'Email channel saved',
    '自定义 Webhook': 'Custom Webhook',
    'POST JSON；模板支持 {title}{text}{level}':
        'POST JSON; template supports {title}{text}{level}',
    'https://…（Server酱 / PushPlus / 钉钉 / 自建）':
        'https://… (ServerChan / PushPlus / DingTalk / self-hosted)',
    'Webhook 已保存': 'Webhook saved',
    '测试与记录': 'Test & History',
    '发送测试': 'Send Test',
    '每个通道各发一条，下面能看到每个通道的返回':
        'Send one message per channel; each channel response is shown below',
    '告警规则（哪些事要推手机）': 'Alert Rules (which events push to phone)',
    '正在读取规则…（保存一次通道或点「发送测试」也会刷新）':
        'Loading rules… (saving a channel or clicking "Send Test" also refreshes them)',
    '告警规则已保存': 'Alert rules saved',
    '去重（秒）': 'Cooldown (s)',
    '阈值': 'Threshold',
    '分钟': 'minutes',
    '{name} 默认颜色': '{name} default color',
    '{name} 默认线型': '{name} default line style',
    '{name} 默认线宽': '{name} default line width',
    'Alt+点击': 'Alt+Click',
    'Alt+Shift+点击': 'Alt+Shift+Click',
    'Alt+拖拽': 'Alt+Drag',
    '保存规则': 'Save Rules',
    '静默时段 / 每日汇总': 'Quiet Hours / Daily Digest',
    '静默时段': 'Quiet Hours',
    '这段时间里只推送选中的级别（比如半夜只推严重）':
        'Only the selected level is pushed during this period (e.g. critical only at night)',
    '静默起止': 'Quiet Start / End',
    '支持跨零点（23:00 → 08:00）': 'Cross-midnight ranges supported (23:00 → 08:00)',
    '只推「严重」': 'Critical only',
    '推「重要」以上': 'Important and above',
    '全都推': 'Push everything',
    '每日汇总': 'Daily Digest',
    '每天到点发一条，把当天命中 / 被压制的告警汇总':
        'Send one summary per day of triggered / suppressed alerts',
    '汇总时间': 'Digest Time',
    '默认 16:00（收盘后）': 'Default 16:00 (after market close)',
    '资讯关键词': 'News Keywords',
    '标题或摘要命中就推；多个用逗号分隔（如「降息,抛储,碳酸锂」）':
        'Push when a headline or summary matches; separate multiple keywords with commas (e.g. "rate cut, reserve sales, lithium carbonate")',
    '降息, 抛储, 碳酸锂': 'rate cut, reserve sales, lithium carbonate',
    '保存关键词': 'Save Keywords',
    '资讯关键词已保存': 'News keywords saved',
    '保存静默 / 汇总': 'Save Quiet / Digest',
    '静默 / 汇总设置已保存': 'Quiet / digest settings saved',
    '账户净值曲线（近 30 天）': 'Account Equity Curve (last 30 days)',
    '还没有采样（要连上交易账户、跑一会儿才有点）；每 60 秒记一条。':
        'No samples yet (connect a trading account and let it run for a while); one sample is recorded every 60 seconds.',
    '当前 {current} · 峰值 {peak} · 回撤 {dd}% · 近 30 天最大回撤 {mdd}% · 今日 {today}':
        'Current {current} · Peak {peak} · Drawdown {dd}% · 30-day max drawdown {mdd}% · Today {today}',

    // ---------------------------------------------------------------- 告警规则（后端 ALERT_CATALOG 固定文案）
    '交易': 'Trading',
    '预警': 'Price Alerts',
    '行情': 'Market Data',
    '持仓': 'Positions',
    '策略': 'Strategies',
    '资讯': 'News',
    '系统': 'System',
    '外部': 'External',
    '其它': 'Other',
    '拒单 / 下单失败': 'Order Rejected / Failed',
    '保证金不足、平仓超量、被柜台拒绝 —— 最需要立刻知道的一条':
        'Insufficient margin, closing more than held, rejected by broker — the alert you need to know immediately',
    '成交回报': 'Fill Report',
    '成交 / 部分成交（做日内的话建议开，长线可以关）':
        'Filled / partially filled (recommended for intraday, can be off for long-term)',
    '价格 / 指标预警': 'Price / Indicator Alert',
    '预警中心里「到价 / 上穿下穿 / 指标信号」命中':
        'Triggered when a "price level / cross / indicator signal" alert fires in Alert Center',
    '行情停更 / 断线': 'Feed Stalled / Disconnected',
    '交易时段里 K 线 N 秒没更新（登录掉线最常见）':
        'No K-line update for N seconds during trading hours (usually a login disconnect)',
    '定时任务失败': 'Scheduled Task Failed',
    '不看界面也能知道任务挂了（推送里带错误原文）':
        'Know a task failed without watching the UI (push includes the original error)',
    '持仓浮亏超阈值': 'Position Floating Loss Above Threshold',
    '单个持仓浮亏占市值超过阈值（默认 5%）—— 该减仓时提醒你':
        'Floating loss of a position exceeds the threshold percentage of market value (default 5%) — a reminder to reduce',
    '浮亏占市值': 'Floating loss % of market value',
    '挂单超时未成交': 'Order Unfilled After Timeout',
    '限价单挂了 N 分钟还没成交（默认 10 分钟）':
        'Limit order unfilled after N minutes (default 10 minutes)',
    '等待时长': 'Wait time',
    '交易连接掉线': 'Trading Connection Lost',
    '天勤 / 富途从「已连接」变成断开（下单会失败，先提醒你）':
        'TqSdk / Futu changes from connected to disconnected (orders will fail; reminds you first)',
    '策略实盘启停': 'Live Strategy Started / Stopped',
    '启动 / 停止策略实盘时推一条（确认"到底有没有跑起来"）':
        'Push one message when a live strategy starts / stops (confirm it is actually running)',
    '策略实盘异常': 'Live Strategy Error',
    '子进程报错 / 异常退出 / 启动失败（带错误原文）':
        'Child process error / abnormal exit / start failure (with original error)',
    '策略回撤超阈值': 'Strategy Drawdown Above Threshold',
    '实盘净值回撤超过阈值（默认 10%，需要账户有净值数据）':
        'Live equity drawdown exceeds the threshold (default 10%, requires account equity data)',
    '回撤': 'Drawdown',
    '回测完成': 'Backtest Completed',
    '单策略回测跑完推一条（长回测时可以去干别的）':
        'Push when a single-strategy backtest finishes (you can do something else during long runs)',
    '参数优化完成': 'Optimization Completed',
    '参数优化 / 网格搜完推一条（带最优组的核心指标）':
        'Push when parameter optimization / grid search finishes (with key metrics of the best set)',
    '重要宏观临近': 'Important Macro Event Approaching',
    '财经日历里「重要」事件 N 分钟内开始（默认 15 分钟）':
        'A "high importance" economic calendar event starts within N minutes (default 15 minutes)',
    '提前': 'Lead time',
    '自选 / 持仓相关新闻': 'Watchlist / Position News',
    '快讯 / 要闻里命中自选或持仓的标题（同一 条只推一次）':
        'Flash news / headlines matching watchlist or positions (each item is pushed once)',
    '后台异常': 'Background Error',
    '刷新失败 / 索引重建失败等内部错误':
        'Internal errors such as refresh failure / index rebuild failure',
    '外部信号': 'External Signal',
    '外部脚本 / 交易系统通过本机回环 webhook 推送的信号':
        'Signals pushed by external scripts / trading systems via loopback webhook',

    // ---------------------------------------------------------------- 图表配置
    '恢复上次会话': 'Restore Last Session',
    '启动时重新打开上次的图表 tab（崩溃 / 重启不丢工作区）':
        'Reopen the previous chart tabs on startup (workspace survives crashes / restarts)',
    '恢复当前页面默认值': 'Restore Defaults for This Page',
    '只恢复「图表配置」页的设置，不影响图表颜色 / 模拟账户 / 主题':
        'Only restores settings on the "Chart Configuration" page; chart colors / simulated account / theme are unaffected',
    '期货历史长度': 'Futures History Load Length',
    '无限历史能在左加载的总根数（需 ≥ 数据长度；相等 = 无限历史）':
        'Total bars that can be loaded to the left in unlimited-history mode (must be ≥ data length; equal = unlimited history)',
    '6000（默认）': '6000 (default)',
    '期货数据长度': 'Futures Data Length',
    '设置获取期货K线数据的长度（根数），越大加载越慢':
        'Number of bars fetched for futures K-line data; larger values load more slowly',
    '3000（默认）': '3000 (default)',
    '持仓线': 'Position Line',
    '在图表上显示持仓成本线（多仓绿 / 空仓红，含天勤模拟与本地模拟）':
        'Show average position cost line on charts (long green / short red, for both TqSdk paper and local simulation)',
    '挂单线 / 平仓线': 'Pending Order / Close Line',
    '在图表上显示未成交委托的价格（开仓=挂单线，平仓=平仓线；天勤模拟 / 本地模拟都显示）':
        'Show prices of unfilled orders on charts (open = pending line, close = close line; shown for both TqSdk paper and local simulation)',
    '指标标签样式': 'Indicator Legend Style',
    '经典 = 当前指标标签；TradingView = 指标名称 + 参数 + 各条线数值，鼠标悬停显示操作按钮（所有图表统一生效）':
        'Classic = current indicator legend; TradingView = indicator name + parameters + line values, with action buttons on hover (applies to all charts)',
    '经典（当前）': 'Classic (current)',
    'TradingView（名称 + 参数 + 线值）': 'TradingView (name + params + line values)',
    '水印': 'Watermark',
    '在**所有图表**中央显示半透明水印（打开着的图表立即生效）':
        'Show a translucent watermark in the center of **all charts** (applies immediately to open charts)',
    '水印内容': 'Watermark Content',
    '代码 = 合约代码（如 SHFE.rb2612）；名称 = 行情报价里的名称':
        'Code = contract code (e.g. SHFE.rb2612); Name = name from market quotes',
    '代码': 'Code',
    '名称': 'Name',
    '商品搜索显示': 'Symbol Search Display',
    '只对**实时图表**生效（本地图表没有行情名称）：代码 = SHFE.rb2612；合约 = 行情报价里的合约名称':
        'Only applies to **real-time charts** (local charts have no quote names): Code = SHFE.rb2612; Contract = contract name from market quotes',
    '合约': 'Contract',
    '画线菜单翻译': 'Drawing Menu Language',
    '画线对象右键菜单（颜色 / 线型 / 删除等）的显示语言；默认中文':
        'Display language of the drawing context menu (color / line style / delete, etc.); Chinese by default',
    '中文': 'Chinese',
    '英文': 'English',
    '画线默认样式': 'Default Drawing Style',
    '默认画线颜色': 'Default Drawing Color',
    '新建画线（趋势线 / 水平线 / 画笔等）的默认颜色；也可在图上画线悬停样式条点「默认」保存':
        'Default color for new drawings (trend line / horizontal line / brush, etc.); can also be saved via "Default" in the hover style bar on a drawing',
    '默认颜色': 'Default color',
    '默认线型': 'Default Line Style',
    '新建画线的默认线型（实线 / 点线 / 虚线 / 长虚线 / 稀疏点线）':
        'Default line style for new drawings (solid / dotted / dashed / long dash / sparse dot)',
    '实线': 'Solid',
    '点线': 'Dotted',
    '虚线': 'Dashed',
    '长虚线': 'Long dash',
    '稀疏点线': 'Sparse dot',
    '默认线宽': 'Default Line Width',
    '新建画线的默认线宽（1–12 px）': 'Default line width for new drawings (1–12 px)',
    '默认线条透明度': 'Default Line Opacity',
    '新建画线的默认线条不透明度（5%–100%；也可在样式条调整后点「默认」保存）':
        'Default line opacity for new drawings (5%–100%; can also be saved via "Default" after adjusting in the style bar)',
    '默认填充透明度': 'Default Fill Opacity',
    '新建填充类画线（矩形 / 通道 / 仓位等）的默认填充不透明度（5%–100%）':
        'Default fill opacity for new filled drawings (rectangle / channel / position, etc.) (5%–100%)',
    '恢复画线默认样式': 'Restore Default Drawing Style',
    '恢复默认颜色 #1E80F0 / 实线 / 4 px / 透明度 100%':
        'Restore default color #1E80F0 / solid / 4 px / opacity 100%',
    '画线工具默认样式 / 参数': 'Drawing Tool Default Style / Parameters',
    '已保存 {count} 个工具的独立默认值：{tools}（样式条「默认」按钮保存；未设置时用全局默认样式兜底）':
        'Saved per-tool defaults ({count}): {tools} (saved via the "Default" button in the style bar; falls back to global default style when unset)',
    '按工具独立保存的默认样式与参数（样式条「默认」按钮保存；未设置时用全局默认样式兜底）':
        'Default styles and parameters saved independently per tool (saved via the "Default" button in the style bar; falls back to global default style when unset)',
    '清除画线工具默认': 'Clear Drawing Tool Defaults',
    '画线工具默认值管理': 'Drawing Tool Defaults Manager',
    '添加 / 管理画线工具默认值': 'Add / Manage Drawing Tool Defaults',
    '选择画线工具添加默认值；每个工具可编辑颜色 / 线型 / 线宽与全部参数，也可单独清除。':
        'Choose a drawing tool to add defaults; each tool supports color / line style / width and all parameters, and can be cleared individually.',
    '添加工具默认': 'Add Tool Defaults',
    '默认 · {name}': 'Default · {name}',
    '覆盖全局默认样式；': 'Overrides global default style; ',
    '已保存参数：{keys}': 'saved params: {keys}',
    '仅样式（未保存额外参数）': 'style only (no extra params saved)',
    '覆盖全局默认样式；已保存参数：{keys}': 'Overrides global default style; saved params: {keys}',
    '覆盖全局默认样式；仅样式（未保存额外参数）':
        'Overrides global default style; style only (no extra params saved)',
    '参数…': 'Params…',
    '清除此工具': 'Clear This Tool',
    '该工具没有可编辑参数': 'This tool has no editable parameters',
    '默认图表样式': 'Default Chart Style',
    '全局默认图表样式': 'Global Default Chart Style',
    '新图表自动继承；单图可在「图表设置」中覆盖':
        'New charts inherit these; each chart can override them in "Chart Settings"',
    '所有图表默认继承；每张图可在图表设置中单独覆盖。含坐标轴、网格、背景、蜡烛、十字线、水印、叠加层、模板等':
        'Inherited by all charts by default; each chart can override individually in Chart Settings. Includes axes, grid, background, candles, crosshair, watermark, overlays, templates, etc.',
    '编辑默认样式…': 'Edit Default Style…',
    '默认价格坐标': 'Default Price Scale',
    '默认时区': 'Default Timezone',
    '新图表默认使用的时间区（之后可在单张图的「图表设置 → 商品代码」单独修改）；中文默认东八区，英文默认 UTC': 'Default timezone for new charts (can be changed per chart in Chart Settings → Symbol); defaults to UTC+8 for Chinese and UTC for English',
    '信息提醒自动关闭': 'Info Banner Auto-Close',
    '{n} 秒': '{n} s',
    '图表右上角信息提醒的倒计时关闭时间（10–60 秒；也可以直接点提醒上的 × 关闭）':
        'Countdown auto-close time for chart top-right info banners (10–60 seconds; click × to close immediately)',
    '新图表默认的价格坐标（普通 / 对数 / 百分比 / 实际对数）':
        'Default price scale for new charts (Normal / Logarithmic / Percentage / Actual Log)',
    '普通': 'Normal',
    '对数': 'Logarithmic',
    '百分比': 'Percentage',
    '实际对数': 'Actual Log',
    '默认背景类型': 'Default Background Type',
    '新图表默认背景：默认（无背景色）/ 单色 / 渐变':
        'Default background for new charts: Default (no background color) / Solid / Gradient',
    '单色': 'Solid',
    '渐变': 'Gradient',
    '默认颜色（原图表颜色）': 'Default Colors (formerly Chart Colors)',
    '鼠标标签颜色': 'Crosshair Label Color',
    '设置鼠标悬停时标签的背景颜色':
        'Background color of labels shown on mouse hover',
    '十字线样式': 'Crosshair Style',
    '鼠标十字线预设（常规 / TradingView / 原生 / 霓虹 / 细点线）':
        'Crosshair preset (Classic / TradingView / Native / Neon / Fine Dotted)',
    '常规（跟随深/浅主题）': 'Classic (follows dark / light theme)',
    'TradingView 紫色宽线': 'TradingView purple wide line',
    'pylightcharts 原生': 'pylightcharts native',
    '霓虹青色': 'Neon cyan',
    '细点线': 'Fine dotted',
    '上涨颜色': 'Up Color',
    '设置K线上涨时的颜色（阳线）': 'Color for rising candles (bullish)',
    '下跌颜色': 'Down Color',
    '设置K线下跌时的颜色（阴线）': 'Color for falling candles (bearish)',
    '指标刷新': 'Indicator Refresh',
    '指标/策略图表更新频率': 'Indicator / Strategy Chart Update Rate',
    '主图 / 副图 / VP / 表格，以及策略 Strategy.__init__ 里的指标重算，全部按这一个频率更新（10–3000ms；实际最快受 500ms 看盘节拍限制）。策略逻辑 next 的频率由「新K线next / on_close」决定，不单独占用刷新频率。':
        'Main chart / sub charts / VP / tables and indicator recalculation in strategy Strategy.__init__ all update at this rate (10–3000 ms; actual minimum is limited by the 500 ms market tick). Strategy next logic frequency is controlled by "new-bar next / on_close" and does not add to this refresh rate.',
    'VP / 表格只在新 K 线更新': 'Update VP / Tables Only on New Bars',
    '开启后 VP 图 / 动态表格只在出现新 K 线时更新（默认关闭 = 按上面的统一频率刷新；开启后开销最低）':
        'When on, VP charts / dynamic tables update only when a new bar appears (default off = refresh at the unified rate above; lowest overhead when on)',
    'K 线推送': 'K-line Push',
    'K 线不受指标刷新设置影响，始终保持即时推送':
        'K-lines are not affected by the indicator refresh setting and are always pushed immediately',

    // ---------------------------------------------------------------- 模拟账户
    '账户设置': 'Account Settings',
    '回放带策略时：初始资金 / 保证金率 / 手续费 / 合约乘数 跟随策略的 minibt 配置；这里用于手动交易 / 无策略回放。':
        'When replaying with a strategy: initial capital / margin rate / commission / contract multiplier follow the strategy minibt config; these settings apply to manual trading / replay without a strategy.',
    '账户初始现金': 'Initial Cash',
    '选 10 万 ~ 100 万，或直接在框里填任意金额（应用后按新金额重置账户 ✓）':
        'Choose 100K–1M, or enter any amount directly (applying resets the account with the new amount ✓)',
    '10 万': '100K',
    '20 万': '200K',
    '30 万': '300K',
    '50 万': '500K',
    '80 万': '800K',
    '100 万': '1M',
    '本地模拟账户的初始现金（可以直接填任意金额 ✓）':
        'Initial cash of the local simulated account (any amount can be entered ✓)',
    '交易手续费用': 'Trading Commission',
    '只能设置其中之一：固定每手 / 成交额百分比':
        'Only one mode applies: fixed per lot / percentage of turnover',
    '固定手续费用（每手）': 'Fixed Fee (per lot)',
    '百分比手续费用（成交额 %）': 'Percentage Fee (turnover %)',
    '百分比手续费（%）': 'Percentage Fee (%)',
    '固定手续费（元 / 手）': 'Fixed Fee (CNY / lot)',
    '例：0.5 表示成交额的 0.5%': 'Example: 0.5 means 0.5% of turnover',
    '例：5 表示每手 5 元': 'Example: 5 means 5 CNY per lot',
    '成交额的百分之几（0.5 = 0.5%）': 'Percentage of turnover (0.5 = 0.5%)',
    '每手固定多少钱': 'Fixed amount per lot',
    '刷新分析': 'Refresh Analysis',
    '重置模拟账户': 'Reset Simulated Account',
    '账户概况': 'Account Overview',
    '账户权益': 'Account Equity',
    '平仓盈亏': 'Realized P&L',
    '手续费': 'Commission',
    '成交次数': 'Trades',
    '平仓次数': 'Closed Trades',
    '盈利次数': 'Winning Trades',
    '账户权益曲线': 'Account Equity Curve',
    '各品种累计盈亏': 'Cumulative P&L by Symbol',
    '各品种统计': 'Statistics by Symbol',
    '品种': 'Symbol',
    '交易次数': 'Trades',
    '胜率': 'Win Rate',
    '净盈亏': 'Net P&L',
    '还没有成交，权益曲线为空': 'No trades yet; equity curve is empty',
    '还没有平仓记录（平仓后这里会出现累计盈亏曲线）':
        'No closed trades yet (cumulative P&L curves appear here after closing)',
    '暂无成交记录': 'No trade records yet',
    '正在加载图表配置…': 'Loading chart settings…',
    '图表配置模块加载失败，请重试':
        'Failed to load the chart settings module. Please retry.',
    '正在加载设置子页…': 'Loading settings page…',
    '设置子页模块加载失败，请重试':
        'Failed to load the settings page module. Please retry.',
    '刷新覆盖信息': 'Refresh Override Info',
    '本地覆盖管理': 'Local Override Management',
    '清除所选市场覆盖': 'Clear Selected Market Override',
    '恢复全部内置': 'Restore All Built-in',
    '导入交易日历覆盖': 'Import Trading Calendar Override',
    '类型': 'Type',
    '条数': 'Count',
    '天': 'days',
    '年份': 'Years',
    '范围': 'Range',
    '与内置重合': 'Duplicate with built-in',
    '内置 diff': 'Built-in diff',
    '新增': 'New',
    '覆盖': 'Overwrite',
    '内置保留': 'Built-in kept',
    '天（导入后会覆盖内置同一日期）':
        ' days (overrides the same built-in date)',
    '格式错误': 'Invalid format',
    '与内置节假日 / 半日市重合':
        'Duplicates a built-in holiday / half day',
    '新增日期': 'New date',
    '其余': 'more',
    '取消': 'Cancel',
    '确认导入': 'Confirm Import',
    '日期格式有误，请修正后再导入':
        'Invalid dates; fix them before importing',
    '导入覆盖 JSON…': 'Import Override JSON…',
    '本地覆盖': 'Local override',
    '读取交易日历文件失败': 'Failed to read the trading calendar file',
    '交易日历 JSON 解析失败': 'Failed to parse the trading calendar JSON',
    '交易日历 JSON 里没有可用日期':
        'No usable dates in the trading calendar JSON',
    '懒加载预取命中率': 'Lazy-load prefetch hit rate',
    '命中': 'hits',
    '未命中': 'misses',
    '预取请求': 'requests',
    '最近失败记录': 'Recent failures',
    '暂无失败记录': 'No failures recorded',
    '查看全部': 'View all',
    '导出失败记录': 'Export failures',
    '关闭弹窗': 'Close',
    '客户端失败记录': 'Client failures',
    'A股': 'A-shares',
    '港股': 'Hong Kong',
    '美股': 'US',
    '节假日': 'Holidays',
    '半日市': 'Half days',
    '本地覆盖：': 'Local override: ',
    '（已存在）': ' (exists)',
    '（暂无）': ' (none)',
    ' · 更新于 ': ' · updated ',
    ' · 来源 ': ' · source ',
    '本地覆盖：~/.minibt/market_calendar_overrides.json（暂无）':
        'Local override: ~/.minibt/market_calendar_overrides.json (none)',
    '优先级：内置 market_holidays.json → 本地覆盖（~/.minibt/market_calendar_overrides.json）→ 数据源节假日设置':
        'Priority: built-in market_holidays.json → local override '
        + '(~/.minibt/market_calendar_overrides.json) → data-source holiday settings',
    '清除所选市场的本地覆盖，或导入 JSON（日期数组或按市场映射）':
        'Clear the selected market local override, or import JSON '
        + '(date array or market map)',

    // ---- Phase 10 settings additions ----
    '峰值': 'Peak',
    '近 30 天最大回撤': '30-day max drawdown',
    '多个用逗号分隔（如「降息,抛储,碳酸锂」）': 'Separate multiple values with commas (e.g. "rate cut, reserve release, lithium carbonate")',
    '还没有采样（要连上交易账户、跑一会儿才有点）；': 'No samples yet (connect a trading account and run for a while);',
    '（缺 2027+）': '(missing 2027+)',
    '编辑器里能用的 {v1} 组键位': '{v1} shortcut groups available in the editor',
    '当前 {v1}': 'Current {v1}',
    '清空已记住': 'Clear remembered',
    '恢复表单默认值并清除本面板记住的值': 'Reset the form to defaults and clear values remembered by this panel',
    '启动策略实盘（只允许限价单）': 'Start live strategy trading (limit orders only)',
    '这里删掉「空会话」和「内容完全重复」的（每组保留最新一条）': 'Delete empty sessions and exact duplicates (keep the newest entry in each group)',
    '点「默认颜色」恢复主题配色': 'Click "Default colors" to restore the theme palette',
    '本地图表可以多开：一个页面放一个策略，': 'Multiple local charts can be opened: one strategy per page, ',
    '（Windows / Linux 键位；macOS 上 Ctrl 换成 Cmd）': '(Windows / Linux keys; on macOS use Cmd instead of Ctrl)',
    '（macOS 键位：Cmd / Option；F 键可配合 Fn 使用）': '(macOS keys: Cmd / Option; F keys may require Fn)',
    '· 更新于 {v1}': '· Updated {v1}',
    '· 今日 {v1}': '· Today {v1}',
    '· 回撤 {v1}': '· Drawdown {v1}',
    '· 峰值 {v1}': '· Peak {v1}',
    '· 近 30 天最大回撤 {v1}': '· 30-day max drawdown {v1}',
    '缓存保留最近 {v1} 天的讯息 / 日历（30~90 天；重启后仍可回看）': 'Cache keeps the latest {v1} days of news / calendar (30-90 days; still available after restart)',
    '空会话': 'Empty sessions',
};

/**
 * 取当前语言下的设置页文案。
 *
 * - `zh`：直接返回（把 `{name}` 占位换成本次参数）；
 * - `en`：先用参数填充占位，再交给 DOM 翻译层（页面词典 → UI_EN → 模板）；
 *   翻译层不可用时退回 `SETTINGS_EN` 直接查表。
 */
export function settingsT(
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
    const dict = getLazyEnDict('settings');
    const hit = dict[filled] ?? dict[raw];
    return hit === undefined ? filled : hit;
}
