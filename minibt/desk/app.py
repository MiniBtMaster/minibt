"""``Desk``：行情终端（报价 + 看盘）的脚本入口。

    from minibt import Desk
    desk = Desk()
    desk.add_futures(tq_auth=tq_auth('账号', '密码'))
    desk.add_stocks()
    desk.run()            # Qt 窗口（默认）/ browser=True → 浏览器

内部只有三件事：

* :mod:`minibt.desk.feeds` —— 期货/股票两路行情；
* :mod:`minibt.desk.protocol` —— 补丁下发 + 命令分发；
* 本节 —— Qt 窗口（``DeskWindow``，继承 ``pylightcharts.QtPanel``）/
  浏览器壳（:mod:`minibt.desk.web`）与 ~500ms 的刷新节拍。
"""
from __future__ import annotations                 # noqa: I001

import glob
from collections.abc import Mapping
import json
import os
import re
import sys
import subprocess                                  # noqa: F401
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any, ClassVar

from . import protocol as _protocol
from .perf import PerfMonitor
from .kline_utils import (
    frame_looks_incomplete as _frame_looks_incomplete,
    kline_signature as _kline_signature,
)
from .values import (_book_info, _book_pair, _field_any_local,
                     _field_local, _num_local)
from .commands_datahub import DataHubCommands
from .commands_quote import QuoteCommands
from .commands_screener import ScreenerCommands
from .commands_chart import ChartCommands
from .commands_trade import TradeCommands
from .commands_ops import OpsCommands
from .commands_account import AccountCommands
from .commands_info import InfoCommands
from .commands_login import LoginCommands
from .commands_terminal import TerminalCommands
from .commands_lab import LabCommands
from .commands_tv import TradingViewCommands
from .commands_ui import UICommands
from .commands_ai import AICommands
from .commands_layout import LayoutCommands
from .commands_editor import EditorCommands
from .commands_workbench import WorkbenchCommands
from .commands_settings import SettingsCommands
from .commands_dev import DevCommands
from .commands_ta import TACommands
from .commands_strategy import StrategyCommands
from .commands_indicator import IndicatorCommands
from .commands_alert import AlertCommands
from .commands_export import ExportCommands
from .commands_drawings import DrawingCommands
from .commands_local import LocalDataCommands
from .commands_misc import MiscCommands
from .commands_search import SearchCommands
from .commands_local_trade import LocalTradeCommands
from .commands_replay import ReplayCommands
from .commands_view import ViewCommands
from .commands_tick import TickCommands
from .commands_lifecycle import LifecycleCommands
from .commands_state import StateCommands
from .commands_plugins import PluginAdminCommands
from .commands_templates import TemplateCommands
from .commands_pi import PiCommands
from .commands_home import HomeCommands
from .commands_sim import SimCommands
from .commands_explorer import ExplorerCommands
from .command_table import build_commands
from .app_helpers import (_is_stock, _is_online_symbol, _compact_num,
    _clock_of, _indicator_split, _indicator_entry_sig,
    _update_indicator_entry, _merge_indicator_entry, _same_indicator_key,
    _tick_side, _position_side, _alert_crossed, _cycle_text,
    _decimals_from_tick, _safe_filename, _minibt_version,
    _tick_side_by_pair, _open_path, account_fingerprint,
    account_fp_label, _watch_symbols, _attach_indicator_errors,
    _as_params, _apply_overlay_override, resolve_desk_html,
    _notify_subtitle, qt_argv, _pick_strategy_class,
    _INDICATOR_STYLE_FIELDS, _apply_indicator_styles, build_fingerprint,
    TICK_MS, TZ_HOURS, _PROCESS_START,
    HOME_FUTURES_INDICES, HOME_FUTURES_WATCH, HOME_CRYPTO_INDICES,
    HOME_STOCK_INDICES, HOME_STOCK_WATCH, _write_export)
