/**
 * 登录框（login-dialog.ts：期货 / 股票 / 加密 / CTP / XTP）中→英 UI 词典（Phase 2）✓
 *
 * - 静态文本节点 / title / placeholder 由 DOM 翻译层按本词典翻译；
 * - 动态拼接（缺失字段提示、重连倒计时）用 `loginT()` 先翻译再拼接；
 * - 后端返回的登录状态正文保持原文（Phase 9 统一收口）。
 */
import { getAppLanguage } from '../app-language';

export const LOGIN_EN: Record<string, string> = {
    // ---------------------------------------------------------------- 通用 / 标签页
    '关闭（不登录也能继续用离线功能 ✓）': 'Close (offline features still work without logging in ✓)',
    '期货登录': 'Futures',
    '股票登录': 'Stocks',
    '加密行情': 'Crypto',
    '期货柜台': 'CTP',
    '股票柜台': 'XTP',
    '期货登录（离线也能打开本框 ✓）': 'Futures Login (works offline too ✓)',
    '股票登录（离线也能打开本框 ✓）': 'Stocks Login (works offline too ✓)',
    '加密行情（离线也能打开本框 ✓）': 'Crypto Market Data (works offline too ✓)',
    '期货柜台（离线也能打开本框 ✓）': 'Futures Counter (works offline too ✓)',
    '股票柜台（离线也能打开本框 ✓）': 'Stocks Counter (works offline too ✓)',
    '登录': 'Log In',
    '连接': 'Connect',
    '取消': 'Cancel',
    '关闭': 'Close',
    '确定': 'OK',
    '连接行情（后台连接，成功后会提示 ✓）':
        'Connect to market data (connects in background; notifies on success ✓)',
    '实盘登录': 'Live Login',
    '还缺：': 'Missing: ',

    // ---------------------------------------------------------------- 期货（天勤）
    '请登录您的天勤期货账号（已连接时再登录 = 切换账户，会重新订阅行情）':
        'Log in to your Tianqin futures account (logging in again while connected switches the account and resubscribes to market data)',
    '请输入密码': 'Enter password',
    '密码': 'Password',
    '显示 / 隐藏密码': 'Show / hide password',
    '手机号 / 邮箱': 'Phone / email',
    '勾选后记住用户名 / 密码 / 期货公司 / 资金账号（交易密码永不保存）':
        'Remember username / password / futures broker / fund account (trading password is never saved)',
    '启动时自动登录天勤行情（快期模拟；需要先勾选「记住密码」并保存账号密码）；使用实盘账户每次重启会自动取消勾选，实盘账户仍需手动登录':
        'Auto-login to Tianqin market data on startup (KQ simulated; requires "Remember password" with saved credentials). Live accounts are unchecked on every restart and must log in manually',
    '实盘账户说明 / 免责声明': 'Live account notes / disclaimer',
    '记住密码': 'Remember Password',
    '启动时自动登录': 'Auto-Login on Startup',
    '使用实盘账户': 'Use Live Account',
    '帮助': 'Help',
    '例如 H宏源期货': 'e.g. Hongyuan Futures',
    '实盘必须填写期货公司（如 H宏源期货）':
        'Futures broker is required for live trading (e.g. Hongyuan Futures)',
    '实盘资金账号': 'Live Fund Account',
    '交易密码': 'Trading Password',
    '交易密码不保存，每次登录都要重新输入':
        'Trading password is not saved and must be entered every time',
    '期货公司': 'Futures Broker',
    '资金账号': 'Fund Account',
    '用户名': 'Username',
    '登录密码': 'Login Password',
    '交易密码（每次都要输入）': 'Trading Password (required each time)',
    '将断开当前账户并重新订阅，确认？': 'Disconnect the current account and resubscribe?',
    '同一组账户不会重连；换账户后图表会自动补齐数据':
        'The same account set will not reconnect; charts refill data after switching accounts',

    // ---------------------------------------------------------------- 加密行情
    '币安公开行情（': 'Binance public market data (',
    '不需要账号 / API Key': 'no account / API key required',
    '，当前只读）。': ', read-only).',
    '国内直连受限时请填代理（HTTP 代理），或设':
        'If direct access is restricted, set an HTTP proxy or set',
    '订阅现货行情': 'Subscribe to spot market data',
    '订阅U 本位永续行情': 'Subscribe to USD-margined perpetuals market data',
    '订阅币本位行情': 'Subscribe to coin-margined market data',
    '现货': 'Spot',
    'U 本位永续': 'USD-M Perpetuals',
    '币本位': 'Coin-M',
    '启用币安行情（多选可同时连 ✓）': 'Enable Binance market data (multiple selections can connect together ✓)',
    '启用欧易 OKX行情（多选可同时连 ✓）':
        'Enable OKX market data (multiple selections can connect together ✓)',
    '启用Bybit行情（多选可同时连 ✓）':
        'Enable Bybit market data (multiple selections can connect together ✓)',
    '币安': 'Binance',
    '欧易 OKX': 'OKX',
    '勾选后 desk 启动时自动连接当前选择的加密行情（交易所 / 市场 / 代理按这里保存的值 ✓）':
        'Auto-connect to the selected crypto market data on desk startup (exchange / market / proxy use the values saved here ✓)',
    'http://127.0.0.1:7890（可留空）': 'http://127.0.0.1:7890 (optional)',
    '测试连接': 'Test Connection',
    '拉一次币安合约清单 + 一条报价（几秒）':
        'Fetch the Binance instrument list and one quote (takes a few seconds)',
    '交易所': 'Exchange',
    '市场': 'Market',
    '代理': 'Proxy',
    '刷新间隔（秒）': 'Refresh Interval (s)',

    // ---------------------------------------------------------------- 期货柜台（CTP）
    '国内期货柜台': 'Domestic futures counter',
    '（SimNow / 期货公司仿真或实盘）': ' (SimNow / broker simulation or live)',
    '本版': 'This version',
    '只接行情': 'connects market data only',
    '；行情默认仍走': '; market data still defaults to',
    '天勤': 'Tianqin',
    '，CTP 作为第二路 ✓': ', with CTP as the secondary source ✓',
    '需要先装': 'Install',
    '（或': '(or',
    '投资者账号': 'Investor Account',
    '流文件目录（可留空）': 'Flow File Directory (optional)',
    '交易前置（可留空 = 同行情前置）':
        'Trading Front (optional = same as market front)',
    'AppID（认证用，可留空）': 'AppID (optional)',
    '授权码（可留空）': 'Auth Code (optional)',
    '勾选后记住密码（和天勤一致；不勾则每次输入）':
        'Remember password (same as Tianqin; if unchecked, enter each time)',
    '交易通道是**骨架**：没有真实 SimNow / 期货公司账号联调前，请保持不勾（只接行情）':
        'Trading channel is a skeleton: before joint testing with a real SimNow / broker account, keep this off (market data only)',
    '启用交易（未联调，谨慎）': 'Enable Trading (not integrated; use with caution)',
    '真连一次（登录 + 查合约数），几秒后自动断开':
        'Make a real connection (login + count instruments) and disconnect after a few seconds',
    '行情前置': 'Market Front',
    '经纪商代码': 'Broker ID',
    '流文件目录': 'Flow File Directory',
    '交易前置': 'Trading Front',
    '授权码': 'Auth Code',
    '认证 Key': 'Auth Key',
    '交易市场': 'Trading Market',

    // ---------------------------------------------------------------- 股票柜台（XTP）
    '中泰': 'Zhongtai',
    '股票柜台（openctp CTPAPI 兼容）。': ' stock counter (openctp CTPAPI compatible).',
    '只做交易': 'Trading only',
    '，行情仍走富途；仿真账号到': ', market data still uses Futu; register a simulation account at',
    '注册 ✓': ' ✓',
    '首次使用：': 'First use:',
    '（并把 dict.csv 放到运行目录）': '(and put dict.csv in the working directory)',
    'AppID（可留空）': 'AppID (optional)',
    '认证 Key（可留空）': 'Auth Key (optional)',
    'SSE:SH,SZSE:SZ（可留空）': 'SSE:SH,SZSE:SZ (optional)',
    '勾选后记住密码（和天勤一致）': 'Remember password (same as Tianqin)',
    '测试交易登录': 'Test Trading Login',
    '只测 XTP 交易通道（几秒），不改任何状态':
        'Test the XTP trading channel only (a few seconds) without changing any state',
    '交易所映射': 'Exchange Map',

    // ---------------------------------------------------------------- 股票（富途）
    '请先启动并登录': 'First start and log in to',
    '，再连接本机网关。': ', then connect to the local gateway.',
    'A 股行情权限可在富途牛牛免费申请 ✓':
        'A-share market data permissions can be applied for free in moomoo/Futu ✓',
    '勾选后使用**富途官方账户**（模拟 / 真实）；不勾则用本地记账账户':
        'Use the official Futu account (simulated / real); if unchecked, use the local bookkeeping account',
    '启用交易（富途账户）': 'Enable Trading (Futu Account)',
    '模拟交易': 'Simulated Trading',
    '真实交易': 'Live Trading',
    '沪深市场': 'CN Market',
    '香港市场': 'HK Market',
    '美国市场': 'US Market',
    '日本市场': 'JP Market',
    '只探端口（几毫秒），确认 OpenD 是否在跑':
        'Probe the port only (a few ms) to check whether OpenD is running',
    'FutuOpenD 连接教程（下载 / 安装 / 登录三步）':
        'FutuOpenD Connection Guide (download / install / log in)',
    '网关地址': 'Gateway Host',
    '网关端口': 'Gateway Port',
    '交易环境': 'Trading Environment',
    '将连接富途真实交易账户，确认继续？':
        'You are about to connect a real Futu trading account. Continue?',

    // ---------------------------------------------------------------- FutuOpenD 教程 / 帮助弹窗
    'FutuOpenD 股票行情连接教程': 'FutuOpenD Stock Market Data Connection Guide',
    '1. 打开富途官网，下载并安装': '1. Open the Futu website, download and install the',
    '客户端：': 'client:',
    '2. 注册 / 登录 FutuOpenD，并保持客户端处于登录状态（不要关闭）。':
        '2. Register / log in to FutuOpenD and keep the client logged in (do not close it).',
    '3. 回到 minibt desk 股票登录窗口，点「测试连接」通过后，再点「登录」。':
        '3. Return to the minibt desk stocks login window, pass "Test Connection", then click "Log In".',
    '打开下载页面': 'Open Download Page',
    '不打开网页，直接关窗': 'Close the dialog without opening the web page',

    // ---------------------------------------------------------------- 状态 / 重连
    '行情源连接异常': 'Market data connection error',
    '（正在重试…）': '(retrying…)',
    '（{seconds}s 后自动重试）': '(auto-retry in {seconds}s)',
    '登录天勤（快期模拟 / 实盘 ✓）': 'Log in to Tianqin (KQ simulated / live ✓)',
    '连接 FutuOpenD 网关（后台连接 ✓）': 'Connect to the FutuOpenD gateway (in background ✓)',
    '连接 CTP 期货柜台行情（只读 ✓）': 'Connect to CTP futures counter market data (read-only ✓)',
    '连接 XTP 股票柜台交易（行情仍用富途 ✓）':
        'Connect to XTP stock counter trading (market data still uses Futu ✓)',
    '连接加密公开行情（只读 ✓）': 'Connect to public crypto market data (read-only ✓)',

    // ---- Phase 10 login dialog additions ----
    '宏源期货': 'Hongyuan Futures',
    '徽商期货': 'Huishang Futures',
    '银河期货': 'Galaxy Futures',
    '{v1}（离线也能打开本框 ✓）': '{v1} (opens offline in this dialog too ✓)',
    '启用{v1}行情（多选可同时连 ✓）': 'Enable {v1} quotes (multiple can be connected ✓)',
    '订阅{v1}行情': 'Subscribe to {v1} quotes',
};

export function loginT(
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
    const hit = LOGIN_EN[filled] ?? LOGIN_EN[raw];
    return hit === undefined ? filled : hit;
}
