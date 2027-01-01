# -*- coding: utf-8 -*-
"""生命周期命令（P3-1：Desk.close 优雅退出拆出）。
旧 Desk.close 经由 mixin 继续可用；不改变默认关闭顺序 / 幂等语义。
"""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Any

from .app_helpers import TICK_MS
from .feeds import BaseFeed, FuturesFeed, StockFeed
from .perf import PerfMonitor
from .feed_health import FeedHealthManager
from .feed_recovery import FeedRecoveryManager

__all__ = ['LifecycleCommands']


class LifecycleCommands:
    def _init_state(self, *, title: str, theme: str | None, size,
                    browser: bool, port: int, offline: bool, address: str,
                    allow_trading: bool, log_to_stdout: bool) -> None:
        """P3-1: Desk 初始化状态块（保持原字段顺序与默认值）。

        由 ``Desk.__init__`` 调用；拆出后仍未改变任何公共属性与默认行为。
        """
        self._boot_marks: dict[str, Any] = {}
        self.title = title
        # ★ 应用主题**本地持久化**（用户 2026-11-27 / 2026-12-18）：
        #   `theme=None`（命令行 / GUI 默认未显式指定）→ 用上次关程序时保存的
        #   `settings.app_theme`；只有显式传 `theme='light'` 之类才覆盖保存值。
        #   `QtWebEngine` 里 `file://` 的 localStorage 不落盘 → 只能存后端 ✓
        self.theme = self.load_saved_theme(theme)
        self.size = tuple(size)
        self.browser = bool(browser)
        self.port = int(port)
        self.offline = bool(offline)
        #: 运行日志是否同时打印到终端（`--quiet` / `--check --json` 关掉 ✓；
        #: 必须在 `__init__` 里就生效 —— 桥启动日志在构造期就打出来了 ✓）
        self.log_to_stdout = bool(log_to_stdout)
        #: 是否还推给前端（日志页 / 底部面板；`--no-ui-log` 关掉 ✓）
        self.log_to_ui = True
        #: 期货 / 股票都没连上（`minibt desk` 直接启动）→ 首页不加载，
        #: 初始化打开本地图表 ✓（不要和 `--offline` 演示数据混在一起）
        self.no_service = False
        #: 首页当前是否可见（可见才刷新 home 补丁 ✓）
        self._home_active = False
        #: 首页账户卡当前选中的模拟账户：futures / stocks
        self._home_account_kind = 'futures'
        #: ★ 账户 key 必须**每实例独立**（写成类属性会跨实例串号 ✗）
        self._account_kind = ''
        self._home_key = ''
        self._account_keys: dict[str, str] = {}
        #: 首页账户概览 / 实时图表里**最近一次切的账户** → 新开实时图表用它起步
        self._default_account_key = ''
        self._home_at = 0.0
        #: 首页「主力」点开时天勤合约还没就绪 → 2 秒后自动重查 ✓
        self._home_main_retry_exchange = ''
        self._home_main_retry_at = 0.0
        #: 登录线程建好 api 后把「连上之后要刷什么」交给主线程（tick 执行 ✓）
        self._after_connect_pending = None
        #: 已摘下来、等待行情泵释放锁后再关闭的旧连接（避免并发 close ✓）
        self._retired_feeds: list = []
        #: 中国期货节假日识别（休市日不触发僵死重连 ✓）
        self._cn_holidays_enabled = True
        self._futures_creds_invalid = False
        #: 收藏 / 手动加入自选的合约（每次首页刷新都带上 ✓）
        self._home_extra: list[str] = []
        #: 本地 LSP 服务（jedi；编辑器第一次打开时懒启动 ✓）
        self._lsp = None
        #: 后台策略计算的**结果队列**（主线程 `tick` 里应用 ✓）
        #: 策略的 `__init__` 可能很重（Kalman 的 Python 循环）→ 不能占主线程 ✗
        self._strategy_results: list[dict] = []
        #: Phase B：后台策略每拍结果（策略线程 append，主线程 _drain 应用）
        self._strategy_live_results: list[dict] = []
        self._strategy_live_lock = threading.Lock()
        #: Phase B：内置指标 stale-while-refresh 缓存 / 异步完成队列
        self._builtin_async_cache: dict = {}
        self._builtin_async_inflight: dict = {}
        self._builtin_async_done: list = []
        self._builtin_async_lock = threading.Lock()
        #: 正在后台跑的策略任务（job → 元信息；看门狗超时用 ✓）
        self._strat_jobs: dict[int, dict] = {}
        self._strat_lock = threading.RLock()
        #: 超时被暂停的策略文件（path → 时间；重新「加到图表」自动解除）
        self._strat_blocked: dict[str, float] = {}
        #: 最近日志（诊断包用；只留 500 行 ✓）
        from collections import deque as _deque
        self._log_lines = _deque(maxlen=500)
        #: 正在后台跑的策略任务数（>0 时 tick **不碰 tqsdk**，避免跨线程 ✗）
        self._heavy_jobs = 0
        #: 策略后台计算开始的时间（0 = 当前没在算；见 `tick()` 的说明 ✓）
        self._heavy_since = 0.0
        #: 本地图表：**只读策略叠加**（页签 id → [record]）
        #: `record = {name, path, items, groups, symbol, page}`；
        #: 只算 `__init__`（静态线），不跑 `next`、不碰账户 ✓
        self._local_overlays: dict[str, list[dict]] = {}
        #: 实时图表：**只读策略叠加**（页签 id → [record]；同指标一样后台算）✓
        self._realtime_overlays: dict[str, list[dict]] = {}
        #: 只读叠加后台计算结果队列（主线程 `_drain_strategy_results` 应用）
        self._overlay_results: list[dict] = []
        self._overlay_results_lock = threading.Lock()
        self._overlay_jobs: dict[str, int] = {}
        #: 本地图表：**按页**存的指标（页签 id → 格 → 指标列表 ✓）
        #: 多开本地图表时，两份副本加载同一份 CSV 也各自独立 ✓
        self._local_indicators: dict[str, dict[int, list[dict]]] = {}
        #: 本地图表上「加到图表」的策略（CSV 名 → {items,name,path}）✓
        self._local_strategies: dict[str, dict[str, Any]] = {}
        #: 本地图表：策略信号自动交易已执行的信号 id（按 CSV 名）
        self._local_strategy_done: dict[str, set] = {}
        #: 启动时是否直接打开「首页」（只有命令行带账号登录才为 True ✓）
        self.home_on_boot = False
        #: 实盘账户？（实盘的 `get_kline_serial` 会卡几十秒 → spark 等先跳过 ✓）
        self._real_account = False
        #: 行情页拿到的「主力 · 中金所」前 4 个（首页市场全景用 ✓）
        self._main_indices: list[tuple] = []
        #: 正在登录（主线程此时不要碰 tqsdk，否则抢锁卡死 ✗）
        self._login_busy = False
        #: 当前天勤账户指纹 `(用户名, 期货公司, 资金账号)`（换账户时重连 ✓）
        self._account_fp: tuple = ()
        #: 换账户时**待关闭**的旧行情源（主线程关，避免跨线程碰 tqsdk ✗）
        self._old_feed_pending = None
        #: 待连接的行情源（**主线程**执行：tqsdk / futu 只能在创建线程用 ✓）
        self._connect_pending = None
        #: 加密行情只在启动时尝试自动登录一次（避免失败后每拍重试 ✓）
        self._crypto_auto_tried = False
        self._crypto_auto_cfg = None
        #: 取数超时后的「冷静期」（避免每拍都卡在超时上 ✓）
        self._quotes_block_until = 0.0
        self._timeout_seen = 0
        #: 登录连上的 api 专属线程（退出时 close ✓）
        #: 数据请求慢时的「冷静期」（避免每拍都卡在阻塞调用上 ✓）
        self._slow_until = 0.0
        #: 正在回放的合约（这些合约的交易走**本地模拟账户** ✓）
        self.replay_symbols: set = set()
        # ★ 回放里**动过账户**的合约（退出回放 / 关闭 desk 时按当前收盘价平仓 ✓）
        self._replay_open_symbols: set = set()
        #: 现在是不是"前端正在回放"（策略回放要拦手动下单 ✓）
        self._local_replay_active: bool = False
        #: 浏览器壳是否自动打开系统浏览器（`--no-browser` / 扩展托管时设 False ✓）
        self.open_browser = True
        #: 是否允许下单：``allow_trading=False`` 或没接 api → 前端按钮禁用 ✓
        self.trading = bool(allow_trading)
        #: 交易执行器（惰性；P4）
        self.trader = None
        #: 账户面板（11 卡 + 4 表 + 多账户）；惰性建
        self.accounts = None
        #: 合约搜索池（``[{symbol, name, exchange, type}]``；惰性建 ✓）
        self._search_pool: list[dict] = []
        #: 价格预警：``[{id, symbol, price, action, qty, fired}]``
        self.alerts: list[dict] = []
        #: 预警触发 / 过期记录（最多 200 条，随 desk_alerts.json 落盘 ✓）
        self.alert_log: list[dict] = []
        #: 股票 K 线复权方式（none / qfq / hfq；启动时从设置读回 ✓）
        self._chart_adjust = 'none'
        #: 本地 CSV 复权方式（含除权因子时生效；按页覆盖）
        self._chart_local_adjust = 'none'
        #: 本地图表页 → 复权方式（每页独立）
        self._local_adjust: dict[str, str] = {}
        try:
            from . import user_prefs as _prefs
            saved = _prefs.settings() or {}
            saved_adjust = str(saved.get('chart_adjust') or 'none').lower()
            if saved_adjust in ('none', 'qfq', 'hfq'):
                self._chart_adjust = saved_adjust
            saved_local = str(saved.get('chart_local_adjust')
                              or 'none').lower()
            if saved_local in ('none', 'qfq', 'hfq'):
                self._chart_local_adjust = saved_local
        except Exception:                                    # noqa: BLE001
            self._chart_adjust = 'none'
            self._chart_local_adjust = 'none'
        self._alert_seq = 0
        #: 指标线最新值缓存：`(symbol, page, line_key) -> value`（指标线预警用 ✓）
        self._indicator_last_values: dict[tuple[str, str, str], float] = {}
        # ★ 实时预警持久化（和本地预警分文件、分列表 ✓）
        self._load_saved_alerts()
        # ★ A8：启动初始段先建基线，等 live bar 闭合后才评估告警 ✓
        self._alert_warmup = True
        self._dock_at = 0.0
        #: 挂单短缓存：`(view_id, symbol, key, page, cell) -> (at, items)`
        self._orders_cache: dict[tuple, tuple[float, list]] = {}
        #: 分笔结果指纹：`(feed_id, symbol, limit) -> (fp, rows)`
        self._ticks_cache: dict[tuple, tuple[tuple, list[dict]]] = {}
        self.address = address
        # 崩溃日志 / faulthandler（pytest 与 MINIBT_DESK_NO_CRASH_HOOK 下跳过 ✓）
        try:
            from .diagnostics import install_crash_hooks
            install_crash_hooks()
        except Exception:                                    # noqa: BLE001
            ...

        # ★ 全球市场（Yahoo：全球指数 / 外汇 / 期货 / 美债）——**无需登录**
        #   就能用（只读 + 延迟 15~30 分钟）；排在最前面但不抢别的通道 ✓
        #   `offline=True`（测试 / 演示）时不联网：只读上次缓存 ✓
        try:
            from .global_market import GlobalFeed as _GlobalFeed
            self.globals = _GlobalFeed(offline=bool(offline or self.no_service))
        except Exception:                                    # noqa: BLE001
            self.globals = None
        # ★ 实时外汇 / 贵金属（Swissquote BBO）——同样**无需登录**
        #   K 线委托 `self.globals`（Yahoo 历史）；报价是真实时一档 ✓
        try:
            from .fx_feed import FxFeed as _FxFeed
            self.fx = _FxFeed(offline=bool(offline or self.no_service),
                              history=self.globals)
        except Exception:                                    # noqa: BLE001
            self.fx = None
        # ★ MT5（本机终端；没装 / 没登录 → available() False，什么都不会做 ✓）
        try:
            from .mt5_feed import Mt5Feed as _Mt5Feed
            self.mt5 = _Mt5Feed(offline=bool(offline or self.no_service))
        except Exception:                                    # noqa: BLE001
            self.mt5 = None
        # ★ 2026-12-25：IB（Interactive Brokers，本机 Gateway）—— 没开就是
        #   `available() False`，一行数据都不假装 ✓
        try:
            from .ib_feed import IbFeed as _IbFeed
            self.ib = _IbFeed(offline=bool(offline or self.no_service))
        except Exception:                                    # noqa: BLE001
            self.ib = None
        self.feeds: list[BaseFeed] = (
            ([self.globals] if self.globals is not None else [])
            + ([self.fx] if self.fx is not None else [])
            + ([self.mt5] if self.mt5 is not None else [])
            + ([self.ib] if self.ib is not None else []))
        self.futures: FuturesFeed | None = None
        self.stocks: StockFeed | None = None
        #: 加密货币行情（只读；币安 / OKX / Bybit ✓）
        self.cryptos = None
        #: 国内期货柜台行情（CTP，只读；与天勤同属 futures 通道 ✓）
        self.ctp = None
        #: 股票柜台交易通道（XTP，**只做交易**；行情仍用富途 ✓）
        self.stock_trader = None
        #: 交易风控（惰性；规则默认全关 ✓）
        self._risk_manager = None
        #: 行情录制（惰性；命令 record_start / record_stop ✓）
        self._recorder = None
        #: 会话快照（打开的图表 tab；崩溃 / 重启后恢复 ✓）
        self._session_fp = None
        self._session_at = 0.0
        self._session_had_tabs = False
        #: 数据平台后台任务（读全表很慢，不能占主线程 ✓）
        self._datahub_busy = False
        self._datahub_results: list = []
        self._datahub_progress: dict = {}
        self._datahub_progress_at = 0.0
        self._datahub_last_job: dict = {}
        self._datahub_last_estimate: dict = {}
        #: 筛选器后台历史扫描（进度 / 取消 / 结果队列 ✓）
        self._screener_busy = False
        self._screener_results: list = []
        self._screener_progress: dict = {}
        self._screener_progress_at = 0.0
        self._screener_job_id = 0
        self._screener_cancel_event = None
        self._screener_frame_cache: dict = {}
        self._crypto_markets: tuple = ()
        self._crypto_names: tuple = ()
        self._crypto_proxy = ''
        self.watchlist: list[str] = []

        #: 当前筛选（市场 / 类型 / 交易所 / 搜索）
        #:   ``market=''`` = 旧的混排行为（期货 + 股票同排，兼容老前端 ✓）
        self.filter: dict[str, str] = {
            'market': '', 'type': 'FUT', 'exchange': '', 'text': ''}
        #: 前端上报的可见行（增量刷新只推这些 ✓）
        self.visible: list[str] = []
        #: 已打开的看盘 tab → (feed, cycle)
        self.tabs: dict[str, dict[str, Any]] = {}
        #: 用户点「停止加载」的页面（`page/symbol -> at`；重试 / open_chart 清掉）✓
        self._chart_load_cancelled: dict[str, float] = {}
        #: 行情源健康状态（kind → {state, reason, remedy, retry_at, scope}）
        #: 由统一 FeedHealthManager 管理；状态条据此区分数据源失败/网络延迟 ✓
        self._feed_health: dict[str, dict[str, Any]] = {}
        self.feed_health = FeedHealthManager(self)
        #: 断线事件记录 + 恢复后补偿刷新（每拍最多补 1 页，非阻塞）✓
        self.feed_recovery = FeedRecoveryManager(self)
        #: 手动 reconnect_source 触发的连接：失败时弹对应登录框并高亮错误 ✓
        self._reconnect_watch_kind = ''
        #: 手动「强制刷新」的行情源（绕过自动重试暂停开关，只生效一次）✓
        self._feed_force_retry: set[str] = set()
        #: 买卖盘按格订阅：`{页签 id: {格: 合约 / 数据名}}`（👁 打开才推盘口 ✓）
        self._book_watch: dict[str, dict[str, str]] = {}
        #: 二级报价的**焦点合约**（按页记：鼠标最后点的那一格 ✓）
        self._book_focus: dict[str, str] = {}
        self._book_at = 0.0
        #: 后台启动中（不发补丁 → 先攒着）
        self._booted = False
        self._pending: list[Any] = []
        self._tick_at = 0.0
        self._rows_at = 0.0
        #: 首屏/切筛选的取数是否还欠着（flush 之后由 tick 执行 ✓）
        self._reload_pending = False
        #: 合约清单**后台线程**加载（`(generation, rows, error)` ✓）
        self._rows_gen = 0
        self._rows_loading = False
        self._rows_pending = False
        self._rows_label = ''
        self._rows_result = None
        #: 取不到合约的 (类型, 交易所) → 跳过，不再反复请求（用户要求 ✓）
        self._skip_markets: set = set()
        #: 天勤刚登录时符号字典还没下来 → 2 秒后自动重试（不要永久跳过 ✗）
        self._empty_rows_retry_at = 0.0
        self._empty_rows_retry_key = ''
        #: 后台线程正在查合约（`query_quotes` 会阻塞 30 秒）→ 主线程别碰 api ✓
        self._api_exclusive = False
        #: 待补名称的合约（每拍补一小批，避免 query_symbol_info 卡界面 ✓）
        self._name_queue: list[str] = []
        self._name_at = 0.0
        self._last_rows: dict[str, dict] = {}
        #: 筛选器最近一次结果（导出 CSV 用 ✓）
        self._screener_last: dict[str, Any] | None = None
        #: `Gui.Desk` 排队的界面动作 / 预计算的指标线（btplot ✓）
        self._ui_queue: list[dict] = []
        self._ui_next_at = 0.0
        self._local_plot_items: dict[Any, list[dict]] = {}
        # ★ 报价快照缓存：切到首页/报价页时**先推缓存**（有数就能点 ✓），
        #   后台再慢慢更新（实盘 query_quotes 可能卡 2~30 秒 ✗）
        self._quote_cache: dict[str, dict] = self._load_quote_cache()
        self._quote_cache_dirty = False
        self._quote_cache_at = 0.0
        #: 合约清单缓存（sqlite；当天有效 ✓）；建库失败 → None（不影响行情）
        self._cache = None
        self._cache_ready = False
        #: 走势 spark 缓存：``{symbol: [close, …]}``（气泡按需拉 ✓）
        self._spark: dict[str, list] = {}
        #: 每只合约 spark 的**取数时间**（过期就重取 → 走势才会动起来 ✓）
        self._spark_ts: dict[str, float] = {}
        #: 上次**推给前端**的 spark 指纹 `{symbol: (条数, 末值)}`（变了才推 ✓）
        self._spark_pushed: dict[str, tuple] = {}
        #: 走势列（spark）填充分配：每 5 秒最多补 12 只可见行 ✓
        self._spark_at = 0.0
        self._spark_budget = 12
        self._window = None

        #: 补丁发送钩子（Qt / 浏览器壳注入 ✓）
        self.sender = None
        #: P0-2：桌面 WS 壳注入的补丁直发钩子（收 patch dict，自动二进制/合帧）
        self.patch_sender = None
        #: P0-2：WS 线程收到的命令排到这里，由主线程 `flush_outbox` 分发 ✓
        self._incoming_commands: list[dict] = []
        self._incoming_commands_lock = threading.Lock()
        #: **后台线程 → 主线程的发件箱**：`runJavaScript` 不是线程安全的，
        #: 后台线程（指标计算 / 索引构建）直接推补丁会让进程**硬崩且无 traceback**
        #: （用户实测：点指标就闪退 ✗）。非主线程的补丁先进队列，
        #: 由主线程（`tick()` / `DeskWindow` 的小定时器）`flush_outbox()` 发出去 ✓
        self._outbox: list[dict[str, Any]] = []
        #: 后台线程 append / 主线程 flush 发件箱的互斥锁（以前无锁：主线程换列表时
        #   后台线程刚拿到旧列表 append → 该补丁被丢掉，PI 的 done 丢了输入框就
        #   永远卡在「交互中」✗）✓
        self._outbox_lock = threading.RLock()
        #: P0-4：性能探针（tick 分步 / 事件循环 lag / 行情泵）✓
        self._perf = PerfMonitor()
        #: 端到端指标：前端上报的 longtask / rAF / source-to-screen ✓
        self._client_perf: dict[str, Any] = {}
        #: P0-5：指标结果共享缓存（多页 / 多格同参数复用；最多 128 项）
        self._ind_result_cache: dict = {}
        #: P0-4：后台行情泵线程（生产环境由 run/start_timer 启动）
        self._market_pump_thread = None
        self._market_pump_stop = None
        self._market_pump_wake = threading.Event()
        self._market_pump_calls = 0
        self._market_pump_errors = 0
        #: P0-1：完整指标库（TradingView / TA-Lib / pandas_ta…）子进程 worker
        self._compute_worker = None
        self._compute_worker_lock = threading.Lock()
        #: P0-2：父进程侧 worker 帧增量状态（frame_key → 上次发送的帧信息）
        self._frame_send_state: dict[str, dict] = {}
        self._frame_send_locks: dict[str, threading.Lock] = {}
        self._frame_send_guard = threading.Lock()
        #: 创建 desk 的线程（= GUI 主线程）
        self._main_thread = threading.current_thread()
        #: 「本地图表」：CSV 数据 + 本地模拟账户（惰性 ✓）
        self._local_store = None
        self._local_store_lock = threading.Lock()
        #: 本地图表「页 + 格」当前大周期重采样缓存（按需生成 ✓）
        self._local_resampled_frames: dict[tuple[str, int], dict] = {}
        self._local_sim = None
        try:
            if (not os.environ.get('PYTEST_CURRENT_TEST')
                    and not os.environ.get('MINIBT_DESK_NO_LOCAL_WARM')):
                self._start_local_warmup()
        except Exception:                                        # noqa: BLE001
            ...
        #: 策略回测 / 参数优化会话（P118+；每个浏览器 Tab 一个 ✓）
        self._strategy_labs: dict[str, Any] = {}
        self._strategy_seq = 0
        #: 本地图表策略回放：放到后台线程，避免 CCI 这类重计算把
        #: Qt / 浏览器主线程卡成「未响应」✗（用户实测）
        self._local_strategy_seq = 0
        self._local_strategy_jobs: dict[str, int] = {}
        self._local_strategy_worker = threading.Lock()

        # ---- 扩展功能（交易工作台 / 研究平台 / 数据平台 / 运维）----
        # 全部**惰性创建**：没打开对应页面就不建 SQLite、不加载数据 ✓
        self._workbench = None
        self._research = None
        self._datahub = None
        self._ops = None
        self._suite_at = 0.0
        #: K 线历史还没下来时，策略「没有指标线」的延迟重试队列 ✓
        self._strategy_retries: list[dict] = []
        #: 本机桥（MCP / 外部程序操控正在运行的 desk；默认开 ✓）
        self._bridge: dict[str, Any] = {}
        #: 截图等待回执（`desk_screenshot` 工具用；None = 没有在等 ✓）
        self._shot_pending: dict | None = None
        self._start_bridge()
        # ★ 2026-12-26：上次**异常退出**（native access violation 等）→ 开机就提醒
        #   （以前只写 fatal.log，界面上毫无提示 → 用户只看到「突然闪退」✗）
        self._report_last_crash()

    def _report_last_crash(self) -> None:
        """上次**异常退出** → 开机给一条可见提醒（toast + 日志）+ 记住已提醒 ✓

        触发源：`~/.minibt/crash/fatal.log`（native 崩溃 / faulthandler）或
        `crash-*.log`、`thread-*.log`（Python 未捕获异常），且**比「干净退出」
        标记更新**（= 上次没正常关掉）。
        """
        try:
            from . import diagnostics as _diag
            from . import protocol as _protocol
            info = _diag.unclean_exit()
            if not info:
                return
            when = str(info.get('when') or '')
            native = str(info.get('kind') or '') == 'fatal'
            log = str(info.get('log') or '')
            label = ('native 崩溃（access violation 之类）' if native
                     else '未捕获异常')
            text = f'上次异常退出（{when} · {label}）'
            self.push_log(f'{text} → 日志：{log}', 'warning')
            self.push(_protocol.patch_toast(text, 'warning',
                                            detail=f'日志：{log}'))
            _diag.dismiss_unclean_exit(info)      # 提醒过一次就别再弹 ✓
        except Exception:                                        # noqa: BLE001
            ...


    def _low_memory_notice(self) -> None:
        """可用内存偏低 → 提醒一次（**闪退高发**，用户 2026-12-26 实测）✓

        节流：至少间隔 10 分钟，且同一会话最多提醒 2 次。
        """
        try:
            from . import diagnostics as _diag
            from . import protocol as _protocol
            now = time.time()
            if now - float(getattr(self, '_lowmem_at', 0.0)) < 600.0:
                return
            if int(getattr(self, '_lowmem_count', 0) or 0) >= 2:
                return
            free = _diag.free_memory_mb()
            if free is None or free >= 1200:
                return
            self._lowmem_at = now
            self._lowmem_count = int(getattr(self, '_lowmem_count', 0) or 0) + 1
            text = (f'可用内存只有 {free} MB —— 容易出现异常退出（闪退），'
                    '建议先关掉其它程序 / 构建任务')
            self.push_log(text, 'warning')
            self.push(_protocol.patch_toast(text, 'warning', placement='top'))
        except Exception:                                        # noqa: BLE001
            ...


    def close(self) -> None:
        """退出前**优雅关闭**：保存应用主题 + 停节拍 + 关行情连接 ✓

        不关的话 tqsdk 的 asyncio 任务没被 cancel，退出时刷一屏
        ``Task was destroyed but it is pending`` / ``Event loop is closed`` ✗
        幂等：`Desk.run()` 的 finally 和 `cli` 的 finally 都会调一次 ✓
        """
        if getattr(self, '_closed', False):
            return
        self._closed = True
        # ★ 2026-12-26：正常退出 → 写「干净退出」标记（下次启动据此判断要不要
        #   提醒「上次异常退出」✓）
        try:
            from .diagnostics import mark_clean_exit
            mark_clean_exit()
        except Exception:                                    # noqa: BLE001
            ...
        # ★ 关闭程序 → 保存当前界面的应用主题（用户 2026-11-27 要求 ✓）
        #   放在最前面：后面关行情连接可能抛异常 / 慢，别把保存漏掉
        self.save_theme()
        try:
            self.stop_market_pump()
        except Exception:                                        # noqa: BLE001
            ...
        holder = getattr(self, '_timer', None)
        timer = (holder or {}).get(
            'timer') if isinstance(holder, dict) else None
        stop_timer = getattr(timer, 'stop', None)
        if callable(stop_timer):
            try:
                stop_timer()
            except Exception:                                    # noqa: BLE001
                ...
        if getattr(self, '_lsp', None) is not None:
            try:
                self._lsp.stop()
            except Exception:                                    # noqa: BLE001
                ...
        # ★ v1.3.7：调试子进程 / REPL 子进程也要一起收掉（别留孤儿进程 ✓）
        for attr, stop in (('_debug_session', 'stop'),
                           ('_repl_session', 'stop'),
                           ('_terminal_session', 'stop')):
            holder = getattr(self, attr, None)
            method = getattr(holder, stop, None)
            if callable(method):
                try:
                    method()
                except Exception:                                # noqa: BLE001
                    ...
        # ★ 浏览器壳 / Desk.close() 也必须停策略实盘：Qt 的 DeskWindow
        #   会调，但 browser 模式原来没有 → 关页面后子进程仍可能下单 ✗
        if (getattr(self, '_strategy_lives', None)
                or getattr(self, '_strategy_live', None) is not None):
            try:
                self.stop_strategy_live()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 停止策略实盘失败：{error!r}', flush=True)
        for lab in list(getattr(self, '_strategy_labs', {}).values()):
            try:
                closer = getattr(lab, 'close', None)
                if callable(closer):
                    closer()
                else:
                    lab.cancel()
            except Exception:                                    # noqa: BLE001
                ...
        self._compute_worker = None
        try:
            from . import worker as _worker
            _worker.close_shared_workers()
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 本机桥 + 外部 MCP 子进程（别留孤儿 ✓）
        if getattr(self, '_bridge', None):
            try:
                from . import bridge as _bridge
                _bridge.stop()
            except Exception:                                    # noqa: BLE001
                ...
            self._bridge = {}
        try:
            from . import float_window as _float_window
            _float_window.close_float(self)
        except Exception:                                        # noqa: BLE001
            ...
        try:
            from . import mcp_client as _mcp_client
            _mcp_client.stop_all()
        except Exception:                                        # noqa: BLE001
            ...
        # ★ 用户要求（2026-11-21）：关闭 desk 时如果还在回放里 → 先按**当前
        #   收盘价**把本地模拟账户的持仓平掉（和"退出回放"一致 ✓）
        try:
            if getattr(self, '_replay_open_symbols', None):
                self.close_replay_positions()
        except Exception as error:                               # noqa: BLE001
            print(f'[desk] 关闭前平掉回放持仓失败：{error!r}', flush=True)
        # 本地模拟账户落盘（有 db_path 时；纯内存测试对象是 no-op ✓）
        sim = getattr(self, '_local_sim', None)
        if sim is not None:
            try:
                sim.save()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 保存本地模拟账户失败：{error!r}', flush=True)
        recorder = getattr(self, '_recorder', None)
        if recorder is not None and recorder.running:
            try:
                recorder.stop()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 停止行情录制失败：{error!r}', flush=True)
        tick_recorder = getattr(self, '_tick_recorder', None)
        if tick_recorder is not None and tick_recorder.running:
            try:
                tick_recorder.stop()
            except Exception as error:                           # noqa: BLE001
                print(f'[desk] 停止逐笔录制失败：{error!r}', flush=True)
        # 扩展功能的 SQLite（工作台审计 / 实验库）也一起关掉 ✓
        for owner in (getattr(self, '_workbench', None),
                      getattr(self, '_research', None)):
            store = getattr(owner, 'store', None)
            closer = getattr(store, 'close', None)
            if callable(closer):
                try:
                    closer()
                except Exception:                            # noqa: BLE001
                    ...
        for feed in list(getattr(self, 'feeds', []) or []):
            closer = getattr(feed, 'close', None)     # `BaseFeed.close` ✓
            if callable(closer):
                try:
                    closer()
                    continue
                except Exception as error:                       # noqa: BLE001
                    print(f'[desk] 关闭行情源失败：{error!r}', flush=True)
            api = getattr(feed, 'api', None)          # 兜底：直接关 api
            close_api = getattr(api, 'close', None)
            if callable(close_api):
                try:
                    close_api()
                except Exception as error:                       # noqa: BLE001
                    print(f'[desk] 关闭 {type(api).__name__} 失败: {error!r}')
        task_cache = getattr(self, '_tasks', None)
        if isinstance(task_cache, dict):
            task_cache.clear()
        self._window = None

    def start_market_pump(self):
        """启动后台行情泵线程（把 `wait_update` 从 GUI 主线程移出去）✓

        * 后台线程只做 `feed.pump_update()`（内部用 `feed._fast_lock` 串行化
          和 `_fast_call`，不会污染 `api.wait_update`）；
        * `Desk.pump()` 在后台泵运行时是**非阻塞 kick**；测试 / 没有后台泵时
          仍走同步实现（兼容旧测试 ✓）。
        """
        if getattr(self, '_closed', False):
            return None
        thread = getattr(self, '_market_pump_thread', None)
        if thread is not None and thread.is_alive():
            return thread
        stop = threading.Event()
        self._market_pump_stop = stop
        self._market_pump_wake = threading.Event()
        thread = threading.Thread(
            target=self._market_pump_loop, name='desk-market-pump',
            daemon=True)
        self._market_pump_thread = thread
        thread.start()
        return thread


    def stop_market_pump(self) -> None:
        stop = getattr(self, '_market_pump_stop', None)
        if stop is not None:
            stop.set()
        wake = getattr(self, '_market_pump_wake', None)
        if wake is not None:
            wake.set()
        thread = getattr(self, '_market_pump_thread', None)
        if (thread is not None and thread.is_alive()
                and thread is not threading.current_thread()):
            thread.join(timeout=1.0)
        self._market_pump_thread = None
        self._market_pump_stop = None


    @classmethod
    def load_saved_theme(cls, fallback: str | None = None) -> str:
        """启动时读**上次保存**的应用主题（没有配置 → 新安装默认石墨深色 ✓）

        ``fallback=None`` 表示调用方未显式指定（命令行 `minibt desk`、GUI
        默认启动）→ 使用上次保存的主题；显式传入合法主题（脚本里
        `Desk(theme='light')`、`minibt desk --theme dark`）→ 以调用方为准。
        """
        allowed = cls.THEME_SETTINGS
        if fallback in allowed:
            return str(fallback)
        try:
            from . import user_prefs as _prefs
            saved = str((_prefs.settings() or {}).get('app_theme') or '')
        except Exception:                                        # noqa: BLE001
            saved = ''
        if saved in allowed:
            return saved
        return cls.DEFAULT_THEME


    def save_theme(self, theme: str = '') -> str:
        """把应用主题写进本地偏好（切主题 / 关程序时都调 ✓，幂等）

        返回实际写入的值（`graphite` / `dark` / `light` / `nord` /
        `solarized-light` / `system`）。偏好文件不可写时只写日志，
        不影响界面 ✓
        """
        value = str(theme or getattr(self, 'theme', '') or '')
        if value not in self.THEME_SETTINGS:
            value = self.DEFAULT_THEME
        try:
            from . import user_prefs as _prefs
            values = _prefs.set_setting('app_theme', value)
            if str((values or {}).get('app_theme') or '') != value:
                self.push_log('主题没能保存到偏好文件（只对本次运行生效）',
                              'warning')
        except Exception as error:                               # noqa: BLE001
            self.push_log(f'保存应用主题失败：{error!r}', 'warning')
        return value


    def start_timer(self) -> None:
        """500ms 一拍：可见行报价 + 打开的图表增量 ✓"""
        from .app_window import qt_timer
        holder = {}

        def tick():
            self.tick()
            holder['timer'] = qt_timer(TICK_MS, tick)

        holder['timer'] = qt_timer(TICK_MS, tick)
        self._timer = holder
        self.start_market_pump()
        self._start_loop_probe()


    def _start_loop_probe(self, interval_ms: int = 50) -> None:
        """Qt 主线程事件循环 lag 探针（p99≤20ms / max≤200ms 目标）✓"""
        if getattr(self, '_loop_probe_started', False):
            return
        self._loop_probe_started = True
        try:
            from .app_window import qt_timer
            state = {'last': time.monotonic()}

            def beat():
                if getattr(self, '_closed', False):
                    return
                now = time.monotonic()
                lag = max(0.0, now - state['last'] - interval_ms / 1000.0)
                state['last'] = now
                self._perf.record('event_loop.lag', lag)
                qt_timer(interval_ms, beat)

            qt_timer(interval_ms, beat)
        except Exception:                                        # noqa: BLE001
            ...

    @classmethod
    def _load_quote_cache(cls) -> dict[str, dict]:
        """读上次的快照（坏了就当没有 ✓）"""
        try:
            with open(cls.QUOTE_CACHE_FILE, 'r', encoding='utf-8') as fp:
                data = json.load(fp)
            if isinstance(data, dict):
                return {str(k): v for k, v in data.items()
                        if isinstance(v, dict)}
        except Exception:                                        # noqa: BLE001
            ...
        return {}


    def _start_local_warmup(self) -> None:
        """后台预热本地数据列表 / 通达信目录元信息（不卡首屏 ✓）

        首次 ``local_list`` 会读 CSV 表头并扫描通达信根（数千文件，实测
        ~130ms+）；这里在启动早期用后台线程把缓存填好，前端请求时直接命中 ✓
        """
        if getattr(self, '_local_warm_started', False):
            return
        self._local_warm_started = True

        def run() -> None:
            try:
                store = self.local_store()
                store.items()
                store.tdx_payload()
            except Exception:                                    # noqa: BLE001
                ...

        threading.Thread(target=run, name='desk-local-warm',
                         daemon=True).start()