from ..packs import MissingPackError as _MissingPackError
from . import symbols as _symbols
from .feeds import (BaseFeed, FuturesFeed, StockFeed, looks_like_contract,
                    pick_feed)
from .feed_health import FeedHealthManager
from .feed_recovery import FeedRecoveryManager
from . import data_quality as _data_quality


class _CacheHit(Exception):
    """内部：指标缓存命中跳过重算（不是错误）✓"""

    def __init__(self, items):
        super().__init__('cache-hit')
        self.items = list(items or [])




#: desk 的宿主页（由 `jslib` 构建产出；按上面顺序解析 ✓）
DESK_HTML = resolve_desk_html()
#: 进程内启动计时基准（app 模块导入时刻）




#: 刷新节拍（毫秒）：可见行报价 + 图表增量

#: 本地图表「加到图表」策略逐根回放根数：``0`` = 全量（默认）。
#: 回放已在后台线程，且 KLine 保持全量、只推进 btindex → CCI 10000 根
#: 约 3 秒；这样停止线 / 信号在所有可见历史区间都完整 ✓
LOCAL_STRATEGY_REPLAY_BARS = 0

#: 期货行情时间按**东八区**显示（天勤是 UTC ✓）

#: 首页「市场全景」= **主力 · 中金所**前 4 个（IF / IC / IH / IM；用户要求 ✓）
#: 加密「市场全景」（连上币安后会用合约清单里的主流币覆盖 ✓）




#: tkinter 文件夹框同一时间只允许一个（多线程同时建 Tk 会崩 ✗）












class Desk(DataHubCommands, QuoteCommands, ScreenerCommands, ChartCommands,
          TradeCommands, OpsCommands, AccountCommands, InfoCommands,
          LoginCommands, TerminalCommands, LabCommands, TradingViewCommands,
          UICommands, AICommands, LayoutCommands, EditorCommands,
          WorkbenchCommands, ExplorerCommands, HomeCommands, SimCommands,
          PiCommands, SettingsCommands, TemplateCommands, DevCommands,
          TACommands, StrategyCommands, IndicatorCommands, AlertCommands,
          ExportCommands, DrawingCommands, LocalDataCommands,
          MiscCommands, SearchCommands, LocalTradeCommands,
          ReplayCommands, ViewCommands, TickCommands, LifecycleCommands,
          StateCommands, PluginAdminCommands):
    """行情终端（报价窗口 + 看盘窗口）

    ★ 按域拆分的命令处理器用 mixin 混入：
      * :class:`minibt.desk.commands_datahub.DataHubCommands` —— 本地数据平台
      * :class:`minibt.desk.commands_quote.QuoteCommands` —— 报价页 / 合约清单
      * :class:`minibt.desk.commands_screener.ScreenerCommands` —— 报价字段筛选器
      * :class:`minibt.desk.commands_chart.ChartCommands` —— K 线 / 图表页
      * :class:`minibt.desk.commands_trade.TradeCommands` —— 下单 / 持仓 / 盘口
      * :class:`minibt.desk.commands_ops.OpsCommands` —— 运维 / 定时任务 / 通知
      * :class:`minibt.desk.commands_account.AccountCommands` —— 账户目录 / 切换
      * :class:`minibt.desk.commands_info.InfoCommands` —— 资讯 / 财经日历 / 事件
      * :class:`minibt.desk.commands_login.LoginCommands` —— 登录 / 连接 / 测试
    """

    #: 首页 / 每页的账户 key 默认值（实例字段在 `__init__` 覆盖 ✓）
    _home_key: str = ''
    _account_keys: ClassVar[dict[str, str]] = {}

    #: 支持的应用主题（v1.4.1+：多主题 + 跟随系统；2026-12-31：+ 自定义 ✓）
    THEME_SETTINGS = ('graphite', 'dark', 'light', 'nord',
                      'solarized-light', 'system', 'custom')
    DEFAULT_THEME = 'graphite'

    def __init__(self, *, title: str = 'minibt桌面端',
                 theme: str | None = None,
                 size=(1500, 900), browser: bool = False, port: int = 0,
                 offline: bool = False, address: str = '127.0.0.1',
                 allow_trading: bool = True, log_to_stdout: bool = True):
        init_started = time.perf_counter()
        self._init_state(
            title=title, theme=theme, size=size, browser=browser,
            port=port, offline=offline, address=address,
            allow_trading=allow_trading, log_to_stdout=log_to_stdout)
        self._boot_marks.update({
            'import_to_desk_ms': round(
                (init_started - _PROCESS_START) * 1000.0, 2),
            'desk_init_ms': round(
                (time.perf_counter() - init_started) * 1000.0, 2),
            'ready_ms': None,
            'first_tick_ms': None,
        })


    # ======================================================== 本机桥

    # ======================================================== 行情源



    # ======================================================== 启动
    # ------------------------------------------------ P0-4 行情泵线程















    # -------------------------------------------------------- Qt 壳

    # ---------------------------------------------------------- 应用主题



    # -------------------------------------------------------- 节拍


    #: 每次泵最多等多久（秒）—— tqsdk 的 `deadline` 是**绝对时间戳**，
    #: 传 0 等于“早就过期”，会给 loop 留下的窗口太小（偶尔收不到新包 ✗）
    PUMP_DEADLINE = 0.05





    #: 行情源状态机常量（实际逻辑在 `minibt.desk.feed_health.FeedHealthManager`）
    FEED_STALE_RECONNECT = 90.0
    FEED_STALE_RETRY_GAP = 150.0
    FEED_BACKOFFS = FeedHealthManager.BACKOFFS
    FEED_MAX_AUTO_RETRIES = FeedHealthManager.MAX_AUTO_RETRIES
    FEED_MAX_RETRY_DURATION = FeedHealthManager.MAX_RETRY_DURATION
    FEED_LABELS = FeedHealthManager.LABELS


    # ---- 兼容薄封装：旧调用方 / 测试继续使用 Desk._xxx 接口 ✓ ----















    #: 同一条行情泵告警最少间隔多少秒才再打一次（以前"隔一条报一条"→ 刷屏 ✗）
    PUMP_WARN_GAP = 60.0





    # ================================================ 外部脚本驱动界面
    #: `Gui.Desk`（btplot / Bt / 自己的脚本）排队的界面动作：
    #: ``[{'action': …, **payload}, …]`` —— 一拍执行一条，保证顺序 ✓





    # ---- 预计算指标线（btplot / 外部指标已经有数据，不用 desk 再算 ✓） ----





    # ======================================================== 发送

    # ------------------------------------------------ P0-1 子进程 worker



    # ------------------------------------------------ P0-2 帧增量发送
    _FRAME_DELTA_DISABLED_VALUES = ('0', 'false', 'no', 'off')


















    #: 每个会话最近多少条 PI 流式事件（thinking/delta/tool…）
    PI_EVENT_KEEP = 4000
    #: 事件环形缓冲最多保留多少个会话（长任务 / 多会话不要无限涨 ✓）
    PI_EVENT_MAX_SESSIONS = 24
    #: 存进事件缓冲的文本上限（给 VS Code 面板预览用；完整内容在会话文件里 ✓）
    PI_EVENT_TEXT_LIMIT = 20000


    # ---------------------------------------------------- 任务完成桌面提醒





    #: 高频可去重补丁类型（内容完全相同就不重复发；带 force 的除外）
    _DEDUPE_PATCH_TYPES = frozenset({'book', 'position', 'orders'})









    # ======================================================== 首页









    #: 统一账户目录（首页账户卡 + 交易账户页下拉共用 ✓）
    ACCOUNT_KEYS = (('kq', '快期模拟', 'futures'),
                    ('futu', '富途模拟', 'stocks'),
                    ('real', 'TqAccount', 'futures'),
                    ('ctp', 'CTP 交易', 'futures'),
                    ('xtp', 'XTP 交易', 'stocks'))



















    #: 单图换标的时自动切账户 —— ★ 已关闭（用户 2026-11-18 要求：
    #: 「账户切换只能通过切换账户按钮进行」）。
    #: 以前换合约会自动写回 `kq`，用户手选的实盘被顶掉 ✗
    AUTO_ACCOUNT_ON_SWITCH = False

















    # ======================================================== 数据























    # -------------------------------------------------------- 播放条


    # -------------------------------------------------------- 小数位

    # ------------------------------------------- A4 共享窗口 / feed 生命周期












    # -------------------------------------------------------- 走势 / 气泡
    #: spark 缓存多久算过期（秒）—— 过期重取，走势才会跟着动 ✓
    SPARK_TTL = 30.0


    # -------------------------------------------------------- 刷新





    #: 行情「卡住」多久算异常（秒）—— 午休 / 收盘 / 断线都会停更 ✓
    STALE_AFTER = 25.0

















    # -------------------------------------------------------- 账户面板
    #: 指标参数记忆（`settings.indicator_params`）✓

















    # -------------------------------------------------------- 二级报价
    # -------------------------------------------------------- 二级报价


    # -------------------------------------------------------- 持仓


    # ======================================================== 命令




    #: 「设置 → 关于」里的链接（帮助 / 反馈 / 官网）
    HOME_URL = 'https://www.minibt.cn'
    DOCS_URL = 'https://www.minibt.cn'
    ISSUE_URL = 'https://github.com/MiniBtMaster/minibt/issues'



    # ------------------------------------------------------------- 登录
    #: FutuOpenD 默认网关（和 miniqt / `--futu-host` 一致 ✓）
    FUTU_HOST = '127.0.0.1'
    FUTU_PORT = 11111





















    # -------------------------------------------------------- 策略实验室


    #: 编辑器「帮助」文本（用户给定的内容 ✓）
    EDITOR_HELP = """编辑帮助（minibt desk 代码编辑器）

【指标】

1. 添加指标的图表对象，以鼠标最后点击过的那个图表为准。
2. 图表中添加指标以「指标名称」进行区分：当添加相同名称的指标时，系统会替换前一个指标。
3. 图表中可以添加多个不同名称的指标。
4. 本地图表按当前 CSV 重算；看盘窗口按当前合约重算。
5. BtIndicator 可以写 PlotInfo 样式（linestyle / bandstyle / signalstyle /
   tablestyle / spanstyle / candlestyle / vpstyle / watermark）；
   函数式指标只能自动配色，写不了这些样式。
6. 本地图表的每个页面都是**独立副本**：指标 / 策略按「页面」存，
   两个页面加载**同一份 CSV** 也互不影响；**加载数据只加载 K 线**
   （不会带回上次加过的指标），要指标请重新添加或用指标模板。
7. 指标类写 pair_klines = (腿A, 腿B) 时，回测 / 参数优化会自动走
   pair_backtest，并保留两条真实合约的 K 线；单腿指标走 signal_backtest。
8. ★ 指标「出线」只有两种写法（**别在 __init__ 里 return**）：
   a) next() 返回元组：`def next(self): ha = self.ha();
      return ha.open.values, ha.high.values, ha.low.values, ha.close.values`
      —— 每个元素对应 lines 里的一条（推荐，和内置指标一致）；
   b) __init__ 里赋给 self.lines：`self.lines.open = ha.open`（不 return）。
   写成 `def __init__(self): ...; return a, b, c` 会报
   「返回数据格式须为 (pd.DataFrame, pd.Series, np.ndarray)」——
   return 的值不会被当成指标线。
   另外 `self.ha` 是**方法**：要用 `self.ha()`（少了括号会报
   cannot unpack non-iterable method object）。

【加到图表】

一、指标
    1. 加到鼠标最后点击的图表；同名替换，不同名共存。
    2. 文件解析顺序：有 Strategy → 策略；否则有 BtIndicator + 交易信号 →
       指标信号；否则按普通指标。
    3. 加到图表只计算一次，不会下单；回放播放 / 单步才推进策略 next。

二、策略：智能添加
    1. 写法 1：get_kline(LocalDatas.xxx) / get_kline("SHFE.xxx")
       - 扫描策略源码里的合约，按合约数量自动选布局：
         1 个 → 单图；2 个 → 左右两图；3 个 → 横排三图；
         4 个 → 2×2 四图。
       - 本地图表：按名字加载本地 CSV / LocalDatas；
         看盘窗口：先到天勤报价校验（存在、未下市、可交易），
         通过后再加载 K 线。
       - 数据缺失 / 合约不存在 / 已下市 → 弹窗并保持原布局不变。
       - 自动布局目前最多 4 个合约；更多请先手动打开对应图表。
    2. 写法 2：self.klines1 / klines2 / ...
       - 这种写法没有合约名，系统无法自动知道要加载什么；
       - 必须先手动选好布局，并加载 >= 用到的最大编号的合约 / CSV；
       - 数量不足会弹窗；多出来的 klinesN 是 None，.close 会报错。
    3. 一个图表只放一个策略；再放 = 替换；策略线优先于指标。
       ★ 本地图表 / 实时图表的**一个页面只支持一个策略**：
         - 重新「加到图表」（同一个或另一个策略都一样）会先把上一个策略
           清掉（所有布局格一起清），再加载新策略；
           布局 / 指标 / 画线都保留，不会被重置。
         - 需要同时看 / 跑多个策略 → **多开本地图表页面**：
           顶栏 ＋ → 本地图表，或首页-图表工作台右侧「新建本地图表」，
           页面依次叫「本地图表1」「本地图表2」…；
           每个页面各放一个策略（同一个 CSV 可以同时开多个页面）。
         - 或者用「策略实盘」（Bt(live=True)）：它不占图表页面，
           可以同时跑多个（编辑器「策略实盘」按钮，显示「运行中 ×N」）。
    4. 配对策略用两个 get_kline 分别取两条腿；本地图表自动左右两图。
    5. 策略文件改了要重新「加到图表」，不会热更新。
    6. 策略跑起来以后 next() 报错**不会影响图表**（不关页、不清线）：
       第一次弹窗提醒，之后只在终端 / 「运行日志」里提醒（每 10 秒最多一条）。
       修好后：先删掉策略（工具栏 🗑 → 1 editor.xxx /「策略管理」），
       再重新「加到图表」。
    7. 指标算不出来（参数非法 / 数据不够 / 脚本报错）→ 弹窗提醒，
       并且**指标不会加到图上**（自动撤回去）。

【策略】

一、单合约策略
    1. 当策略中指定了合法的合约及其周期时，优先使用策略指定的合约与周期作为 K 线数据。
    2. 当策略中没有指定合约时，默认以图表中第一个图表的合约与周期作为 K 线数据；
       策略中可直接使用 self.kline 作为 K 线数据源。
    3. 当策略中指定的合约不合法时，默认使用图表中第一个图表的合约与周期作为 K 线数据。

二、多合约策略
    1. 多合约策略必须指定合法的合约及其周期，并在策略中使用 self.get_kline
       获取到合法数据后才可以使用。
    2. 配对策略（两条腿）就是多合约策略：分别 get_kline 两条腿，
       再用 IndFrame 组合价差 / 信号。
    3. 多布局时，策略里的 self.klines1/2/... 依次对应第 1/2/... 张图；
       用到的最大编号不能超过当前已加载的图表数。

三、策略回放 / 本地模拟账户
    1. 点「加到图表」不下单；进入回放（▶▶）也不下单；
       只有播放 / 单步推进 next() 时，才会自动交易本地模拟账户。
    2. 有策略时，本地模拟账户按 minibt 内置账户参数重置：
       初始资金 = Strategy.config.value；保证金率 / 手续费 / 滑点来自
       config 和每条 KLine / Broker。单合约手续费可在策略里覆盖：
           self.data.fixed_commission = 1.
    3. 没有策略的手动买 / 卖，仍使用「设置 → 模拟账户」。
    4. 盈亏 / 手续费会乘合约乘数；期货按占用保证金计算可用资金。

【策略回测 / 参数优化】

代码编辑器顶栏的「策略回测」和「参数优化」都对当前正在编辑的文件生效。

一、策略回测
    1. 文件里要有 1 个（或多个）继承 minibt.Strategy 的策略类；
       点「策略回测」→ 后台跑一次正常回测 → 出图 + 交易记录。
    2. 文件里没有 Strategy、但有 BtIndicator + 交易信号时，走
       signal_backtest(...)（单合约）。
    3. 指标类有 pair_klines = (腿A, 腿B) 时，走 pair_backtest(...)，
       回测后保留两条真实合约。
    4. 回测使用 minibt 自己的账户，不是本地图表的 desk 模拟账户。

二、参数优化（策略）
    1. 策略类里写 op_config，例如：

           class MyStrategy(Strategy):
               params = dict(length=10)
               op_config = OpConfig(
                   target=['sharpe'],
                   weights=(1.,),
                   opconfig=OptunaConfig(n_trials=100),
                   op_method='optuna',
                   params=dict(length=(5, 30, 1)))

    2. 点「参数优化」→ 后台优化 → 底部进度条 → 自动用最优参数再回测一次；
    3. 「交易记录」页的「参数优化」子页里有：优化参数列表（可筛选/排序）、
       另存优化结果、优化图表（Optuna 可视化）、用选中解回测、写回最优参数。

三、参数优化（指标信号）
    1. 文件里要有继承 minibt.BtIndicator 的类，且带完整的交易信号：
       long_signal + exitlong_signal，或 short_signal + exitshort_signal，
       或双向都有（信号名写在 lines 里即可）；
    2. 用类属性 data 指定数据（支持 LocalDatas）：

           class MyMA(BtIndicator):
               data = LocalDatas.test
               lines = ['ma1', 'ma2', 'long_signal', 'short_signal',
                        'exitlong_signal', 'exitshort_signal']
               params = dict(length1=10, length2=20)
               op_config = OptimizeConfig(
                   params=dict(length1=(5, 30, 2), length2=(30, 60, 2)),
                   target=['final_equity', 'sharpe'], method='optuna',
                   config={'n_trials': 100})

               def next(self):
                   ...

    3. 类里没写 op_config 时，点「参数优化」会弹窗让你填参数范围 / 目标 / 方法；
    4. 优化完成后的界面与策略优化完全一致（列表 / 图表 / 写回参数 / 选中解回测）；
    5. 信号回测 / 优化没有 result 目标，权益目标请写 final_equity；
    6. 配对指标再加上 pair_klines 和 pair_backtest_kwargs，
       优化会自动走 pair_backtest，图表保留两条腿；
    7. 检测顺序：先用「有 op_config 的策略」，没有再用「有信号的指标」，
       两者都不满足会提示。"""



    # -------------------------- PI 操控 desk：开关 + 审计（v1.3.7-26）





















    # -------------------------------------------------------- 首页













    # ------------------------------------------------- 报价缓存（首屏）
    QUOTE_CACHE_FILE = os.path.join(os.path.expanduser('~'), '.minibt',
                                    'quote_cache.json')






    # ★ v1.3.7-109：删指标时**忽略大小写 / 忽略 `:线名` 后缀** ——
    #   用户实测：格 1 还挂着大写 `tqta_MACD`，删 `tqta_macd` / `pta_macd` 都没反应 ✗

    #: 同根 K 线内更新指标时只重算尾部多少根（EMA / MACD 等留足 warmup ✓）
    INDICATOR_TAIL_BARS = 1200
    #: 全量重算后**尾部最多变几行**才压缩成 `mode='last'` 增量补丁 ✓
    #: （TradingView / 完整库指标每秒全量重算 → 前端整段重绘 → 箭头 / 图例
    #:   "一闪一闪"，用户 2026-11-22 实测 ✗）
    IND_LAST_MAX_ROWS = 4



    #: 判定"图元配置有没有变"时要忽略的字段（数据 / 箭头是逐点的 ✓）
    _OPTIONAL_KIND_FIELDS = ('data', 'markers', 'shapeRows', 'source',
                             'pending', 'visible', 'color')




















    # -------------------------------------------------------- 本地图表
















































    # -------------------------------------------------------- 布局










    # ------------------------------------------------------------ 资讯（P0）







    #: 名称 → 合约代码（资讯认标的用；10 分钟缓存 ✓ v1.3.7-76）
    _NAME_MAP: dict[str, str] = {}
    _NAME_MAP_AT = 0.0




    #: AI 摘要缓存文件（按天：`{day: {session_id, at, count}}`）
    SUMMARY_FILE = ''




    # ------------------------------------------------------------ 技术分析


















    # ------------------------------------------------- 本地布局：事务化应用
























    # -------------------------------------------------------- 回放








    # -------------------------------------------------------- 指标选择器









    # -------------------------------------------------------- 模板




    # -------------------------------------------------------- K 线类型

    # -------------------------------------------------------- 合约搜索
    # -------------------------------------------------------- 全市场索引









    #: 键盘精灵每类最多给几条（太多滚不完；但不能把 PandasTA 等库挤出前 12 ✓）
    SPRITE_LIMIT = 24



















    # ---------------------------------------------------- 策略看门狗
    STRATEGY_TIMEOUT_DEFAULT = 45.0












    # -------------------------------------------------------- 预警


























































    # -------------------------------------------------------- 个人指标
    # -------------------------------------------------------- 代码编辑器
    # -------------------------------------------------------- 资源管理器




    #: 「最近打开过的目录」最多留几个（PI 面板的下拉菜单用 ✓）
    RECENT_DIRS_MAX = 10













    # ------------------------------------------------ 指标和策略（TradingView）




















    # ------------------------------------------------------ 画线（本地持久化）








    # ------------------------------------------------------ 策略实盘（可多个）





    EQUITY_EVERY = 60.0

























    # ------------------------------------------- v1.3.7 编辑器：调试 / AI / REPL



    # ------------------------------------------------------------ 断点调试




    # ------------------------------------------------------------ 终端
    #: 这个会话是不是真 PTY 终端（前端据此决定用 xterm 还是老的「行输入」UI ✓）









    # ---------------------------------------------- AI 助手（内置，零 npm）








    # -------------------------------------------- PI 助手（零 npm，v1.3.7-9）































    # ------------------------------------------------------ PI 排队消息



























    # ------------------------------------------------------------ REPL



































    #: 持仓风险评估 / 连接检查的节流（秒）
    RISK_EVERY = 60.0
    CONN_EVERY = 20.0

    NEWS_EVERY = 300.0














    # ======================================================== 扩展功能
    #: 工作台导出目录











    # ---------------------------------------------- 策略实验室（minibt.lab）






















































    # -------------------------------------------------------- 研究平台





    # -------------------------------------------------------- 数据平台
    # -------------------------------------------------------- 平台 / 运维






































    #: 开图前的"行情体检"最长等多久（秒）—— 用户要求"1 秒内测一下" ✓
    PREFLIGHT_WAIT = 1.0



















#: 兼容：从 `minibt.desk` 直接拿（惰性）
def __getattr__(name):
    if name == 'DeskWindow':
        from .app_window import DeskWindow
        return DeskWindow
    raise AttributeError(name)


# ===================================================== 小工具（P2 二级报价）







































#: 布局保存的指标样式字段（和 user_prefs.LAYOUT_INDICATOR_STYLE_KEYS 一致 ✓）






#: 目录 prefix / 分组标签 → 选择器 section ✓（中文标签也认，双保险）
_SECTION_OF = {
    'pta': 'pta', 'PandasTa': 'pta', 'PandasTA': 'pta',
    'ti': 'ti', 'TuLip': 'ti',
    'tqta': 'tqta', 'TqTa': 'tqta', '天勤TA': 'tqta',
    'tqfunc': 'tqfunc', 'TqFunc': 'tqfunc', '天勤函数': 'tqfunc',
    'btind': 'btind', 'BtInd': 'btind',
    'pine': 'pine', 'Pine': 'pine',
    'talib': 'talib', 'TaLib': 'talib', 'TA-Lib': 'talib',
    'finta': 'finta', 'FinTa': 'finta',
    # ★ py-alpha-lib（可选依赖）✓
    'alpha': 'alpha', 'Alpha': 'alpha', 'Alpha库': 'alpha',
    'kand': 'kand', 'Kand': 'kand',
    'wickra': 'wickra', 'Wickra': 'wickra',
    'vta': 'vta', 'VectorTa': 'vta', 'VectorTA': 'vta',
    'ferro': 'ferro', 'FerroTa': 'ferro', 'FerroTA': 'ferro',
    'tulip': 'tulip', 'TulipRS': 'tulip',
    'pta_rs': 'pta_rs', 'PtaRs': 'pta_rs', 'PtaRS': 'pta_rs',
    'alpha101': 'alpha101', 'Alpha101': 'alpha101',
    'alpha191': 'alpha191', 'Alpha191': 'alpha191',
    'tradingview': 'tradingview', 'TradingView': 'tradingview',
}




#: 导出目录（CSV / 布局 JSON 都放这里 —— Qt 里最容易找到 ✓）
EXPORTS_DIR = os.path.join(os.path.expanduser('~'), '.minibt', 'exports')

#: 文件名里不允许出现的字符（Windows + POSIX 都照顾到 ✓）
_BAD_CHARS = set('<>:"/\\|?*\n\r\t')

def _tk_choose_directory(title: str = '选择文件夹',
                         start: str = '') -> str:
    from ..deprecations import warn_deprecated
    warn_deprecated('desk.app._tk_choose_directory', only_if_enabled=True)
    from .app_helpers import _tk_choose_directory_impl
    return _tk_choose_directory_impl(title=title, start=start)


def _write_export_binary(name: str, data: bytes) -> str | None:
    from ..deprecations import warn_deprecated
    warn_deprecated('desk.app._write_export_binary', only_if_enabled=True)
    from .app_helpers import _write_export_binary_impl
    return _write_export_binary_impl(name, data)

def _attach_indicator_params(payload: dict, selected: list) -> None:
    from ..deprecations import warn_deprecated
    warn_deprecated('desk.app._attach_indicator_params', only_if_enabled=True)
    from .app_helpers import _attach_indicator_params_impl
    return _attach_indicator_params_impl(payload, selected)


def imported_indicator_entries(module) -> list[dict[str, str]]:
    from ..deprecations import warn_deprecated
    warn_deprecated('desk.app.imported_indicator_entries', only_if_enabled=True)
    from .app_helpers import imported_indicator_entries_impl
    return imported_indicator_entries_impl(module)


def strategy_choices(strategies) -> list[dict[str, str]]:
    from ..deprecations import warn_deprecated
    warn_deprecated('desk.app.strategy_choices', only_if_enabled=True)
    from .app_helpers import strategy_choices_impl
    return strategy_choices_impl(strategies)
